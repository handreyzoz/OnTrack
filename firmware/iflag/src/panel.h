// Onde cada ponto da imagem fica no painel. Usado pelo firmware (src/) e pelo programa de atualização (boot/).
#pragma once

#include <stdint.h>

constexpr uint32_t PANEL_SIDE = 8;
constexpr uint32_t LED_COUNT = PANEL_SIDE * PANEL_SIDE;

// Posição destes ajustes na lista do settings.cpp. O programa de atualização lê os três direto da flash, e só o ST-Link
// troca ele: não mude a ordem.
enum { SETTING_ROT, SETTING_FLIP, SETTING_ZIGZAG };

// Número do LED, na ordem do fio de dados. x vai da esquerda para a direita e y de cima para baixo, para quem olha.
// rot: quantos quartos de volta a imagem gira no sentido horário. flip: espelha a imagem antes de girar.
// zigzag: no painel, uma linha vai e a seguinte volta.
static inline uint32_t panelLed(uint32_t x, uint32_t y, uint32_t rot, bool flip, bool zigzag) {
  constexpr uint32_t LAST = PANEL_SIDE - 1;
  if (flip) x = LAST - x;
  for (rot &= 3; rot; rot--) {
    const uint32_t old = x;
    x = LAST - y;
    y = old;
  }
  if (zigzag && y % 2) x = LAST - x;
  return y * PANEL_SIDE + x;
}
