#include "settings.h"

#include <Arduino.h>

#include "image.h"
#include "keys.h"

int32_t sEncMs, sDebounceMs, sBack, sBright;

// Ajuste novo entra no fim da lista: a posição é o lugar dele na flash
const Setting SETTINGS[] = {
    {"encms", &sEncMs, 10, 200, 50},
    {"debounce", &sDebounceMs, 1, 30, 5},
    {"back", &sBack, 0, 60, 10},
    {"bright", &sBright, 10, 100, 80},
};
const size_t SETTINGS_COUNT = sizeof(SETTINGS) / sizeof(SETTINGS[0]);

static constexpr uint32_t SAVE_DELAY_MS = 1500;  // junta várias mudanças numa gravação só

// O setor só se apaga inteiro, e isso para os botões. Por isso ele é dividido em duas filas, a dos ajustes e a das teclas, e cada
// gravação usa o próximo lugar da fila dela; vale a última que estiver inteira. Com uma fila cheia, o setor é apagado. Para isso não
// acontecer no meio de um jogo, ele já é apagado ao ligar quando faltam poucos lugares.
struct Record {
  uint16_t magic, count;
  int16_t values[29];
  uint16_t sum;
};
struct KeysRecord {
  uint16_t magic, count;
  Key keys[KEY_COUNT];
  uint16_t spare, sum;
};
static_assert(sizeof(Record) == 64 && SETTINGS_COUNT <= 29);
static_assert(sizeof(Key) == 30 && sizeof(KeysRecord) == 548);

struct Queue {
  uint32_t start, size, slots, spare;  // `spare`: com menos lugares que isto, apaga ao ligar
  uint32_t next;
};
static constexpr uint32_t SETTINGS_PART = 4096;
static Queue settings = {SETTINGS_START, sizeof(Record), SETTINGS_PART / sizeof(Record), 16, 0};
static Queue keyboard = {SETTINGS_START + SETTINGS_PART, sizeof(KeysRecord), (SETTINGS_SIZE - SETTINGS_PART) / sizeof(KeysRecord), 5, 0};
static constexpr uint16_t MAGIC = 0x584F, KEYS_MAGIC = 0x4B4F;

// A soma fica nos 2 últimos bytes da gravação
static uint16_t checksum(const uint16_t* words, uint32_t size) {
  uint16_t sum = 0x5A5A;
  for (uint32_t i = 0; i < size / 2 - 1; i++) sum = (uint16_t)((sum << 1) | (sum >> 15)) ^ words[i];
  return sum;
}

// A última gravação inteira da fila, ou nullptr. Acerta também o próximo lugar livre.
static const void* newest(Queue& q, uint16_t magic) {
  const uint16_t* found = nullptr;
  q.next = 0;
  for (uint32_t i = 0; i < q.slots; i++) {
    const uint16_t* words = (const uint16_t*)(q.start + i * q.size);
    bool blank = true;
    for (uint32_t w = 0; blank && w < q.size / 2; w++) blank = words[w] == 0xFFFF;
    if (blank) continue;
    q.next = i + 1;
    if (words[0] == magic && words[q.size / 2 - 1] == checksum(words, q.size)) found = words;
  }
  return found;
}

static void append(Queue& q, void* record) {
  uint16_t half[sizeof(KeysRecord) / 2];
  memcpy(half, record, q.size);  // com um ponteiro no lugar das cópias, o compilador descarta a marca e a soma
  half[q.size / 2 - 1] = checksum(half, q.size);
  for (uint32_t i = 0; i < q.size / 4; i++) {
    uint32_t word;
    memcpy(&word, half + 2 * i, 4);
    HAL_FLASH_Program(FLASH_TYPEPROGRAM_WORD, q.start + q.next * q.size + 4 * i, word);
  }
  q.next++;
}

static void appendSettings() {
  Record r;
  memset(&r, 0, sizeof(r));
  r.magic = MAGIC;
  r.count = SETTINGS_COUNT;
  for (size_t i = 0; i < SETTINGS_COUNT; i++) r.values[i] = (int16_t)*SETTINGS[i].value;
  append(settings, &r);
}

static void appendKeys() {
  KeysRecord r;
  memset(&r, 0, sizeof(r));
  r.magic = KEYS_MAGIC;
  r.count = KEY_COUNT;
  memcpy(r.keys, keys, sizeof(r.keys));
  append(keyboard, &r);
}

static bool dirty = false, keysDirty = false;
static uint32_t changedAt = 0;

static void eraseSector() {
  FLASH_EraseInitTypeDef erase = {};
  erase.TypeErase = FLASH_TYPEERASE_SECTORS;
  erase.Sector = FLASH_SECTOR_1;  // SETTINGS_START
  erase.NbSectors = 1;
  erase.VoltageRange = FLASH_VOLTAGE_RANGE_3;
  uint32_t failed;
  HAL_FLASHEx_Erase(&erase, &failed);
  settings.next = keyboard.next = 0;
}

static void write(bool erase) {
  HAL_FLASH_Unlock();
  if (erase || settings.next >= settings.slots || keyboard.next >= keyboard.slots) {
    eraseSector();
    dirty = keysDirty = true;
  }
  if (dirty) appendSettings();
  if (keysDirty) appendKeys();
  HAL_FLASH_Lock();
  dirty = keysDirty = false;
}

void settingsLoad() {
  for (size_t i = 0; i < SETTINGS_COUNT; i++) *SETTINGS[i].value = SETTINGS[i].def;
  keysDefault();
  if (const Record* found = (const Record*)newest(settings, MAGIC))
    for (size_t i = 0; i < found->count && i < SETTINGS_COUNT; i++)
      *SETTINGS[i].value = constrain((int32_t)found->values[i], SETTINGS[i].min, SETTINGS[i].max);
  if (const KeysRecord* found = (const KeysRecord*)newest(keyboard, KEYS_MAGIC))
    if (found->count == KEY_COUNT) memcpy(keys, found->keys, sizeof(keys));
  if (settings.next > settings.slots - settings.spare || keyboard.next > keyboard.slots - keyboard.spare) write(true);
}

void settingsKeysChanged() {
  keysDirty = true;
  changedAt = millis();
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
  if (dirty || keysDirty) write(false);
}
