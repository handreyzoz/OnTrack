#include "idle.h"

#include "light.h"

using Frame = uint16_t[LED_COUNT][3];

static constexpr int32_t SIDE = PANEL_SIDE;
static constexpr uint32_t RAINBOW_MS = 6000;  // uma volta do arco-íris

// Passa por todos os pontos, linha por linha, e põe em cada um a cor que at(x, y) disser
template <typename At>
static void paint(Frame frame, At at) {
  for (int32_t y = 0; y < SIDE; y++)
    for (int32_t x = 0; x < SIDE; x++) put(frame[y * SIDE + x], at(x, y));
}

// Desenhos: uma linha por byte, com o ponto da esquerda no bit mais alto
static bool dot(const uint8_t art[SIDE], int32_t x, int32_t y) { return art[y] >> (SIDE - 1 - x) & 1; }

// Distância até o meio do painel, em pontos
static int32_t fromCenter(int32_t x, int32_t y) {
  const int32_t a = 2 * x - (SIDE - 1), b = 2 * y - (SIDE - 1);
  return root((uint32_t)(a * a + b * b) << 24) << 3;
}

// Um carro visto de cima, na cor escolhida, vai de um lado para o outro entre as zebras
static void drawTrack(uint32_t secs, Rgb color, Frame frame) {
  static constexpr int32_t WIDTH = 4, LENGTH = 5, TOP = 2;
  static const char CAR[LENGTH][WIDTH + 1] = {" ## ", "o##o", " ## ", "o##o", "r##r"};
  static constexpr Rgb TIRE = {q(.16), q(.16), q(.2)}, LAMP = {q(.7), 0, 0}, CURB = {q(.55), q(.55), q(.55)};
  static constexpr Rgb ASPHALT = {q(.006), q(.006), q(.008)}, DASH = {q(.1), q(.1), q(.1)};
  const int32_t curb = moved(secs, q(9)), dash = moved(secs, q(1.5));
  const int32_t left = 2 * ONE + mul(q(1.05), mul(sine(moved(secs, q(.206901))), sine(moved(secs, q(.074803)) + ONE / 4)));
  paint(frame, [&](int32_t x, int32_t y) -> Rgb {
    if (x == 0 || x == SIDE - 1) return ((uint32_t)(y * ONE - curb) >> 17) & 1 ? CURB : RED;
    const Rgb road = (x == 3 || x == 4) && frac(y * q(1 / 6.) - dash) < q(.34) ? DASH : ASPHALT;
    const auto part = [&](int32_t column) -> Rgb {
      const int32_t row = y - TOP;
      const char c = row >= 0 && row < LENGTH && column >= 0 && column < WIDTH ? CAR[row][column] : ' ';
      return c == '#' ? color : c == 'o' ? TIRE : c == 'r' ? LAMP : road;
    };
    const int32_t u = x * ONE - left;  // entre duas colunas, cada ponto pega um pouco das duas
    return mix(part(u >> 16), part((u >> 16) + 1), frac(u));
  });
}

// Dois riscos por coluna, cada um na sua velocidade
static void drawRain(uint32_t secs, Rgb color, Frame frame) {
  static constexpr int32_t TAIL = 5, PATH = 22;
  int32_t head[SIDE][2];
  for (int32_t x = 0; x < SIDE; x++)
    for (int32_t n = 0; n < 2; n++)
      head[x][n] = frac(moved(secs, q(.3) + mul(q(.35), chance(x + n * 50))) + chance(x * 7 + n * 91)) * PATH;
  paint(frame, [&](int32_t x, int32_t y) {
    int32_t glow = 0;
    bool tip = false;
    for (const int32_t at : head[x]) {
      const int32_t behind = at - y * ONE;
      if (behind < 0 || behind >= TAIL * ONE) continue;
      const int32_t g = square(ONE - behind / TAIL);
      if (g > glow) glow = g;
      if (behind < ONE) tip = true;
    }
    return dim(tip ? mix(color, WHITE, q(.45)) : color, glow);
  });
}

static void drawRipples(uint32_t secs, Rgb color, Frame frame) {
  const int32_t at = moved(secs, q(.55));
  paint(frame, [&](int32_t x, int32_t y) {
    const int32_t away = fromCenter(x, y);
    return dim(color, mul(square(square(wave(mul(away, q(1 / 4.2)) - at))), q(1.05) - mul(away, q(.13))));
  });
}

// A cobrinha anda por um caminho que passa uma vez em cada ponto e volta ao começo: ela nunca bate em si mesma
static void drawSnake(uint32_t ms, uint32_t secs, Rgb color, Frame frame) {
  // Em que passo do caminho cada ponto fica
  static const uint8_t STEP[LED_COUNT] = {
      0,  1,  2,  3,  20, 21, 22, 23,  //
      63, 62, 61, 4,  19, 30, 29, 24,  //
      50, 51, 60, 5,  18, 31, 28, 25,  //
      49, 52, 59, 6,  17, 32, 27, 26,  //
      48, 53, 58, 7,  16, 33, 34, 35,  //
      47, 54, 57, 8,  15, 14, 13, 36,  //
      46, 55, 56, 9,  10, 11, 12, 37,  //
      45, 44, 43, 42, 41, 40, 39, 38,
  };
  static constexpr uint32_t STEP_MS = 130, MEAL = 17, START = 3, GROW = 14;  // come a cada 17 passos e, depois de 13 vezes, recomeça pequena
  const uint32_t head = ms / STEP_MS, meals = head / MEAL, length = START + meals % GROW;
  const Rgb food = dim(RED, q(.35) + mul(q(.65), wave(moved(secs, q(1.5)))));
  paint(frame, [&](int32_t x, int32_t y) {
    const uint32_t step = STEP[y * SIDE + x], back = (head - step) % LED_COUNT;
    if (back >= length) return step == (meals + 1) * MEAL % LED_COUNT ? food : BLACK;
    return back ? dim(color, q(.9) - (int32_t)(q(.7) * back / length)) : mix(color, WHITE, ONE / 2);
  });
}

static void drawCheckered(uint32_t secs, Frame frame) {
  const int32_t wind = moved(secs, q(.509296));
  paint(frame, [&](int32_t x, int32_t y) {
    const int32_t w = x * q(.095493) - wind;
    const int32_t v = y * ONE + q(.5) + mul(q(.55), sine(w)) + 8 * ONE;
    const int32_t edge = clamp01((ONE / 4 - distance(frac(v >> 2), ONE / 4)) * 8 + ONE / 2);
    return dim(WHITE, mul(x >> 1 & 1 ? edge : ONE - edge, q(.45) + mul(q(.55), square(wave(w + ONE / 4)))));
  });
}

static void drawBrazil(uint32_t secs, Frame frame) {
  static constexpr Rgb LEAF = {0, q(.6), q(.04)}, GOLD = {ONE, q(.5), 0}, SKY = {0, q(.05), ONE};
  const int32_t wind = moved(secs, q(.509296));
  paint(frame, [&](int32_t x, int32_t y) {
    const int32_t a = distance(2 * x, SIDE - 1), b = distance(2 * y, SIDE - 1);
    const Rgb color = a * a + b * b < 12 ? SKY : a + b <= 8 ? GOLD : LEAF;
    return dim(color, q(.3) + mul(q(.7), square(wave(x * q(.111408) - wind + ONE / 4))));
  });
}

// 3, 2, 1 em vermelho, e o verde abre do meio
static void drawCountdown(uint32_t ms, Frame frame) {
  static const uint8_t DIGITS[3][SIDE] = {
      {0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00},
      {0x3C, 0x66, 0x06, 0x0C, 0x18, 0x30, 0x7E, 0x00},
      {0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00},
  };
  static constexpr int32_t CYCLE = 5600, GO = 3000, END = 5200;
  const int32_t t = ms % CYCLE;
  if (t < GO) {
    const int32_t in = t % 1000, light = mul(clamp01(in * q(.01)), in < 950 ? clamp01((950 - in) * q(.005)) : 0);
    paint(frame, [&](int32_t x, int32_t y) { return dot(DIGITS[t / 1000], x, y) ? dim(RED, light) : BLACK; });
  } else if (t < END) {
    const int32_t open = (t - GO) * q(.014), light = square(clamp01((END - t) * q(1 / 900.)));
    paint(frame, [&](int32_t x, int32_t y) { return dim(GREEN, mul(clamp01(open - fromCenter(x, y)), light)); });
  }
}

static void drawFire(uint32_t secs, Frame frame) {
  const int32_t rise = moved(secs, 5 * ONE);
  paint(frame, [&](int32_t x, int32_t y) {
    const int32_t low = clamp01((y * ONE + q(1.6)) * 2 / 17);  // mais quente no pé do painel
    const int32_t flame = q(.25) + mul(q(1.25), noise(x * q(.62) + 3 * ONE, y * q(.55) + rise));
    const int32_t heat = mul(low, flame) - q(.1);
    return heat > 0 ? fire(heat) : BLACK;
  });
}

static void drawPlasma(uint32_t secs, Frame frame) {
  const int32_t a = moved(secs, q(.159155)), b = moved(secs, q(.127324)), c = moved(secs, q(.095493)), drift = moved(secs, q(.04));
  for (int32_t y = 0; y < SIDE; y++)
    for (int32_t x = 0; x < SIDE; x++) {
      const int32_t sum = sine(x * q(.087535) + a) + sine(y * q(.095493) - b) + sine((x + y) * q(.063662) + c);
      rainbow(frame[y * SIDE + x], sum / 6 + drift);
    }
}

// Uma batida que começou há ms: sobe na hora e some aos poucos
static int32_t beat(int32_t ms) {
  if (ms < 0) return 0;
  const int32_t halves = ms * q(.0100989), part = frac(halves);  // quantas vezes a luz já caiu pela metade
  return mul((ONE - mul(part, q(.67) - mul(part, q(.17)))) >> (halves >> 16), clamp01(ms * q(.025)));
}

static void drawHeart(uint32_t ms, Frame frame) {
  static const uint8_t WHOLE[SIDE] = {0x66, 0xFF, 0xFF, 0xFF, 0x7E, 0x3C, 0x18, 0x00};
  static const uint8_t INNER[SIDE] = {0x00, 0x24, 0x7E, 0x7E, 0x3C, 0x18, 0x00, 0x00};
  static constexpr Rgb BLOOD = {ONE, 0, q(.03)};
  const int32_t t = ms % 1150, first = beat(t), second = mul(beat(t - 240), q(.75)), power = first > second ? first : second;
  const int32_t in = q(.25) + mul(q(.75), power), out = q(.03) + mul(q(.97), square(power));
  paint(frame, [&](int32_t x, int32_t y) { return dot(INNER, x, y) ? dim(BLOOD, in) : dot(WHOLE, x, y) ? dim(BLOOD, out) : BLACK; });
}

// Uma coluna da faixa que passa pelo painel: as letras de ONTRACK e, atrás delas, o quadriculado que se desfaz
static constexpr int32_t FLAG_AT = 58;

static Rgb logoAt(int32_t column, int32_t y) {
  static const char WORD[SIDE][FLAG_AT - 2] = {
      ".####.  ##...##  ######  #####.  ..##..  .####.  ##..##",
      "##..##  ##...##  ######  ##..##  .####.  ##..##  ##.##.",
      "##..##  ###..##  ..##..  ##..##  ##..##  ##....  ####..",
      "##..##  ####.##  ..##..  ##..##  ##..##  ##....  ###...",
      "##..##  ##.####  ..##..  #####.  ######  ##....  ###...",
      "##..##  ##..###  ..##..  ##.##.  ##..##  ##....  ####..",
      "##..##  ##...##  ..##..  ##..##  ##..##  ##..##  ##.##.",
      ".####.  ##...##  ..##..  ##..##  ##..##  .####.  ##..##",
  };
  static constexpr Rgb INK = {ONE / 2, ONE / 2, ONE / 2};  // branco cheio passaria do limite de corrente, e as letras pulsariam
  static constexpr int32_t FADING[] = {ONE, q(.46), q(.18), q(.07)};  // cada coluna de quadrados mais apagada
  if (column < 0 || column >= FLAG_AT + SIDE) return BLACK;
  if (column < FLAG_AT) return column < FLAG_AT - 3 && WORD[y][column] == '#' ? INK : BLACK;
  const int32_t block = (column - FLAG_AT) / 2;
  return (block + y / 2) % 2 ? BLACK : dim(block ? WHITE : RED, FADING[block]);
}

// A logo da OnTrack: a palavra passa correndo, o quadriculado freia no painel, brilha e arranca
static void drawLogo(uint32_t ms, Frame frame) {
  static constexpr int32_t LEAD = 300, RUN = 4214, BRAKE = 1000, STAY = 3400, GO = 850, END = 400;
  static constexpr int32_t SPEED = 14, SLIDE = SPEED / 2;  // pontos por segundo; quanto ainda anda freando
  static constexpr int32_t SHINE = 1700;                   // de quanto em quanto tempo um reflexo cruza o quadriculado
  int32_t t = (int32_t)(ms % (LEAD + RUN + BRAKE + STAY + GO + END)) - LEAD;
  if (t < 0) return;
  int32_t at, lean = ONE, shine = -1;  // onde a faixa está, a inclinação das letras e o instante do reflexo
  if (t < RUN) {
    at = (FLAG_AT - SLIDE) * ONE - (RUN - t) * q(SPEED / 1000.);
  } else if ((t -= RUN) < BRAKE) {
    lean = ONE - t * ONE / BRAKE;
    at = FLAG_AT * ONE - SLIDE * square(lean);
  } else if ((t -= BRAKE) < STAY) {
    lean = 0;
    at = FLAG_AT * ONE;
    shine = t % SHINE;
  } else {
    t -= STAY;
    lean = clamp01(t * q(.0025));
    at = FLAG_AT * ONE + 13 * square(t * ONE / 1000);
  }
  paint(frame, [&](int32_t x, int32_t y) {
    const int32_t u = x * ONE + at - (y < SIDE / 2 ? lean : 0);  // no itálico, a metade de cima vai um ponto à frente
    // Troca de ponto rápido, mas não de uma vez: as letras ficam nítidas e o movimento não treme
    const Rgb color = mix(logoAt(u >> 16, y), logoAt((u >> 16) + 1, y), clamp01(2 * frac(u) - ONE / 2));
    if (shine < 0 || color.r == 0) return color;
    const int32_t away = distance(x * ONE - (2 * y - (SIDE - 1)) * q(.175), shine * q(.011) - 3 * ONE);
    return mix(color, x < 2 ? Rgb{ONE, q(.35), q(.3)} : WHITE, mul(clamp01(ONE - mul(away, q(1 / 1.6))), q(.75)));
  });
}

void idleDraw(uint8_t kind, uint32_t ms, const int32_t rgb[3], Frame frame) {
  const Rgb color = {rgb[0] * 257, rgb[1] * 257, rgb[2] * 257};
  const uint32_t secs = seconds(ms);
  memset(frame, 0, sizeof(Frame));
  switch (kind) {
    case IDLE_RAINBOW:  // em diagonal; o painel mostra quase meia volta por vez
      for (uint32_t i = 0; i < LED_COUNT; i++)
        rainbow(frame[i], ms % RAINBOW_MS * 65536 / RAINBOW_MS + (i % PANEL_SIDE + i / PANEL_SIDE) * 65536 / (4 * PANEL_SIDE));
      return;
    case IDLE_SOLID:
      for (uint32_t i = 0; i < LED_COUNT; i++)
        for (uint8_t c = 0; c < 3; c++) frame[i][c] = rgb[c] * 256;
      return;
    case IDLE_TRACK: return drawTrack(secs, color, frame);
    case IDLE_RAIN: return drawRain(secs, color, frame);
    case IDLE_RIPPLES: return drawRipples(secs, color, frame);
    case IDLE_SNAKE: return drawSnake(ms, secs, color, frame);
    case IDLE_CHECKERED: return drawCheckered(secs, frame);
    case IDLE_BRAZIL: return drawBrazil(secs, frame);
    case IDLE_COUNTDOWN: return drawCountdown(ms, frame);
    case IDLE_FIRE: return drawFire(secs, frame);
    case IDLE_PLASMA: return drawPlasma(secs, frame);
    case IDLE_HEART: return drawHeart(ms, frame);
    case IDLE_LOGO: return drawLogo(ms, frame);
  }
}
