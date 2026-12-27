// Os setores da flash do F407VE, que só se apagam inteiros.
#pragma once

#include "image.h"

constexpr uint32_t SECTOR_STARTS[] = {0x08000000, 0x08004000, 0x08008000, 0x0800C000,
                                      0x08010000, 0x08020000, 0x08040000, 0x08060000};

// O receiver.cpp pede para apagar de 1 em 1 KB, em ordem, e deixa o primeiro 1 KB do firmware por último.
// Devolve o setor a apagar neste pedido, ou -1 se ele já foi apagado num pedido anterior.
constexpr int sectorToErase(uint32_t page) {
  if (page == APP_START) return -1;                  // sai com o segundo 1 KB, que vem antes
  if (page == APP_START + ROM_PAGE) page = APP_START;
  for (int i = 0; i < 8; i++)
    if (SECTOR_STARTS[i] == page) return i;
  return -1;
}
