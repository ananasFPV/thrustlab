#include "dshot.h"
#include "driver/rmt.h"

// DShot600: bit period 1.67 us; '1' = 1.25 us high, '0' = 0.625 us high. RMT clock 80 MHz / 2 = 40 MHz (25 ns tick)
static constexpr uint16_t T_BIT = 67, T1H = 50, T0H = 25;

bool DShot::begin(int pin) {
  rmt_config_t cfg = RMT_DEFAULT_CONFIG_TX((gpio_num_t)pin, (rmt_channel_t)channel_);
  cfg.clk_div = 2;
  cfg.tx_config.idle_output_en = true;
  cfg.tx_config.idle_level = RMT_IDLE_LEVEL_LOW;
  if (rmt_config(&cfg) != ESP_OK) return false;
  return rmt_driver_install(cfg.channel, 0, 0) == ESP_OK;
}

void DShot::write(uint16_t value11, bool tlm) {
  uint16_t packet = (value11 << 1) | (tlm ? 1 : 0);
  uint16_t csum = (packet ^ (packet >> 4) ^ (packet >> 8)) & 0x0F;
  packet = (packet << 4) | csum;
  rmt_item32_t items[17];
  for (int i = 0; i < 16; i++) {
    bool one = packet & (0x8000 >> i);
    items[i].level0 = 1;
    items[i].duration0 = one ? T1H : T0H;
    items[i].level1 = 0;
    items[i].duration1 = T_BIT - items[i].duration0;
  }
  items[16].val = 0;  // end marker / inter-frame gap
  rmt_write_items((rmt_channel_t)channel_, items, 17, false);
}

void DShot::send(uint16_t throttle, bool telemetry) {
  // DShot throttle values 48..2047; 0 = stop
  uint16_t v = throttle == 0 ? 0 : constrain(throttle, 1, 1999) + 48;
  write(v, telemetry);
}

void DShot::sendCommand(uint8_t cmd, bool telemetry) { write(cmd, telemetry); }
