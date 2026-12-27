#include "keys.h"

#include <string.h>

#include "art.h"

Key keys[KEY_COUNT];

struct Default {
  const char* icon;
  uint8_t kind;
  uint16_t value;
  const char* name;
};
static const Default DEFAULTS[KEY_COUNT] = {
    // Carro
    {"key", KEY_GAME, 19, "Ignição"},
    {"power", KEY_GAME, 20, "Partida"},
    {"limit", KEY_GAME, 21, "Limitador"},
    {"low", KEY_GAME, 22, "Farol"},
    {"high", KEY_GAME, 23, "Lampejo"},
    {"wiper", KEY_GAME, 24, "Limpador"},
    // Boxes
    {"left", KEY_GAME, 25, "Anterior"},
    {"up", KEY_GAME, 26, "Subir"},
    {"right", KEY_GAME, 27, "Próxima"},
    {"minus", KEY_GAME, 28, "Menos"},
    {"down", KEY_GAME, 29, "Descer"},
    {"plus", KEY_GAME, 30, "Mais"},
    // Atalhos
    {"rec", KEY_KEYBOARD, 0x0142, "Gravar"},       // Ctrl + F9
    {"photo", KEY_KEYBOARD, 0x0045, "Foto"},       // F12
    {"micoff", KEY_KEYBOARD, 0x0110, "Microfone"},  // Ctrl + M
    {"play", KEY_MEDIA, 0x00CD, "Música"},
    {"voldown", KEY_MEDIA, 0x00EA, "Volume"},
    {"volup", KEY_MEDIA, 0x00E9, "Volume"},
};

static uint8_t iconAt(const char* name) {
  for (uint8_t i = 0; i < ICON_COUNT; i++)
    if (!strcmp(ICONS[i].name, name)) return i;
  return NO_ICON;
}

const char* keysIcon(const Key& key) { return key.icon < ICON_COUNT ? ICONS[key.icon].name : ""; }

bool keysSet(uint8_t index, const char* icon, uint8_t kind, uint16_t value, const char* name) {
  if (index >= KEY_COUNT) return false;
  switch (kind) {
    case KEY_NONE: value = 0; break;
    case KEY_GAME: if (value < 1 || value > 32) return false; break;
    case KEY_KEYBOARD: if (!value || value > 0x0FFF) return false; break;
    case KEY_MEDIA: if (!value || value > 0x03FF) return false; break;
    case KEY_TUNE: if (value > 5) return false; break;
    case KEY_SCENE: if (value >= SCENE_COUNT) return false; break;
    default: return false;
  }
  Key key;
  memset(&key, 0, sizeof(key));  // as sobras do nome entram na soma da gravação
  key.value = value;
  key.icon = iconAt(icon);
  key.kind = kind;
  size_t n = strlen(name);
  if (n > KEY_NAME_MAX) {
    n = KEY_NAME_MAX;
    while (n && (name[n] & 0xC0) == 0x80) n--;  // não corta uma letra no meio
  }
  memcpy(key.name, name, n);
  keys[index] = key;
  return true;
}

void keysDefault() {
  for (uint8_t i = 0; i < KEY_COUNT; i++) {
    const Default& d = DEFAULTS[i];
    keysSet(i, d.icon, d.kind, d.value, d.name);
  }
}

// ---------------------------------------------------------------- o dedo

static constexpr uint32_t HOLD_MS = 60, GAP_MS = 40;  // o jogo pode olhar os botões só a cada 16 ou 33 ms

static Key held;  // uma cópia: o app pode editar a tecla com o dedo nela
static bool holding = false, finger = false;
static int waiting = -1;
static uint32_t heldAt = 0, freeAt = 0;

void keysPress(uint8_t index) {
  waiting = index;
  finger = true;
}

void keysRelease() { finger = false; }

KeyOutput keysRead(uint32_t now) {
  if (holding && now - heldAt >= HOLD_MS && (!finger || waiting >= 0)) {
    holding = false;
    freeAt = now + GAP_MS;
  }
  if (!holding && waiting >= 0 && (int32_t)(now - freeAt) >= 0) {
    held = keys[waiting];
    waiting = -1;
    holding = true;
    heldAt = now;
  }
  KeyOutput out = {0, 0, 0, 0};
  if (!holding) return out;
  if (held.kind == KEY_GAME) out.buttons = 1UL << (held.value - 1);
  if (held.kind == KEY_KEYBOARD) {
    out.mods = held.value >> 8;
    out.key = held.value & 0xFF;
  }
  if (held.kind == KEY_MEDIA) out.media = held.value;
  return out;
}
