#pragma once
#include <Arduino.h>
// Minimal DShot600 sender on the ESP32 RMT peripheral (legacy driver, works on IDF 4.4 and 5.x).
class DShot {
 public:
  bool begin(int pin);
  // throttle 0..1999 (0 = disarmed/stop), telemetry=true asks ESC to send a KISS frame on the tlm wire
  void send(uint16_t throttle, bool telemetry = false);
  void sendCommand(uint8_t cmd, bool telemetry = false);  // 1..47, e.g. 21 = spin direction normal
 private:
  void write(uint16_t value11, bool tlm);
  int channel_ = 0;
};
