// Barra de LEDs: mostra o que o SimHub manda, dentro do limite de corrente. Sem ele, a animação de espera.
#pragma once

#include "config.h"

void ledsBegin();
// Relatório de LEDs do SimHub, sem o byte do ID: início, quantidade, marca de desenho e as cores
void ledsSimHubReport(const uint8_t* data, uint16_t len, uint32_t now);
// Enche de branco a partir do primeiro LED; depois vermelho pisca 1 vez, verde 2 e azul 3
void ledsTest(uint32_t now);
bool simHubActive();
// Aviso de quem lê o jogo. Sem jogo, a espera aparece mesmo com o SimHub aberto, se ele deixar tudo apagado.
void ledsGame(bool running, uint32_t now);
void ledsLoop(uint32_t now, bool suspended);
