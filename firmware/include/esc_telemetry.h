#pragma once
#include <Arduino.h>
// KISS / BLHeli32 / AM32 ESC telemetry: 10-byte frame, 115200 baud, CRC8 (poly 0x07, reflected-style table)
struct EscTelemetry {
  float temperatureC = NAN, voltage = NAN, current = NAN;
  uint16_t consumption_mAh = 0;
  uint32_t erpm = 0;
  uint32_t lastUpdateMs = 0;
  uint32_t crcErrors = 0;
};

class EscTelemetryReader {
 public:
  void begin(HardwareSerial& s, int rxPin) { s_ = &s; s.begin(115200, SERIAL_8N1, rxPin, -1); }
  bool poll(EscTelemetry& out);  // returns true when a full valid frame was decoded
 private:
  HardwareSerial* s_ = nullptr;
  uint8_t buf_[10];
  uint8_t n_ = 0;
  uint32_t lastByte_ = 0;
};
