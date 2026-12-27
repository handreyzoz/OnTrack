// O que o OnTrack muda e fica gravado na button box: os ajustes e as teclas da tela (keys.h).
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
extern int32_t sBack;        // segundos sem mexer até o modo OnTrack voltar para o jogo
extern int32_t sBright;      // luz da tela, em %

extern const Setting SETTINGS[];
extern const size_t SETTINGS_COUNT;

// Chame antes do cão de guarda: às vezes apaga o setor, e isso para o processador por até 0,5 s
void settingsLoad();
// Põe o valor dentro da faixa e marca para gravar. Devolve false se a chave não existe.
bool settingsSet(const char* key, long value);
// As teclas mudaram: grava daqui a pouco
void settingsKeysChanged();
// Grava na flash um pouco depois da última mudança
void settingsLoop(uint32_t now);
// Grava já, se houver mudança
void settingsSave();
