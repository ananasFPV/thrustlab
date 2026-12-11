#pragma once
// ---------------- Pin map (ESP32-S3 DevKitC-1) ----------------
#define PIN_DSHOT        4    // ESC signal (DShot600 via RMT)
#define PIN_ESC_TLM_RX   5    // ESC telemetry wire (KISS/AM32, 115200 8N1)
#define PIN_HX_THRUST_DT 6
#define PIN_HX_THRUST_SCK 7
// v2 (вертикальний стенд): датчика моменту немає. 1 = повернути другий HX711 і тензодатчик 1 кг
#define HAS_TORQUE 0
#define PIN_HX_TORQUE_DT 15
#define PIN_HX_TORQUE_SCK 16
#define PIN_I2C_SDA      8    // INA226, MLX90614, ADXL345, OLED
#define PIN_I2C_SCL      9
#define PIN_ESTOP        10   // NC mushroom button to GND -> HIGH = pressed / wire broken
#define PIN_ARM          11   // arm key, LOW = armed
#define PIN_ENC_A        12
#define PIN_ENC_B        13
#define PIN_ENC_BTN      14
#define PIN_BUZZER       17

// ---------------- Mechanics ----------------
constexpr float TORQUE_ARM_M   = 0.040f;   // lever arm of torque sensor
constexpr int   MOTOR_POLES    = 14;       // default, configurable from UI (eRPM -> RPM)

// ---------------- Safety limits (defaults, editable in UI) ----------------
constexpr float LIMIT_CURRENT_A  = 60.0f;
constexpr float LIMIT_THRUST_G   = 5200.0f;
constexpr float LIMIT_MOTOR_T_C  = 90.0f;
constexpr float LIMIT_VIBRATION_G = 6.0f;  // RMS of accel, abort on bent shaft / broken prop
constexpr uint32_t LINK_TIMEOUT_MS = 1500; // manual mode: stop if UI stops sending heartbeats

// ---------------- Wi-Fi access point ----------------
#define AP_SSID "ThrustLab"
#define AP_PASS "thrust1234"
