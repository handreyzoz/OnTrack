// Acesso à flash do chip. Os testes no PC trocam este arquivo por uma flash de mentira.
#pragma once

#include <stdint.h>

const uint8_t* flashAt(uint32_t address);
bool flashErase(uint32_t page);  // apaga 1 KB, em uns 30 ms
bool flashWrite(uint32_t address, const uint8_t* data, uint32_t len);  // len par; confere o que gravou
// CRC-32 (o do zip) em partes: comece com crcBegin. len múltiplo de 4.
void crcBegin();
void crcAdd(const uint8_t* data, uint32_t len);
uint32_t crcEnd();
