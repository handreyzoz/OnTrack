// Conversa com o app OnTrack: uma mensagem JSON por linha (PROTOCOLO.md).
#pragma once

#include <stdint.h>

// Relatório vindo do app, sem o byte do ID: tamanho e texto
void appReceive(const uint8_t* data, uint16_t len);
// Manda as respostas e o estado
void appLoop(uint32_t now, uint32_t buttons);
