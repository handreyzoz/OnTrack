// Ajustes que o OnTrack muda e que ficam gravados no iFlag.
#pragma once

#include <stddef.h>
#include <stdint.h>

struct Setting {
  const char* key;  // chave no JSON de config (PROTOCOLO.md)
  int32_t* value;
  int32_t min, max, def;
};

extern int32_t sRot;         // quartos de volta da imagem, no sentido horário
extern int32_t sFlip;        // 1 espelha a imagem
extern int32_t sZigzag;      // 1 se as linhas do painel vão e voltam
extern int32_t sBright;      // brilho dos LEDs, em %
extern int32_t sIdle;        // espera, sem o SimHub: 0 apagado, 1 arco-íris, 2 cor fixa
extern int32_t sIdleRgb[3];  // a cor fixa
extern int32_t sIdleBright;  // brilho da espera, em % de sBright

extern const Setting SETTINGS[];
extern const size_t SETTINGS_COUNT;

void settingsLoad();
// Põe o valor dentro da faixa e marca para gravar. Devolve false se a chave não existe.
bool settingsSet(const char* key, long value);
// Grava na flash um pouco depois da última mudança
void settingsLoop(uint32_t now);
// Grava já, se houver mudança
void settingsSave();
