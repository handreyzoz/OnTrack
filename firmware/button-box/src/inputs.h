// Botões, o botão MODO e encoders.
#pragma once

#include <stdint.h>

void inputsBegin();
// Botões apertados agora, com o bit 0 no botão 1: os botões e depois os giros dos encoders
uint32_t inputsRead(uint32_t now);
bool inputsModeKey();
// Esquece os giros que ainda não viraram toque: eles eram de antes da troca de modo
void inputsDropTurns();
