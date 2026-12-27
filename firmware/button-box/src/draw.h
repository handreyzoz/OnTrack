// Desenho da tela, um pedaço por vez: a página inteira não cabe na memória, e desenhar tudo de uma vez atrasaria os botões.
// Quem chama desenha a página toda, e só o que cai no pedaço de agora é pintado.
#pragma once

#include <stdint.h>

#include "art.h"

constexpr uint16_t rgb(uint32_t hex) { return (hex >> 8 & 0xF800) | (hex >> 5 & 0x07E0) | (hex >> 3 & 0x001F); }

constexpr int SCREEN_W = 320, SCREEN_H = 240;
// As cores da marca (marca/README.md) e do app (ontrack/ui/theme.py)
constexpr uint16_t BACK = rgb(0x0D0F13), NAV = rgb(0x12151B), CARD = rgb(0x1C212A), OFF = rgb(0x262C37), TEXT = rgb(0xFFFFFF),
                   MUTED = rgb(0xB4BCCB), FAINT = rgb(0x667085), ACCENT = rgb(0xE10600);

struct Rect {
  int16_t x, y, w, h;
  bool has(int px, int py) const { return px >= x && px < x + w && py >= y && py < y + h; }
};

struct Canvas {
  Rect area;
  uint16_t* pixels;
};
void drawOn(const Canvas& canvas);

void fill(Rect r, uint16_t color);
void card(Rect r, uint16_t color);   // com os cantos redondos
void slant(Rect r, uint16_t color);  // inclinado para a direita, como o quadriculado do logo. `r` é a posição da base dele.
uint16_t mix(uint16_t back, uint16_t front, unsigned k);  // k: de 0, só o fundo, a 15
int textWidth(const Font& font, const char* text, int len = -1);
void text(const Font& font, int x, int y, const char* s, uint16_t color, int len = -1);
// No centro do retângulo. Se não couber, quebra em até `lines` linhas e termina em reticências.
void textIn(const Font& font, Rect r, const char* s, uint16_t color, int lines = 1, bool left = false);
void icon(uint32_t at, int size, int x, int y, uint16_t color);
void picture(const Picture& p, int x, int y);
