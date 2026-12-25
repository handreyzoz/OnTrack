// Botões e encoders.
#pragma once

#include "config.h"

constexpr uint8_t BUTTON_COUNT = sizeof(BUTTON_PINS) / sizeof(BUTTON_PINS[0]);
constexpr uint8_t ENCODER_COUNT = sizeof(ENCODER_PINS) / sizeof(ENCODER_PINS[0]);
constexpr uint8_t TOTAL_BUTTONS = BUTTON_COUNT + 2 * ENCODER_COUNT;
static_assert(TOTAL_BUTTONS <= 32, "O controle de jogo tem no máximo 32 botões");

void inputsBegin();
// Lê tudo e devolve os botões apertados: o bit 0 é o botão 1
uint32_t inputsRead(uint32_t now);
