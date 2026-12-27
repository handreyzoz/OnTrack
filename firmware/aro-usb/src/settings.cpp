#include "settings.h"

#include <Arduino.h>
#include <utility/stm32_eeprom.h>  // da biblioteca EEPROM do núcleo STM32

#include "idle.h"

int32_t sEncMs, sDebounceMs, sBright, sLedRev, sIdle, sIdleRgb[3], sIdleBright;

// Ajuste novo entra no fim da lista: a posição é o lugar dele na flash
const Setting SETTINGS[] = {
    {"encms", &sEncMs, 10, 200, 50},
    {"debounce", &sDebounceMs, 1, 30, 5},
    {"bright", &sBright, 0, 100, 30},
    {"ledrev", &sLedRev, 0, 1, 0},
    {"idle", &sIdle, 0, IDLE_COUNT - 1, 1},
    {"idler", &sIdleRgb[0], 0, 255, 0},
    {"idleg", &sIdleRgb[1], 0, 255, 80},
    {"idleb", &sIdleRgb[2], 0, 255, 255},
    {"idlebr", &sIdleBright, 0, 100, 50},
};
const size_t SETTINGS_COUNT = sizeof(SETTINGS) / sizeof(SETTINGS[0]);

static constexpr uint16_t MAGIC = 0x4F54;
static constexpr uint32_t SAVE_DELAY_MS = 1500;  // junta várias mudanças numa gravação só

// Na flash: marca, quantidade de ajustes, valores e soma de conferência, todos de 16 bits
static uint16_t readWord(size_t i) {
  return eeprom_buffered_read_byte(2 * i) | (eeprom_buffered_read_byte(2 * i + 1) << 8);
}

static void writeWord(size_t i, uint16_t v) {
  eeprom_buffered_write_byte(2 * i, v & 0xFF);
  eeprom_buffered_write_byte(2 * i + 1, v >> 8);
}

static uint16_t checksum(size_t words) {
  uint16_t sum = 0x5A5A;
  for (size_t i = 0; i < words; i++) sum = (uint16_t)((sum << 1) | (sum >> 15)) ^ readWord(i);
  return sum;
}

static bool dirty = false;
static uint32_t changedAt = 0;

void settingsLoad() {
  for (size_t i = 0; i < SETTINGS_COUNT; i++) *SETTINGS[i].value = SETTINGS[i].def;
  eeprom_buffer_fill();
  const size_t saved = readWord(1);
  if (readWord(0) != MAGIC || saved > 64 || readWord(2 + saved) != checksum(2 + saved)) return;
  for (size_t i = 0; i < saved && i < SETTINGS_COUNT; i++) {
    const Setting& s = SETTINGS[i];
    *s.value = constrain((int32_t)(int16_t)readWord(2 + i), s.min, s.max);
  }
}

bool settingsSet(const char* key, long value) {
  for (size_t i = 0; i < SETTINGS_COUNT; i++) {
    const Setting& s = SETTINGS[i];
    if (strcmp(s.key, key) != 0) continue;
    const int32_t v = constrain(value, (long)s.min, (long)s.max);
    if (v != *s.value) {
      *s.value = v;
      dirty = true;
      changedAt = millis();
    }
    return true;
  }
  return false;
}

void settingsLoop(uint32_t now) {
  if (now - changedAt >= SAVE_DELAY_MS) settingsSave();
}

void settingsSave() {
  if (!dirty) return;
  dirty = false;
  writeWord(0, MAGIC);
  writeWord(1, SETTINGS_COUNT);
  for (size_t i = 0; i < SETTINGS_COUNT; i++) writeWord(2 + i, (uint16_t)*SETTINGS[i].value);
  writeWord(2 + SETTINGS_COUNT, checksum(2 + SETTINGS_COUNT));
  eeprom_buffer_flush();  // para o processador por uns 40 ms
}
