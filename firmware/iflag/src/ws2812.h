// Envio de cores para os WS2812B pelo SPI2 com DMA: não ocupa o processador nem atrasa o USB.
#pragma once

#include "config.h"

void ws2812Begin();
bool ws2812Busy();
// Envia as cores (R, G, B) na ordem do fio de dados. Não chamar com ws2812Busy().
void ws2812Send(const uint8_t rgb[LED_COUNT][3]);
