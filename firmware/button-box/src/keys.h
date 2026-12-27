// As teclas da tela: o que cada uma mostra e o que ela faz. Funcionam sem o app, que só as edita (PROTOCOLO.md).
#pragma once

#include <stdint.h>

enum KeyKind : uint8_t {
  KEY_NONE,      // vazia
  KEY_GAME,      // botão do controle: 1 a 32
  KEY_KEYBOARD,  // tecla do teclado: o código HID, mais 256 vezes Ctrl (1), Shift (2), Alt (4) e Windows (8)
  KEY_MEDIA,     // tecla de música ou volume: o código HID
  KEY_TUNE,      // abre um ajuste do OnTrack: 0 a 5
  KEY_SCENE,     // põe no ar uma tela da transmissão: 0 a 4
  KEY_KINDS
};

constexpr uint8_t KEY_PAGES = 3, KEYS_IN_PAGE = 6, KEY_COUNT = KEY_PAGES * KEYS_IN_PAGE;
constexpr uint8_t KEY_NAME_MAX = 24;  // em bytes: 12 letras com acento
constexpr uint8_t NO_ICON = 255;
constexpr uint8_t SCENE_COUNT = 5;

struct Key {
  uint16_t value;
  uint8_t icon;  // posição no ICONS (art.h), ou NO_ICON
  uint8_t kind;
  char name[KEY_NAME_MAX + 2];
};

extern Key keys[KEY_COUNT];

void keysDefault();
// Devolve false, sem mudar nada, se não existir essa tecla ou essa função
bool keysSet(uint8_t index, const char* icon, uint8_t kind, uint16_t value, const char* name);
const char* keysIcon(const Key& key);

// ---------- o dedo ----------
struct KeyOutput {
  uint32_t buttons;  // do controle de jogo, com o bit 0 no botão 1
  uint8_t mods, key;
  uint16_t media;
};

void keysPress(uint8_t index);
void keysRelease();
// O que o PC deve ver agora. Um toque rápido dura o bastante para o jogo perceber.
KeyOutput keysRead(uint32_t now);
