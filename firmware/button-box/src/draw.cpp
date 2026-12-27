#include "draw.h"

#include <math.h>
#include <string.h>

#include <initializer_list>

static Canvas on;

void drawOn(const Canvas& canvas) { on = canvas; }

static bool outside(int x, int y, int w, int h) {
  const Rect& a = on.area;
  return x >= a.x + a.w || y >= a.y + a.h || x + w <= a.x || y + h <= a.y;
}

void fill(Rect r, uint16_t color) {
  if (outside(r.x, r.y, r.w, r.h)) return;
  const Rect& a = on.area;
  const int x0 = r.x > a.x ? r.x : a.x, y0 = r.y > a.y ? r.y : a.y;
  const int x1 = r.x + r.w < a.x + a.w ? r.x + r.w : a.x + a.w, y1 = r.y + r.h < a.y + a.h ? r.y + r.h : a.y + a.h;
  for (int y = y0; y < y1; y++) {
    uint16_t* p = on.pixels + (y - a.y) * a.w + x0 - a.x;
    for (int n = x1 - x0; n > 0; n--) *p++ = color;
  }
}

uint16_t mix(uint16_t back, uint16_t front, unsigned k) {  // k de 0 a 15
  k += k >> 3;                                                      // 0 a 16
  const uint32_t b = (back | (uint32_t)back << 16) & 0x07E0F81F, f = (front | (uint32_t)front << 16) & 0x07E0F81F;
  const uint32_t m = (b * (16 - k) + f * k) >> 4 & 0x07E0F81F;
  return m | m >> 16;
}

static void dot(int x, int y, uint16_t color, unsigned k) {
  const Rect& a = on.area;
  if (!k || !a.has(x, y)) return;
  uint16_t& p = on.pixels[(y - a.y) * a.w + x - a.x];
  p = mix(p, color, k);
}

void card(Rect r, uint16_t color) {
  if (outside(r.x, r.y, r.w, r.h)) return;
  constexpr int16_t R = 11;
  static uint8_t corner[R][R];  // quanto de cada ponto do canto é pintado: a borda fica lisa
  if (!corner[R - 1][R - 1])
    for (int i = 0; i < R; i++)
      for (int j = 0; j < R; j++) {
        const float dx = R - 0.5f - j, dy = R - 0.5f - i, in = R + 0.5f - sqrtf(dx * dx + dy * dy);
        corner[i][j] = in <= 0 ? 0 : in >= 1 ? 15 : (uint8_t)(in * 15 + 0.5f);
      }
  fill({(int16_t)(r.x + R), r.y, (int16_t)(r.w - 2 * R), r.h}, color);
  fill({r.x, (int16_t)(r.y + R), R, (int16_t)(r.h - 2 * R)}, color);
  fill({(int16_t)(r.x + r.w - R), (int16_t)(r.y + R), R, (int16_t)(r.h - 2 * R)}, color);
  for (int i = 0; i < R; i++)
    for (int j = 0; j < R; j++)
      for (int y : {r.y + i, r.y + r.h - 1 - i})
        for (int x : {r.x + j, r.x + r.w - 1 - j}) dot(x, y, color, corner[i][j]);
}

void slant(Rect r, uint16_t color) {
  for (int row = 0; row < r.h; row++) {
    const int y = r.y + row;
    if (y < on.area.y || y >= on.area.y + on.area.h) continue;
    // Em 1/256 de ponto. A inclinação é de 12 graus: 54/256 por linha.
    const int left = r.x * 256 + (2 * (r.h - row) - 1) * 27, right = left + r.w * 256;
    const int first = left >> 8, last = right >> 8;
    dot(first, y, color, (256 - (left & 255)) * 15 >> 8);
    fill({(int16_t)(first + 1), (int16_t)y, (int16_t)(last - first - 1), 1}, color);
    dot(last, y, color, (right & 255) * 15 >> 8);
  }
}

// ---------------------------------------------------------------- letras

static uint16_t nextCode(const char*& s, const char* end) {
  const uint8_t c = *s++;
  if (c < 0x80) return c;
  int more = c >= 0xE0 ? 2 : 1;
  if (c >= 0xF0) more = 3;
  uint32_t code = c & (0x3F >> more);
  while (more-- && s < end && (*s & 0xC0) == 0x80) code = code << 6 | (*s++ & 0x3F);
  return code > 0xFFFF ? 0 : code;
}

static const Glyph* find(const Font& font, uint16_t code) {
  int low = 0, high = font.count - 1;
  while (low <= high) {
    const int mid = (low + high) / 2;
    if (font.glyphs[mid].code == code) return &font.glyphs[mid];
    if (font.glyphs[mid].code < code) low = mid + 1;
    else high = mid - 1;
  }
  return code == '?' ? nullptr : find(font, '?');
}

// Percorre a imagem e chama put(ponto na linha do pedaço, valor) para o que cai nele
template <class Put>
static void unpack(uint32_t at, int x, int y, int w, int h, Put put) {
  if (outside(x, y, w, h)) return;
  const Rect& a = on.area;
  const uint8_t* data = ART + at;
  int col = 0, row = 0, value = 0, left = 0;
  const int last = a.y + a.h - y < h ? a.y + a.h - y : h;
  while (row < last) {
    if (!left) {
      value = *data >> 4;
      left = (*data++ & 15) + 1;
    }
    const int n = left < w - col ? left : w - col;
    const int py = y + row - a.y;
    if (value && py >= 0) {
      int from = x + col - a.x, to = from + n;
      if (from < 0) from = 0;
      if (to > a.w) to = a.w;
      uint16_t* p = on.pixels + py * a.w + from;
      for (; from < to; from++, p++) put(*p, value);
    }
    left -= n;
    col += n;
    if (col == w) {
      col = 0;
      row++;
    }
  }
}

int textWidth(const Font& font, const char* s, int len) {
  const char* end = s + (len < 0 ? strlen(s) : len);
  int w = 0;
  while (s < end)
    if (const Glyph* g = find(font, nextCode(s, end))) w += g->advance;
  return w;
}

void text(const Font& font, int x, int y, const char* s, uint16_t color, int len) {
  const char* end = s + (len < 0 ? strlen(s) : len);
  while (s < end) {
    const Glyph* g = find(font, nextCode(s, end));
    if (!g) continue;
    unpack(g->at, x + g->x, y + g->y, g->w, g->h, [color](uint16_t& p, int k) { p = mix(p, color, k); });
    x += g->advance;
  }
}

// Quantos bytes de `s` cabem em `width`. Prefere parar num espaço.
static int fit(const Font& font, const char* s, int width, bool words) {
  const char *p = s, *end = s + strlen(s), *space = nullptr, *last = s;
  int w = 0;
  while (p < end) {
    if (*p == ' ') space = p;
    const Glyph* g = find(font, nextCode(p, end));
    w += g ? g->advance : 0;
    if (w > width) return (words && space && space > s ? space : last) - s;
    last = p;
  }
  return end - s;
}

void textIn(const Font& font, Rect r, const char* s, uint16_t color, int lines, bool left) {
  if (outside(r.x, r.y, r.w, r.h)) return;
  const int step = font.height + font.height / 2 + 2;
  int count = 0;
  struct { const char* s; int len; bool cut; } row[3];
  while (*s && count < lines && count < 3) {
    int n = fit(font, s, r.w, count < lines - 1);
    const bool cut = count == lines - 1 && s[n];
    if (cut) n = fit(font, s, r.w - textWidth(font, "…"), false);
    if (!n) break;
    row[count++] = {s, n, cut};
    s += n;
    while (*s == ' ') s++;
  }
  int y = r.y + (r.h - (step * (count - 1) + font.height)) / 2;
  for (int i = 0; i < count; i++, y += step) {
    const int w = textWidth(font, row[i].s, row[i].len), dots = row[i].cut ? textWidth(font, "…") : 0;
    const int x = left ? r.x : r.x + (r.w - w - dots) / 2;
    text(font, x, y, row[i].s, color, row[i].len);
    if (row[i].cut) text(font, x + w, y, "…", color);
  }
}

void icon(uint32_t at, int size, int x, int y, uint16_t color) {
  unpack(at, x, y, size, size, [color](uint16_t& p, int k) { p = mix(p, color, k); });
}

void picture(const Picture& pic, int x, int y) {
  unpack(pic.at, x, y, pic.w, pic.h, [&pic](uint16_t& p, int k) { p = pic.colors[k]; });
}
