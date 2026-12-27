// As páginas da tela, e em que parte o dedo tocou. As teclas são da placa (keys.h) e funcionam sozinhas; o conteúdo dos Ajustes
// vem do OnTrack (PROTOCOLO.md).
#pragma once

#include <stdint.h>

#include "draw.h"

// As abas de baixo: três de teclas e a dos ajustes
enum Tab : uint8_t { TAB_CAR, TAB_PITS, TAB_SHORTCUTS, TAB_TUNES, TAB_COUNT };

// O que a aba dos ajustes mostra
enum Page : uint8_t { PAGE_TUNES, PAGE_TUNE, PAGE_LIST, PAGE_ASK, PAGE_COUNT };

// Onde vai cada texto que o app manda
enum Slot : uint8_t {
  TEXT_NAME = 0,    // nome dos 6 ajustes
  TEXT_VALUE = 6,   // valor deles
  TEXT_TITLE = 12,  // nome do ajuste aberto
  TEXT_BIG = 13,    // valor dele, grande
  TEXT_NOTE = 14,   // recado embaixo dele
  TEXT_ROW = 15,    // as 3 linhas da lista
  TEXT_ASK = 18,    // o nome na pergunta
  TEXT_FOOT = 19,   // recado no alto da lista
  TEXT_COUNT = 20
};

struct PageState {
  uint8_t page = PAGE_TUNES;
  int8_t selected = -1;   // o ajuste escolhido pelo encoder, ou a linha em uso
  bool allowed = false;   // o toque pode mudar os ajustes
  int16_t more = 0;       // na lista, se ela continua: 1 para cima, 2 para baixo. No ajuste, a barra: 0 a 1000, ou -1 sem ela.
};

void screenText(uint8_t slot, const char* text);
void screenPage(const PageState& page);
void screenKeyChanged(uint8_t index);

// A tela da transmissão que está no ar, de 0 a 4: a tecla dela fica acesa
constexpr int8_t SCENE_OTHER = -1, SCENE_UNKNOWN = -2;  // outra cena do OBS; sem o OBS: as teclas de tela ficam apagadas
void screenScene(int8_t scene);

// Chamar sempre. `pc`: ligada a um PC acordado; sem ele, só o logo. `mode`: no modo OnTrack, e `own`, os botões que são dele.
// `backMs`: sem mexer nos Ajustes por esse tempo, a tela volta para as teclas. 0 não volta.
void screenTick(uint32_t now, bool pc, bool app, bool mode, uint32_t own, uint32_t backMs);
void screenUsed(uint32_t now);  // alguém mexeu nela: a luz fica forte

// O dedo na tela. Chamar sempre, com down falso quando não há toque.
void screenTouch(bool down, int x, int y, uint32_t now);
// O nome do próximo toque que o app ainda não recebeu, ou nullptr
const char* screenTap();
void screenTapSent();

// Desenha em `canvas` o próximo pedaço que mudou, com até `size` pontos. Falso: a tela está em dia.
bool screenPaint(Canvas& canvas, int size);
void screenRepaint();
bool screenDim();  // ninguém usa há um tempo, ou o PC dorme: a luz pode ficar fraca
