// As letras, os ícones e o logo da tela, que o tools/gerar_artes.py desenha.
#pragma once

#include <stdint.h>

struct Glyph {
  uint16_t code;     // Unicode
  uint8_t w, h;
  int8_t x;
  int16_t y;         // a partir do alto dos números
  uint8_t advance;
  uint32_t at;       // onde começa no ART
};
struct Font {
  const Glyph* glyphs;  // em ordem de code
  uint16_t count;
  uint8_t height;       // dos números e das maiúsculas
};
struct Picture {
  uint16_t w, h;
  uint32_t at;
  uint16_t colors[16];
};

struct Icon {
  const char* name;  // como o app chama
  uint32_t at;
};

constexpr int KEY_ICON = 38, TAB_ICON = 24;   // o lado, em pontos

extern const Font SMALL, MEDIUM, ITALIC;      // com acentos
extern const Font VALUE, BIG;                 // só números, %, ° e -
extern const Icon ICONS[];                    // na ordem do ontrack/ui/box_icons.py
extern const uint8_t ICON_COUNT;
extern const uint32_t TAB_ICONS[], BACK_ICON;
extern const Picture LOGO;
extern const uint8_t ART[];
