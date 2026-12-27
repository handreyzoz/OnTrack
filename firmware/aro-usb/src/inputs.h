// Botões e encoders.
#pragma once

#include "config.h"

constexpr uint8_t BUTTON_COUNT = sizeof(BUTTON_PINS) / sizeof(BUTTON_PINS[0]);
constexpr uint8_t ENCODER_COUNT = sizeof(ENCODER_PINS) / sizeof(ENCODER_PINS[0]);
constexpr uint8_t TOTAL_BUTTONS = BUTTON_COUNT + 2 * ENCODER_COUNT;
// Os que podem esperar uma combinação: os giros de encoder são toques curtos, e as borboletas têm pressa
constexpr uint32_t WAITING_BUTTONS = ((1UL << BUTTON_COUNT) - 1) & ~(uint32_t)PADDLE_BUTTONS;
static_assert(TOTAL_BUTTONS <= 32, "O controle de jogo tem no máximo 32 botões");

void inputsBegin();
// Lê tudo e devolve os botões apertados: o bit 0 é o botão 1
uint32_t inputsRead(uint32_t now);
