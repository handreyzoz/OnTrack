// Ajustes que o OnTrack muda e que ficam gravados no aro.
#pragma once

#include <stddef.h>
#include <stdint.h>

struct Setting {
  const char* key;  // chave no JSON de config (PROTOCOLO.md)
  int32_t* value;
  int32_t min, max, def;
};

extern int32_t sEncMs;       // ms de cada toque de encoder
extern int32_t sDebounceMs;  // ms ignorando a trepidação depois de cada mudança
extern int32_t sBright;      // brilho dos LEDs, em %
extern int32_t sLedRev;      // 1 inverte a ordem dos LEDs
extern int32_t sIdle;        // animação de espera: 0 apagado, 1 arco-íris, 2 cometa, 3 cor fixa
extern int32_t sIdleRgb[3];  // cor do cometa e da cor fixa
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
