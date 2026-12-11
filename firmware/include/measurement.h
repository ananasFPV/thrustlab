#pragma once
#include <Arduino.h>

// One synchronous sample of every channel (≈80 Hz, paced by the HX711 thrust ADC)
struct Sample {
  uint32_t t_ms = 0;
  uint16_t throttle = 0;     // 0..1999 DShot
  float thrust_g = 0;        // load cell 5 kg
  float torque_Nm = 0;       // load cell 1 kg * lever arm
  float voltage_V = 0;       // INA226 bus
  float current_A = 0;       // INA226 shunt
  float rpm = 0;             // ESC telemetry eRPM / pole pairs
  float motor_temp_C = NAN;  // MLX90614 object temperature
  float esc_temp_C = NAN;    // ESC telemetry
  float vib_g = 0;           // accelerometer RMS (AC part)

  float elecPower() const { return voltage_V * current_A; }
  float mechPower() const { return torque_Nm * rpm * 2.0f * PI / 60.0f; }
  float gPerW() const { return elecPower() > 1.0f ? thrust_g / elecPower() : 0; }
  float motorEff() const { return elecPower() > 1.0f ? mechPower() / elecPower() : 0; }
  float propGPerWmech() const { return mechPower() > 1.0f ? thrust_g / mechPower() : 0; }
};

// Averaged result of one throttle step in an automated test
struct StepResult {
  uint16_t throttlePct;
  Sample avg;
  float thrustStd;  // stability of reading
};
