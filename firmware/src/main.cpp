// ThrustLab — FPV motor & propeller thrust/torque stand firmware
// ESP32-S3 · HX711 (thrust 5 kg; v2 vertical stand, torque cell optional via HAS_TORQUE) · INA226 + 100 A shunt · AM32 ESC (DShot600 + KISS telemetry)
// MLX90614 motor temperature · ADXL345 vibration · OLED + encoder · Wi-Fi web UI with live charts and CSV export.
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <LittleFS.h>
#include <HX711.h>
#include <INA226.h>
#include <Adafruit_MLX90614.h>
#include <U8g2lib.h>

#include "config.h"
#include "dshot.h"
#include "esc_telemetry.h"
#include "measurement.h"
#include "web_ui.h"

// ---------------------------------------------------------------- hardware
HX711 hxThrust, hxTorque;
INA226 ina(0x40);
Adafruit_MLX90614 mlx;
U8G2_SH1106_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE);
DShot esc;
EscTelemetryReader tlmReader;
EscTelemetry tlm;
WebServer web(80);

// calibration (persisted in /cal.json)
float thrustScale = 420.0f;   // raw counts per gram, set by calibration with a known weight
float torqueScale = 2100.0f;  // raw counts per gram on the torque cell
int motorPoles = MOTOR_POLES;

// ---------------------------------------------------------------- state
enum class Mode { IDLE, MANUAL, AUTO_TEST, ABORTED };
Mode mode = Mode::IDLE;
String abortReason;
volatile bool estopLatched = false;
uint16_t throttle = 0;           // 0..1999
uint32_t lastHeartbeat = 0;

Sample live;
constexpr int MAX_STEPS = 41;
StepResult results[MAX_STEPS];
int resultCount = 0;

struct TestProfile {
  int startPct = 0, endPct = 100, stepPct = 5;
  uint32_t settleMs = 1200, measureMs = 1500;
} profile;
int testStepIdx = 0;
uint32_t stepStart = 0;
double accThrust, accThrust2, accTorque, accV, accI, accRpm, accVib;
float maxMotorT;
int accN;

// ---------------------------------------------------------------- ADXL345 (raw registers, no lib)
constexpr uint8_t ADXL = 0x53;
void adxlWrite(uint8_t r, uint8_t v) { Wire.beginTransmission(ADXL); Wire.write(r); Wire.write(v); Wire.endTransmission(); }
bool adxlBegin() {
  adxlWrite(0x2D, 0x08);  // POWER_CTL: measure
  adxlWrite(0x31, 0x0B);  // DATA_FORMAT: full res, ±16 g
  adxlWrite(0x2C, 0x0F);  // BW_RATE: 3200 Hz
  Wire.beginTransmission(ADXL); Wire.write(0x00); Wire.endTransmission(false);
  Wire.requestFrom(ADXL, (uint8_t)1);
  return Wire.available() && Wire.read() == 0xE5;
}
// RMS of acceleration magnitude minus its running mean (≈ vibration), sampled in short bursts
float adxlVibration() {
  static float mean = 1.0f;
  double acc2 = 0;
  const int N = 16;
  for (int i = 0; i < N; i++) {
    Wire.beginTransmission(ADXL); Wire.write(0x32); Wire.endTransmission(false);
    Wire.requestFrom(ADXL, (uint8_t)6);
    int16_t x = Wire.read() | (Wire.read() << 8), y = Wire.read() | (Wire.read() << 8), z = Wire.read() | (Wire.read() << 8);
    float g = sqrtf((float)x * x + (float)y * y + (float)z * z) * 0.0039f;
    mean += 0.01f * (g - mean);
    acc2 += (g - mean) * (g - mean);
  }
  return sqrtf(acc2 / N);
}

// ---------------------------------------------------------------- safety
void IRAM_ATTR onEstop() { estopLatched = true; }

void abortTest(const String& why) {
  throttle = 0;
  esc.send(0);
  mode = Mode::ABORTED;
  abortReason = why;
  tone(PIN_BUZZER, 2000, 600);
}

bool armed() { return digitalRead(PIN_ARM) == LOW && !estopLatched && digitalRead(PIN_ESTOP) == LOW; }

void checkLimits() {
  if (mode != Mode::MANUAL && mode != Mode::AUTO_TEST) return;
  if (!armed()) return abortTest(estopLatched ? "E-STOP" : "Ключ ARM вимкнено");
  if (live.current_A > LIMIT_CURRENT_A) return abortTest("Перевищено струм");
  if (live.thrust_g > LIMIT_THRUST_G) return abortTest("Перевищено тягу");
  if (!isnan(live.motor_temp_C) && live.motor_temp_C > LIMIT_MOTOR_T_C) return abortTest("Перегрів мотора");
  if (live.vib_g > LIMIT_VIBRATION_G) return abortTest("Сильна вібрація: перевір вал/пропелер");
  if (mode == Mode::MANUAL && millis() - lastHeartbeat > LINK_TIMEOUT_MS) return abortTest("Втрачено зв'язок з UI");
}

// ---------------------------------------------------------------- sampling
void readSensors() {
  // HX711 at 80 SPS paces the loop; torque cell read when ready
  if (hxThrust.is_ready()) live.thrust_g = hxThrust.get_value(1) / thrustScale;
#if HAS_TORQUE
  if (hxTorque.is_ready()) live.torque_Nm = hxTorque.get_value(1) / torqueScale / 1000.0f * 9.80665f * TORQUE_ARM_M;
#endif
  live.voltage_V = ina.getBusVoltage();
  live.current_A = ina.getCurrent();
  if (tlmReader.poll(tlm)) live.esc_temp_C = tlm.temperatureC;
  live.rpm = (millis() - tlm.lastUpdateMs < 300) ? tlm.erpm / (motorPoles / 2.0f) : 0;
  static uint32_t slow = 0;
  if (millis() - slow > 100) {  // 10 Hz channels
    slow = millis();
    live.motor_temp_C = mlx.readObjectTempC();
    live.vib_g = adxlVibration();
  }
  live.throttle = throttle;
  live.t_ms = millis();
}

// ---------------------------------------------------------------- automated test
void startAutoTest() {
  if (!armed()) { abortReason = "Не взведено (ключ ARM / E-STOP)"; mode = Mode::ABORTED; return; }
  resultCount = 0;
  testStepIdx = 0;
  stepStart = millis();
  accN = 0;
  hxThrust.tare(10);
#if HAS_TORQUE
  hxTorque.tare(10);
#endif
  mode = Mode::AUTO_TEST;
}

void runAutoTest() {
  int pct = profile.startPct + testStepIdx * profile.stepPct;
  if (pct > profile.endPct || testStepIdx >= MAX_STEPS) {
    throttle = 0;
    mode = Mode::IDLE;
    tone(PIN_BUZZER, 1200, 150);
    return;
  }
  throttle = (uint16_t)(pct * 19.99f);
  uint32_t dt = millis() - stepStart;
  if (dt < profile.settleMs) { accN = 0; accThrust = accThrust2 = accTorque = accV = accI = accRpm = accVib = 0; maxMotorT = -100; return; }
  if (dt < profile.settleMs + profile.measureMs) {
    accThrust += live.thrust_g; accThrust2 += live.thrust_g * live.thrust_g;
    accTorque += live.torque_Nm; accV += live.voltage_V; accI += live.current_A; accRpm += live.rpm; accVib += live.vib_g;
    if (!isnan(live.motor_temp_C)) maxMotorT = max(maxMotorT, live.motor_temp_C);
    accN++;
    return;
  }
  if (accN > 0) {
    StepResult& r = results[resultCount++];
    r.throttlePct = pct;
    r.avg.thrust_g = accThrust / accN;
    r.thrustStd = sqrt(max(0.0, accThrust2 / accN - r.avg.thrust_g * r.avg.thrust_g));
    r.avg.torque_Nm = accTorque / accN; r.avg.voltage_V = accV / accN; r.avg.current_A = accI / accN;
    r.avg.rpm = accRpm / accN; r.avg.vib_g = accVib / accN; r.avg.motor_temp_C = maxMotorT;
  }
  testStepIdx++;
  stepStart = millis();
}

// ---------------------------------------------------------------- web API
String sampleJson(const Sample& s) {
  char b[360];
  snprintf(b, sizeof(b),
           "{\"t\":%lu,\"thr\":%u,\"g\":%.1f,\"Nm\":%.4f,\"V\":%.2f,\"A\":%.2f,\"rpm\":%.0f,\"Tm\":%.1f,\"Te\":%.0f,"
           "\"vib\":%.2f,\"We\":%.1f,\"Wm\":%.1f,\"gW\":%.2f,\"eff\":%.3f}",
           (unsigned long)s.t_ms, s.throttle, s.thrust_g, s.torque_Nm, s.voltage_V, s.current_A, s.rpm,
           s.motor_temp_C, s.esc_temp_C, s.vib_g, s.elecPower(), s.mechPower(), s.gPerW(), s.motorEff());
  return b;
}

const char* modeName() {
  switch (mode) {
    case Mode::IDLE: return "idle";
    case Mode::MANUAL: return "manual";
    case Mode::AUTO_TEST: return "auto";
    default: return "aborted";
  }
}

void setupWeb() {
  web.on("/", [] { web.send_P(200, "text/html; charset=utf-8", INDEX_HTML); });
  web.on("/api/live", [] {
    String j = "{\"mode\":\"" + String(modeName()) + "\",\"armed\":" + (armed() ? "true" : "false") +
               ",\"reason\":\"" + abortReason + "\",\"step\":" + resultCount + ",\"s\":" + sampleJson(live) + "}";
    web.send(200, "application/json", j);
  });
  web.on("/api/manual", [] {  // ?thr=0..100 ; doubles as heartbeat
    if (mode == Mode::IDLE || mode == Mode::MANUAL) {
      if (!armed()) { web.send(409, "text/plain", "not armed"); return; }
      mode = Mode::MANUAL;
      throttle = (uint16_t)(constrain(web.arg("thr").toFloat(), 0.0f, 100.0f) * 19.99f);
      lastHeartbeat = millis();
    }
    web.send(200, "text/plain", "ok");
  });
  web.on("/api/start", [] {
    if (web.hasArg("end")) profile.endPct = constrain(web.arg("end").toInt(), 10, 100);
    if (web.hasArg("step")) profile.stepPct = constrain(web.arg("step").toInt(), 1, 25);
    startAutoTest();
    web.send(200, "text/plain", modeName());
  });
  web.on("/api/stop", [] { throttle = 0; esc.send(0); mode = Mode::IDLE; web.send(200, "text/plain", "stopped"); });
  web.on("/api/reset", [] { if (armed()) { estopLatched = false; mode = Mode::IDLE; abortReason = ""; } web.send(200, "text/plain", modeName()); });
  web.on("/api/tare", [] { hxThrust.tare(20); if (HAS_TORQUE) hxTorque.tare(20); web.send(200, "text/plain", "ok"); });
  web.on("/api/calibrate", [] {  // ?cell=thrust|torque&grams=500 with the weight hanging on the cell
    float grams = web.arg("grams").toFloat();
    if (grams <= 0) { web.send(400, "text/plain", "grams?"); return; }
    if (web.arg("cell") == "torque") torqueScale = hxTorque.get_value(20) / grams;
    else thrustScale = hxThrust.get_value(20) / grams;
    File f = LittleFS.open("/cal.json", "w");
    f.printf("{\"thrust\":%f,\"torque\":%f,\"poles\":%d}", thrustScale, torqueScale, motorPoles);
    f.close();
    web.send(200, "text/plain", "saved");
  });
  web.on("/api/results.csv", [] {
    String csv = "throttle_pct,thrust_g,thrust_std_g,torque_Nm,voltage_V,current_A,power_W,rpm,mech_W,g_per_W,motor_eff,vib_g,motor_temp_C\n";
    for (int i = 0; i < resultCount; i++) {
      const Sample& a = results[i].avg;
      char b[200];
      snprintf(b, sizeof(b), "%u,%.1f,%.1f,%.4f,%.2f,%.2f,%.1f,%.0f,%.1f,%.2f,%.3f,%.2f,%.1f\n", results[i].throttlePct,
               a.thrust_g, results[i].thrustStd, a.torque_Nm, a.voltage_V, a.current_A, a.elecPower(), a.rpm,
               a.mechPower(), a.gPerW(), a.motorEff(), a.vib_g, a.motor_temp_C);
      csv += b;
    }
    web.sendHeader("Content-Disposition", "attachment; filename=thrustlab_test.csv");
    web.send(200, "text/csv", csv);
  });
  web.begin();
}

// ---------------------------------------------------------------- OLED
void drawOled() {
  static uint32_t last = 0;
  if (millis() - last < 200) return;
  last = millis();
  oled.clearBuffer();
  oled.setFont(u8g2_font_6x12_tf);
  char l[32];
  snprintf(l, sizeof l, "%s %s", modeName(), armed() ? "ARMED" : "safe");
  oled.drawStr(0, 10, l);
  snprintf(l, sizeof l, "T %5.0fg  %4.1fA", live.thrust_g, live.current_A); oled.drawStr(0, 24, l);
  snprintf(l, sizeof l, "U %4.1fV  %5.0fW", live.voltage_V, live.elecPower()); oled.drawStr(0, 36, l);
  snprintf(l, sizeof l, "%5.0frpm %4.2fg/W", live.rpm, live.gPerW()); oled.drawStr(0, 48, l);
  snprintf(l, sizeof l, "M %.3fNm  %2.0fC", live.torque_Nm, live.motor_temp_C); oled.drawStr(0, 60, l);
  oled.sendBuffer();
}

// ---------------------------------------------------------------- setup / loop
void loadCalibration() {
  if (!LittleFS.exists("/cal.json")) return;
  File f = LittleFS.open("/cal.json", "r");
  String s = f.readString();
  f.close();
  sscanf(s.c_str(), "{\"thrust\":%f,\"torque\":%f,\"poles\":%d}", &thrustScale, &torqueScale, &motorPoles);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_ESTOP, INPUT_PULLUP);
  pinMode(PIN_ARM, INPUT_PULLUP);
  attachInterrupt(PIN_ESTOP, onEstop, RISING);
  esc.begin(PIN_DSHOT);
  for (int i = 0; i < 300; i++) { esc.send(0); delay(2); }  // ESC arming sequence: zero throttle
  tlmReader.begin(Serial1, PIN_ESC_TLM_RX);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);
  hxThrust.begin(PIN_HX_THRUST_DT, PIN_HX_THRUST_SCK);
#if HAS_TORQUE
  hxTorque.begin(PIN_HX_TORQUE_DT, PIN_HX_TORQUE_SCK);
#endif
  ina.begin();
  ina.setMaxCurrentShunt(100.0f, 0.00075f);  // 100 A / 75 mV shunt
  ina.setAverage(INA226_4_SAMPLES);
  mlx.begin();
  adxlBegin();
  oled.begin();

  LittleFS.begin(true);
  loadCalibration();
  hxThrust.tare(20);
#if HAS_TORQUE
  hxTorque.tare(20);
#endif

  WiFi.softAP(AP_SSID, AP_PASS);
  setupWeb();
  Serial.printf("ThrustLab ready: connect to Wi-Fi '%s', open http://%s\n", AP_SSID, WiFi.softAPIP().toString().c_str());
}

void loop() {
  readSensors();
  checkLimits();
  if (mode == Mode::AUTO_TEST) runAutoTest();
  if (mode != Mode::MANUAL && mode != Mode::AUTO_TEST) throttle = 0;

  // DShot frame every loop (~1 kHz is fine for AM32); request telemetry every 10th frame
  static uint8_t k = 0;
  esc.send(throttle, (++k % 10) == 0);

  web.handleClient();
  drawOled();
  delay(1);
}
