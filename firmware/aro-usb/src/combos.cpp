#include "combos.h"

static constexpr uint32_t FORGET_MS = 12000;  // o app fechou, ou a conversa caiu

static uint32_t combos[MAX_COMBOS];
static uint8_t comboCount = 0;
static uint32_t heardAt = 0;

static uint32_t last = 0;
static uint32_t held = 0;    // apertados, esperando para ver se viram combinação
static uint32_t hidden = 0;  // já viraram: o jogo não vê até soltar
static uint32_t taps = 0;    // soltos sem virar: o toque que o jogo está vendo agora
static uint32_t tapUntil[32];

void combosSet(const uint32_t* list, uint8_t count, uint32_t now) {
  comboCount = count < MAX_COMBOS ? count : MAX_COMBOS;
  for (uint8_t i = 0; i < comboCount; i++) combos[i] = list[i];
  heardAt = now;
}

uint32_t combosWith(uint32_t button) {
  uint32_t all = 0;
  for (uint8_t i = 0; i < comboCount; i++)
    if (combos[i] & button) all |= combos[i];
  return all;
}

uint32_t combosFilter(uint32_t buttons, uint32_t waiting, uint32_t tapMs, uint32_t now) {
  if (comboCount && now - heardAt > FORGET_MS) comboCount = 0;
  const uint32_t pressed = buttons & ~last, released = last & ~buttons;
  const uint32_t seen = last & ~held & ~hidden;  // o jogo já viu apertados: ficam assim até soltar
  last = buttons;

  uint32_t members = 0, complete = 0;
  for (uint8_t i = 0; i < comboCount; i++) {
    members |= combos[i];
    if ((combos[i] & pressed) && (combos[i] & buttons) == combos[i]) complete |= combos[i];
  }

  for (uint32_t left = held & released; left; left &= left - 1) {
    const uint8_t i = __builtin_ctz(left);
    taps |= 1UL << i;
    tapUntil[i] = now + tapMs;
  }
  for (uint32_t left = taps; left; left &= left - 1) {
    const uint8_t i = __builtin_ctz(left);
    if ((int32_t)(now - tapUntil[i]) >= 0) taps &= ~(1UL << i);
  }

  hidden = (hidden | (complete & ~seen)) & buttons;
  held = (held | (pressed & members & waiting)) & buttons & ~hidden;
  return (buttons & ~held & ~hidden) | taps;
}
