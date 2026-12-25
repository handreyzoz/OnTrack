// Atualização pelo USB: passa a vez para o programa que fica no começo da flash (boot/).
#pragma once

#include <stdint.h>

// Versão do programa de atualização, ou 0 se a placa não tem
uint32_t updateBootVersion();
// Reinicia no modo de atualização daqui a pouco, para dar tempo de a resposta sair
void updateRequest(uint32_t now);
void updateLoop(uint32_t now);
