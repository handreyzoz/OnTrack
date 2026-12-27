// Animações de espera do painel. Cada uma é uma conta só do tempo e do lugar do ponto: não guarda nada de um quadro para o outro.
#pragma once

#include "config.h"

// Os valores de "idle" no PROTOCOLO.md. O número fica gravado no iFlag: uma nova entra no fim.
enum IdleKind : uint8_t {
  IDLE_OFF, IDLE_RAINBOW, IDLE_SOLID,
  IDLE_TRACK, IDLE_RAIN, IDLE_RIPPLES, IDLE_SNAKE, IDLE_CHECKERED, IDLE_BRAZIL, IDLE_COUNTDOWN, IDLE_FIRE, IDLE_PLASMA, IDLE_HEART,
  IDLE_LOGO,
  IDLE_COUNT
};

// ms: há quanto tempo a animação está no painel. color: a cor escolhida, de 0 a 255 por canal.
// frame: a luz de cada ponto, linha por linha, até 255 * 256.
void idleDraw(uint8_t kind, uint32_t ms, const int32_t color[3], uint16_t frame[LED_COUNT][3]);
