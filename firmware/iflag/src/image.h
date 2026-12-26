// Divisão da flash e cabeçalho do firmware. Usado pelo iFlag (src/) e pelo programa de atualização (boot/).
// É a mesma divisão do aro, com outra marca: assim o iFlag recusa o firmware do aro, e o aro recusa o do iFlag.
#pragma once

#include <stdint.h>

// A Blue Pill tem 64 KB de flash, em páginas de 1 KB. O começo e o tamanho do firmware se repetem no platformio.ini.
constexpr uint32_t ROM_PAGE = 1024;
constexpr uint32_t BOOT_START = 0x08000000;                 // programa de atualização, 10 KB: só o ST-Link grava aqui
constexpr uint32_t APP_START = BOOT_START + 10 * ROM_PAGE;  // firmware do iFlag
constexpr uint32_t APP_MAX = 53 * ROM_PAGE;
constexpr uint32_t SETTINGS_START = APP_START + APP_MAX;    // ajustes, no último 1 KB: a atualização não mexe neles

// O firmware começa pela tabela de vetores do processador. As posições 7 a 10 dela não têm uso, e o
// tools/cabecalho.py grava ali, depois de compilar, o que permite conferir se o firmware está inteiro.
struct ImageHeader {
  uint32_t stack, reset, vectors[5];
  uint32_t size;     // em bytes, múltiplo de 4
  uint32_t crc;      // CRC-32 (o do zip) de tudo, menos deste campo
  uint32_t magic;
  uint32_t version;  // 1.0.0 é 0x00010000
};
constexpr uint32_t APP_MAGIC = 0x3146544F;   // "OTF1": firmware do iFlag
constexpr uint32_t BOOT_MAGIC = 0x3142544F;  // "OTB1": o programa de atualização

// Ajustes na flash: esta marca, a quantidade, os valores e uma soma de conferência, todos de 16 bits
constexpr uint16_t SETTINGS_MAGIC = 0x4F46;

// Recados entre os dois, em registradores que sobrevivem a um reinício
constexpr uint16_t ASK_UPDATE = 0xA5B1;  // BKP->DR1: fique no modo de atualização
constexpr uint16_t ASK_RUN = 0xA5C2;     // BKP->DR1: abra o firmware direto
// BKP->DR2: quantas vezes seguidas o firmware travou. Ele zera depois de funcionar por um tempo.
constexpr uint16_t MAX_CRASHES = 5;
