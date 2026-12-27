// Divisão da flash e cabeçalho do firmware. Usado pela button box (src/) e pelo programa de atualização (boot/).
#pragma once

#include <stdint.h>

// O F407VE tem 512 KB de flash, em setores que só se apagam inteiros: 4 de 16 KB, 1 de 64 KB e 3 de 128 KB.
// O começo e o tamanho do firmware se repetem no platformio.ini.
constexpr uint32_t ROM_PAGE = 1024;                        // o pedaço que o boot/receiver.cpp do aro grava por vez
constexpr uint32_t BOOT_START = 0x08000000;                // setor 0: programa de atualização, só o ST-Link grava aqui
constexpr uint32_t SETTINGS_START = 0x08004000;            // setor 1: ajustes, a atualização não mexe neles
constexpr uint32_t SETTINGS_SIZE = 16 * 1024;
constexpr uint32_t APP_START = 0x08008000;                 // setores 2 a 7: firmware
constexpr uint32_t APP_MAX = 480 * 1024;

// O firmware começa pela tabela de vetores do processador. As posições 7 a 10 dela não têm uso, e o
// tools/cabecalho.py grava ali, depois de compilar, o que permite conferir se o firmware está inteiro.
struct ImageHeader {
  uint32_t stack, reset, vectors[5];
  uint32_t size;     // em bytes, múltiplo de 4
  uint32_t crc;      // CRC-32 (o do zip) de tudo, menos deste campo
  uint32_t magic;
  uint32_t version;  // 1.0.0 é 0x00010000
};
constexpr uint32_t APP_MAGIC = 0x3158544F;   // "OTX1": firmware da button box. O do aro e o do iFlag são recusados
constexpr uint32_t BOOT_MAGIC = 0x3142544F;  // "OTB1": o programa de atualização

// Recados entre os dois, em registradores que sobrevivem a um reinício
constexpr uint32_t ASK_UPDATE = 0xA5B1;  // RTC->BKP0R: fique no modo de atualização
constexpr uint32_t ASK_RUN = 0xA5C2;     // RTC->BKP0R: abra o firmware direto
// RTC->BKP1R: quantas vezes seguidas o firmware travou. Ele zera depois de funcionar por um tempo.
constexpr uint32_t MAX_CRASHES = 5;
