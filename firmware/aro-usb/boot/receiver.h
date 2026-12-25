// Recebe o firmware novo pelo USB e grava (seção "Atualização" do PROTOCOLO.md).
#pragma once

#include <stdint.h>

constexpr uint8_t BOOT_VERSION = 1;

enum Command : uint8_t { CMD_INFO = 1, CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN };
enum Status : uint8_t { ST_OK, ST_SIZE, ST_ORDER, ST_IMAGE, ST_FLASH, ST_COMMAND };

struct __attribute__((packed)) Reply {
  uint8_t command;   // o que está sendo respondido
  uint8_t status;
  uint8_t boot;      // versão do programa de atualização
  uint8_t valid;     // 1 se há um firmware inteiro gravado
  uint32_t next;     // próxima posição esperada
  uint32_t size;     // tamanho do que está chegando, ou 0
  uint32_t max;      // maior firmware que cabe
  uint32_t version;  // versão do firmware gravado, ou 0
};

// Confere o firmware gravado inteiro
bool appValid();
// Trata um comando e monta a resposta
void receive(const uint8_t* data, uint32_t len, Reply& reply);
// De 0 a 100, ou -1 se nada está chegando
int receiveProgress();
