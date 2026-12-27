#include "idle.h"

#include "light.h"

using Frame = uint16_t[LED_COUNT][3];

static constexpr Rgb AMBER = {ONE, q(.32), 0}, YELLOW = {ONE, q(.55), 0};

static constexpr uint32_t RAINBOW_MS = 6000;  // uma volta do arco-íris
// Cometa: o caminho é a barra indo e voltando, em 1/256 de LED. Anda uns 8 LEDs por segundo, com 4 LEDs de rastro e
// 1,5 LED acendendo na frente.
static constexpr uint32_t COMET_PATH = 2 * (LED_COUNT - 1) * 256, COMET_SPEED = 2;
static constexpr uint32_t COMET_TAIL = 4 * 256, COMET_FRONT = 384;

// Luz do LED com a cabeça do cometa em head. Cada LED fica em dois pontos do caminho: ida e volta.
static int32_t cometGlow(uint32_t i, uint32_t head) {
  int32_t glow = 0;
  for (const uint32_t at : {i * 256, COMET_PATH - i * 256}) {
    const uint32_t behind = (head + COMET_PATH - at) % COMET_PATH;
    const uint32_t ahead = COMET_PATH - behind;
    int32_t g = 0;
    if (behind < COMET_TAIL) g = (COMET_TAIL - behind) * 65536 / COMET_TAIL;
    else if (ahead < COMET_FRONT) g = (COMET_FRONT - ahead) * 65536 / COMET_FRONT;  // vai acendendo quando a cabeça chega perto
    glow = max(glow, square(g));
  }
  return glow;
}

// Em que ponto de um ciclo de ms estamos, de 0 a 1. Vale para ciclos de até 65 s.
static int32_t cycle(uint32_t now, uint32_t ms) { return now % ms * 65536 / ms; }

static int32_t breatheGlow(uint32_t now) {
  const int32_t p = cycle(now, 4000);
  return q(.02) + mul(q(.98), square(soft(ONE - distance(2 * p, ONE))));
}

// A luz abre do meio para as pontas, fica um pouco e fecha
static void drawCenter(uint32_t now, Rgb color, Frame frame) {
  const int32_t p = cycle(now, 3200);
  const int32_t open = p < q(.4) ? soft(p * 5 / 2) : p < q(.55) ? ONE : ONE - soft((p - q(.55)) * 5 / 2);
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t away = distance(2 * i, LED_COUNT - 1) * (ONE / 2);
    put(frame[i], dim(color, square(clamp01(open * (LED_COUNT / 2 + 1) - away))));
  }
}

static void drawWave(uint32_t secs, Rgb color, Frame frame) {
  const int32_t at = moved(secs, q(.55));
  for (int32_t i = 0; i < LED_COUNT; i++) put(frame[i], dim(color, square(square(wave(i * q(1 / 6.5) - at)))));
}

static void drawStars(uint32_t secs, Rgb color, Frame frame) {
  const int32_t base = moved(secs, q(1 / 1.3));
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t at = base + chance(i + 9), turn = at >> 16, p = frac(at);
    const int32_t power = chance(i * 57 + turn * 131);  // de cada vez, uns 4 em 10 ficam apagados
    int32_t g = 0;
    if (power > q(.45)) g = mul(square(p < q(.2) ? 5 * p : mul(ONE - p, q(1.25))), q(.35) + mul(power, q(.65)));
    put(frame[i], dim(mix(color, WHITE, mul(g, q(.6))), g + q(.012)));
  }
}

static void drawFire(uint32_t secs, Frame frame) {
  const int32_t fast = moved(secs, q(3.2)), slow = moved(secs, q(1.1)) + 20 * ONE;
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t flame = mul(noise(i * q(.75) + 40 * ONE, fast), q(.55) + mul(q(.6), noise(i * q(.3), slow)));
    put(frame[i], fire(q(.22) + mul(q(.85), flame)));
  }
}

static void drawAurora(uint32_t secs, Frame frame) {
  static constexpr Rgb LEAF = {0, q(.9), q(.22)}, VIOLET = {q(.42), 0, q(.9)};
  const int32_t hue = moved(secs, q(.22)), light = moved(secs, q(.35));
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t k = soft(mul(noise(i * q(.28) + hue, 5 * ONE), q(1.8)) - q(.4));
    put(frame[i], dim(mix(LEAF, VIOLET, k), q(.12) + mul(q(.88), square(noise(i * q(.4) - light, 70 * ONE)))));
  }
}

// As cinco luzes da largada, cada uma em dois LEDs: acendem uma por segundo, apagam juntas e vem o verde
static void drawStart(uint32_t now, Frame frame) {
  static constexpr int32_t CYCLE = 9000, OUT = 6400, GO = 6900, END = 8600;
  const int32_t t = now % CYCLE;
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t in = t - i * 5 / LED_COUNT * 1000 - 300;
    if (t < OUT) put(frame[i], dim(RED, in > 0 ? clamp01(in * q(.009)) : 0));
    else if (t >= GO && t < END) put(frame[i], dim(GREEN, square(mul(clamp01((t - GO) * q(.009)), clamp01((END - t) * q(1 / 1100.))))));
  }
}

// O motor sobe em cinco marchas, cada uma mais longa, e depois cai devagar
static void drawRevs(uint32_t now, Frame frame) {
  static constexpr int32_t GEARS = 5, FIRST_MS = 1200, LONGER_MS = 220, FALL_MS = 3200, SHIFT_MS = 160;
  static constexpr int32_t CLIMB_MS = GEARS * FIRST_MS + GEARS * (GEARS - 1) / 2 * LONGER_MS;
  int32_t t = now % (CLIMB_MS + FALL_MS), gear = 0, length = FIRST_MS;
  while (gear < GEARS && t >= length) {
    t -= length;
    length += LONGER_MS;
    gear++;
  }
  int32_t revs;
  if (gear < GEARS) {
    const int32_t p = t * ONE / length, from = gear ? q(.42) : q(.08);
    const uint32_t half = root((uint32_t)p << 16);  // p elevado a 0,75: sobe rápido e vai perdendo força
    revs = from + mul(q(1.06) - from, root((uint32_t)mul(p, half) << 16));
  } else {
    revs = ONE - soft(t * q(1 / 2600.));
  }
  const bool shift = gear < GEARS && t > length - SHIFT_MS;
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const Rgb zone = i * 10 < 4 * LED_COUNT ? GREEN : i * 10 < 7 * LED_COUNT ? YELLOW : RED;
    put(frame[i], shift ? BLUE : dim(zone, clamp01(revs * LED_COUNT - i * ONE)));
  }
}

static void drawSafetyCar(uint32_t now, Frame frame) {
  const int32_t p = 2 * cycle(now, 1300);
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t t = i >= LED_COUNT / 2 ? p - ONE : p;
    if (t > 0 && t < ONE) put(frame[i], dim(AMBER, mul(clamp01(8 * t), clamp01(5 * (q(.85) - t)))));
  }
}

static void drawBrazil(uint32_t secs, Frame frame) {
  static constexpr Rgb LEAF = {0, q(.75), q(.06)}, BANDS[4] = {LEAF, LEAF, {ONE, q(.5), 0}, {0, q(.06), ONE}};
  const int32_t at = moved(secs, q(.13));
  for (int32_t i = 0; i < LED_COUNT; i++) {
    const int32_t u = 4 * frac(i * q(1 / 14.) - at), band = u >> 16;
    put(frame[i], mix(BANDS[band], BANDS[(band + 1) % 4], soft(mul(frac(u) - q(.7), q(1 / .3)))));
  }
}

void idleDraw(uint8_t kind, uint32_t now, const int32_t rgb[3], Frame frame) {
  const Rgb color = {rgb[0] * 257, rgb[1] * 257, rgb[2] * 257};
  const uint32_t secs = seconds(now);
  memset(frame, 0, sizeof(Frame));
  switch (kind) {
    case IDLE_CENTER: return drawCenter(now, color, frame);
    case IDLE_WAVE: return drawWave(secs, color, frame);
    case IDLE_STARS: return drawStars(secs, color, frame);
    case IDLE_FIRE: return drawFire(secs, frame);
    case IDLE_AURORA: return drawAurora(secs, frame);
    case IDLE_START: return drawStart(now, frame);
    case IDLE_REVS: return drawRevs(now, frame);
    case IDLE_SAFETY_CAR: return drawSafetyCar(now, frame);
    case IDLE_BRAZIL: return drawBrazil(secs, frame);
  }
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    if (kind == IDLE_RAINBOW) {
      rainbow(frame[i], now % RAINBOW_MS * 65536 / RAINBOW_MS + i * 65536 / LED_COUNT);
    } else if (kind != IDLE_OFF) {
      const int32_t glow = kind == IDLE_COMET ? cometGlow(i, now * COMET_SPEED % COMET_PATH) : kind == IDLE_BREATHE ? breatheGlow(now) : ONE;
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = (uint32_t)rgb[c] * glow >> 8;
    }
  }
}
