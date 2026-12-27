// Animações de espera da barra. Cada uma é uma conta só do tempo e do lugar do LED: não guarda nada de um quadro para o outro.
#pragma once

#include "config.h"

// Os valores de "idle" no PROTOCOLO.md. O número fica gravado no aro: uma nova entra no fim.
enum IdleKind : uint8_t {
  IDLE_OFF, IDLE_RAINBOW, IDLE_COMET, IDLE_SOLID,
  IDLE_BREATHE, IDLE_CENTER, IDLE_WAVE, IDLE_STARS, IDLE_FIRE, IDLE_AURORA, IDLE_START, IDLE_REVS, IDLE_SAFETY_CAR, IDLE_BRAZIL,
  IDLE_COUNT
};

// color: a cor escolhida, de 0 a 255 por canal. frame: a luz de cada LED, até 255 * 256.
void idleDraw(uint8_t kind, uint32_t now, const int32_t color[3], uint16_t frame[LED_COUNT][3]);
