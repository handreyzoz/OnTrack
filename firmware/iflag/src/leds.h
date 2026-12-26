// Painel de LEDs: mostra o que o SimHub manda, dentro do limite de corrente. Sem ele, a animação de espera.
#pragma once

#include "config.h"

void ledsBegin();
// Relatório de LEDs do SimHub, sem o byte do ID: início, quantidade, marca de desenho e as cores.
// A imagem vem linha por linha, a partir do canto de cima à esquerda, em 4 relatórios.
void ledsSimHubReport(const uint8_t* data, uint16_t len, uint32_t now);
// Acende ponto por ponto na ordem de leitura, mostra um F verde e pisca vermelho 1 vez, verde 2 e azul 3
void ledsTest(uint32_t now);
bool simHubActive();
void ledsLoop(uint32_t now, bool suspended);
