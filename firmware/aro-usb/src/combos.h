// Esconde do jogo as combinações de botões que são atalho no OnTrack (`hide`, no PROTOCOLO.md).
// O app e o SimHub continuam vendo tudo: só o controle de jogo muda.
#pragma once

#include <stdint.h>

constexpr uint8_t MAX_COMBOS = 8;

// As combinações: em cada uma, o bit 0 é o botão 1. O app repete, e sem ele o aro esquece.
void combosSet(const uint32_t* combos, uint8_t count, uint32_t now);

// Todos os botões das combinações que têm este
uint32_t combosWith(uint32_t button);

// Recebe os botões apertados e devolve os que o jogo vê.
// `waiting`: os que podem esperar para saber se viram combinação. Eles só chegam ao jogo ao soltar, num toque de `tapMs`.
uint32_t combosFilter(uint32_t buttons, uint32_t waiting, uint32_t tapMs, uint32_t now);
