#include "esc_telemetry.h"

static uint8_t crc8_update(uint8_t crc, uint8_t b) {
  crc ^= b;
  for (int i = 0; i < 8; i++) crc = (crc & 0x80) ? (crc << 1) ^ 0x07 : (crc << 1);
  return crc;
}

bool EscTelemetryReader::poll(EscTelemetry& t) {
  bool got = false;
  while (s_ && s_->available()) {
    uint32_t now = millis();
    if (now - lastByte_ > 3) n_ = 0;  // frame gap -> resync
    lastByte_ = now;
    buf_[n_++] = s_->read();
    if (n_ == 10) {
      n_ = 0;
      uint8_t crc = 0;
      for (int i = 0; i < 9; i++) crc = crc8_update(crc, buf_[i]);
      if (crc != buf_[9]) { t.crcErrors++; continue; }
      t.temperatureC = buf_[0];
      t.voltage = ((buf_[1] << 8) | buf_[2]) / 100.0f;
      t.current = ((buf_[3] << 8) | buf_[4]) / 100.0f;
      t.consumption_mAh = (buf_[5] << 8) | buf_[6];
      t.erpm = ((buf_[7] << 8) | buf_[8]) * 100UL;
      t.lastUpdateMs = millis();
      got = true;
    }
  }
  return got;
}
