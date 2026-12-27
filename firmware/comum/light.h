// Contas de luz das animações, iguais no aro e no iFlag. Tudo em inteiros, porque o chip não tem conta com vírgula:
// 65536 vale 1. O que é fase conta em voltas, e só a parte depois da vírgula importa.
#pragma once

#include <stdint.h>

constexpr int32_t ONE = 65536;
constexpr int32_t q(double v) { return (int32_t)(v * 65536 + (v < 0 ? -0.5 : 0.5)); }

static inline int32_t mul(int32_t a, int32_t b) { return (int32_t)((int64_t)a * b >> 16); }
static inline int32_t clamp01(int32_t v) { return v < 0 ? 0 : v > ONE ? ONE : v; }
static inline int32_t frac(int32_t v) { return v & 0xFFFF; }
static inline int32_t distance(int32_t a, int32_t b) { return a > b ? a - b : b - a; }

// Tempo em segundos. Volta a zero depois de 18 horas: a animação dá um pulo e segue.
static inline uint32_t seconds(uint32_t ms) { return (uint32_t)(((uint64_t)ms << 16) / 1000); }
// Quanto já andou a esta velocidade por segundo
static inline int32_t moved(uint32_t secs, int32_t speed) { return (int32_t)(uint32_t)((uint64_t)secs * (uint32_t)speed >> 16); }

// O olho enxerga a luz mais ou menos pela raiz: ao quadrado, uma subida parece constante
static inline int32_t square(int32_t v) { return mul(v, v); }
// Curva suave de 0 a 1: começa e termina devagar
static inline int32_t soft(int32_t v) {
  v = clamp01(v);
  return mul(square(v), 3 * ONE - 2 * v);
}

static inline uint32_t root(uint32_t v) {
  uint32_t r = 0;
  for (uint32_t bit = 1u << 30; bit; bit >>= 2) {
    if (v >= r + bit) {
      v -= r + bit;
      r = (r >> 1) + bit;
    } else {
      r >>= 1;
    }
  }
  return r;
}

// Seno de uma fase em voltas, de -1 a 1
static inline int32_t sine(int32_t phase) {
  static constexpr uint16_t QUARTER[33] = {
      0,     3216,  6424,  9616,  12785, 15924, 19024, 22078, 25080, 28020, 30893, 33692, 36410, 39040, 41576, 44011, 46341,
      48559, 50660, 52639, 54491, 56212, 57798, 59244, 60547, 61705, 62714, 63572, 64277, 64827, 65220, 65457, 65535};
  const uint32_t half = phase & 0x7FFF, at = half > 0x4000 ? 0x8000 - half : half, i = at >> 9;
  const int32_t from = QUARTER[i], v = i == 32 ? from : from + ((QUARTER[i + 1] - from) * (int32_t)(at & 511) >> 9);
  return phase & 0x8000 ? -v : v;
}
// O mesmo, de 0 a 1
static inline int32_t wave(int32_t phase) { return (ONE + sine(phase)) >> 1; }

// Um acaso de 0 a 1 que é sempre o mesmo para o mesmo número
static inline int32_t chance(int32_t n) {
  uint32_t v = ((uint32_t)n ^ 0x5BD1E995u) * 0x27D4EB2Du;
  v = (v ^ (v >> 15)) * 0x85EBCA6Bu;
  return (v ^ (v >> 13)) >> 16;
}
// Acaso que muda aos poucos no espaço, de 0 a 1
static inline int32_t noise(int32_t x, int32_t y) {
  const int32_t at = (int32_t)((uint32_t)(x >> 16) * 374761u + (uint32_t)(y >> 16) * 668265u), u = soft(frac(x)), v = soft(frac(y));
  const int32_t a = chance(at), b = chance(at + 374761), c = chance(at + 668265), d = chance(at + 374761 + 668265);
  const int32_t top = a + mul(b - a, u), bottom = c + mul(d - c, u);
  return top + mul(bottom - top, v);
}

struct Rgb {
  int32_t r, g, b;
};
constexpr Rgb BLACK = {0, 0, 0}, WHITE = {ONE, ONE, ONE}, RED = {ONE, 0, 0}, GREEN = {0, ONE, 0}, BLUE = {0, 0, ONE};

static inline Rgb dim(Rgb c, int32_t k) { return {mul(c.r, k), mul(c.g, k), mul(c.b, k)}; }
static inline Rgb mix(Rgb a, Rgb b, int32_t k) { return {a.r + mul(b.r - a.r, k), a.g + mul(b.g - a.g, k), a.b + mul(b.b - a.b, k)}; }

// Do preto ao amarelo claro, passando pelo vermelho
static inline Rgb fire(int32_t heat) {
  return {clamp01(mul(heat, q(1.6))), mul(square(clamp01(mul(heat, q(1.25)) - q(.15))), q(.55)), square(clamp01(heat - q(.75))) >> 1};
}

// Nível de um canal na placa: até 255 * 256
static inline void put(uint16_t led[3], Rgb c) {
  led[0] = clamp01(c.r) * 255 >> 8;
  led[1] = clamp01(c.g) * 255 >> 8;
  led[2] = clamp01(c.b) * 255 >> 8;
}
// A volta completa do arco-íris, do vermelho para o verde, o azul e de volta
static inline void rainbow(uint16_t led[3], uint16_t hue) {
  const uint8_t from = hue / 21846;
  const uint32_t part = hue % 21846 * 3 * 255 >> 8;
  led[0] = led[1] = led[2] = 0;
  led[from] = 255 * 256 - part;
  led[(from + 1) % 3] = part;
}
