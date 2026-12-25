#include "leds.h"

#include "settings.h"
#include "ws2812.h"

// O SimHub repete o quadro a cada 5 s mesmo sem mudança. Passou disso, ele fechou.
static constexpr uint32_t SIMHUB_TIMEOUT_MS = 6000;
static constexpr uint32_t GAME_TIMEOUT_MS = 12000;  // o aviso de jogo vem a cada 5 s
// Repete o quadro mesmo sem mudança: um LED que pegou ruído do motor se corrige sozinho
static constexpr uint32_t REFRESH_MS = 50;
// Animação: um quadro a cada 2 ms. Os quadros se alternam entre dois níveis vizinhos do LED, e o olho vê o meio deles.
// Sem isso, uma espera com brilho baixo teria só uns 6 degraus entre apagado e aceso.
static constexpr uint32_t FRAME_MS = 2;
static constexpr uint32_t FULL = 255 * 256;  // um canal no máximo: nível do LED em 1/256
static constexpr uint32_t FILL_EDGE = 640;   // a frente da barra enchendo pega 2,5 LEDs, em 1/256 de LED
static constexpr uint32_t FILL_PATH = (LED_COUNT - 1) * 256 + FILL_EDGE;
static constexpr uint32_t FILL_RUN_MS = 1900, FILL_MS = FILL_RUN_MS + 600;  // enche e fica um pouco cheia
static constexpr uint32_t BLINK_MS = 700, BLINK_ON_MS = 400;    // cada piscada do teste
static constexpr uint32_t GAP_MS = 500;       // apagado entre uma cor e outra
static constexpr uint32_t TEST_MS = FILL_MS + GAP_MS + 6 * BLINK_MS + 3 * GAP_MS;
static constexpr uint32_t RAINBOW_MS = 6000;  // uma volta do arco-íris
// Cometa: o caminho é a barra indo e voltando, em 1/256 de LED. Anda uns 8 LEDs por segundo, com 4 LEDs de rastro e
// 1,5 LED acendendo na frente.
static constexpr uint32_t COMET_PATH = 2 * (LED_COUNT - 1) * 256, COMET_SPEED = 2;
static constexpr uint32_t COMET_TAIL = 4 * 256, COMET_FRONT = 384;
static constexpr uint32_t LED_CHANNEL_MA = 20;  // uma cor de um LED no máximo
static constexpr uint32_t LED_IDLE_MA = 1;      // cada LED apagado

static uint8_t incoming[LED_COUNT][3];  // quadro chegando do SimHub, em partes
static uint8_t simhub[LED_COUNT][3];    // último quadro completo dele
static bool active = false;
static uint32_t lastReport = 0;
static bool newFrame = false;
static bool noGame = false;  // avisaram que não há jogo rodando
static uint32_t gameAt = 0;

// Teste: enche de branco e pisca as 3 cores. Ao ligar, só enche de branco.
static bool testing = false;
static uint32_t testStart = 0, testLength = 0, testPercent = 100;

// O que a barra está mostrando. De um para outro, as luzes passam aos poucos.
static constexpr uint8_t OFF = 0, TEST = 1, SIMHUB = 2, IDLE = 3;  // IDLE + sIdle: cada espera é uma fonte
static uint8_t source = OFF;
static uint16_t light[LED_COUNT][3];   // a luz de cada LED agora, já com o brilho, até FULL
static uint16_t before[LED_COUNT][3];  // a de quando a fonte mudou
static uint32_t fadeAt = 0, fadeMs = 0;
static uint32_t drawnAt = 0;

void ledsBegin() {
  ws2812Begin();
  testing = true;
  testStart = millis();
  testLength = FILL_MS;
  testPercent = LED_START_PERCENT;
}

void ledsTest(uint32_t now) {
  testing = true;
  testStart = now;
  testLength = TEST_MS;
  testPercent = 100;
}

bool simHubActive() { return active; }

void ledsGame(bool running, uint32_t now) {
  noGame = !running;
  gameAt = now;
}

static void clearSimHub() {
  memset(incoming, 0, sizeof(incoming));
  memset(simhub, 0, sizeof(simhub));
  newFrame = true;
}

void ledsSimHubReport(const uint8_t* data, uint16_t len, uint32_t now) {
  if (len < 3) return;
  const uint8_t start = data[0], count = data[1], draw = data[2];
  if (draw > 3) return;
  lastReport = now;
  active = draw != 3;  // 3: o SimHub avisa que vai desconectar
  if (draw >= 2) {     // 2: acabou de conectar
    clearSimHub();
    return;
  }
  const uint8_t* rgb = data + 3;
  for (uint16_t i = 0; i < count && 3 + 3 * (i + 1) <= len; i++, rgb += 3)
    if (start + i < LED_COUNT) memcpy(incoming[start + i], rgb, 3);
  if (draw == 0) return;  // ainda faltam partes deste quadro
  memcpy(simhub, incoming, sizeof(simhub));
  newFrame = true;
}

// Curva suave de 0 a 65536, para x de 0 a 1024: começa e termina devagar
static uint32_t ease(uint32_t x) { return x * x * (3072 - 2 * x) >> 14; }

// O olho enxerga a luz mais ou menos pela raiz: ao quadrado, uma subida parece constante. De 0 a 65536.
static uint32_t square(uint32_t x) { return (x >> 1) * (x >> 1) >> 14; }

static void drawTest(uint32_t elapsed, uint16_t frame[LED_COUNT][3]) {
  if (elapsed < FILL_MS) {
    const uint32_t front = min(elapsed, FILL_RUN_MS) * FILL_PATH / FILL_RUN_MS;
    for (uint32_t i = 0; i < LED_COUNT; i++) {
      const uint32_t in = front > i * 256 ? min(front - i * 256, FILL_EDGE) : 0;
      const uint32_t white = square(ease(in * 1024 / FILL_EDGE)) * 255 >> 8;
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = white;
    }
  } else if (elapsed >= FILL_MS + GAP_MS) {
    uint32_t t = elapsed - FILL_MS - GAP_MS;
    for (uint8_t color = 0; color < 3; color++) {
      const uint32_t blinks = (color + 1) * BLINK_MS;
      if (t < blinks + GAP_MS) {
        if (t < blinks && t % BLINK_MS < BLINK_ON_MS)
          for (uint32_t i = 0; i < LED_COUNT; i++) frame[i][color] = FULL;
        break;
      }
      t -= blinks + GAP_MS;
    }
  }
}

static bool idleWanted(uint32_t now) {
  if (!sIdle) return false;
  if (!active) return true;
  if (!noGame || now - gameAt > GAME_TIMEOUT_MS) return false;
  for (auto& led : simhub)
    if (led[0] | led[1] | led[2]) return false;  // o SimHub tem efeito próprio sem jogo
  return true;
}

// hue: de 0 a 65535, a volta completa
static void rainbow(uint16_t led[3], uint16_t hue) {
  const uint8_t from = hue / 21846;  // passa do vermelho para o verde, o azul e de volta
  const uint32_t mix = hue % 21846 * 3 * 255 >> 8;
  led[from] = FULL - mix;
  led[(from + 1) % 3] = mix;
}

// Luz do LED, de 0 a 65536, com a cabeça do cometa em head. Cada LED fica em dois pontos do caminho: ida e volta.
static uint32_t cometGlow(uint32_t i, uint32_t head) {
  uint32_t glow = 0;
  for (const uint32_t at : {i * 256, COMET_PATH - i * 256}) {
    const uint32_t behind = (head + COMET_PATH - at) % COMET_PATH;
    const uint32_t ahead = COMET_PATH - behind;
    uint32_t g = 0;
    if (behind < COMET_TAIL) g = (COMET_TAIL - behind) * 65536 / COMET_TAIL;
    else if (ahead < COMET_FRONT) g = (COMET_FRONT - ahead) * 65536 / COMET_FRONT;  // vai acendendo quando a cabeça chega perto
    glow = max(glow, square(g));
  }
  return glow;
}

static void drawIdle(uint32_t now, uint16_t frame[LED_COUNT][3]) {
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    if (source == IDLE + 1) {
      rainbow(frame[i], now % RAINBOW_MS * 65536 / RAINBOW_MS + i * 65536 / LED_COUNT);
    } else {
      const uint32_t glow = source == IDLE + 2 ? cometGlow(i, now * COMET_SPEED % COMET_PATH) : 65536;
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = sIdleRgb[c] * glow >> 8;
    }
  }
}

// Quanto tempo leva para a barra passar para outra fonte
static uint32_t fadeTime(uint8_t to) {
  if (to == OFF) return 0;
  if (to == TEST) return 200;
  if (to == SIMHUB && active) return 250;
  return source == TEST ? 900 : 600;
}

// Calcula a luz de cada LED neste instante
static void compose(uint32_t now) {
  uint16_t frame[LED_COUNT][3] = {};
  if (source == TEST) drawTest(now - testStart, frame);
  else if (source > IDLE) drawIdle(now, frame);
  else if (source == SIMHUB)
    for (uint32_t i = 0; i < LED_COUNT; i++)
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = simhub[i][c] * 256;

  const uint32_t percent = source > IDLE ? sIdleBright : source == TEST ? testPercent : 100;
  const uint32_t bright = sBright * percent;  // até 10000
  const uint32_t elapsed = now - fadeAt;
  uint32_t in = 65536, out = 0;  // quanto entra da fonte nova e quanto sobra da antiga
  if (elapsed < fadeMs) {
    const uint32_t x = ease(elapsed * 1024 / fadeMs);
    in = square(x);
    out = square(65536 - x);
  }
  uint32_t sum = 0;
  for (uint32_t i = 0; i < LED_COUNT; i++)
    for (uint8_t c = 0; c < 3; c++) {
      light[i][c] = ((frame[i][c] * bright / 10000) * (in >> 1) + before[i][c] * (out >> 1)) >> 15;
      sum += light[i][c];
    }

  const uint32_t ma = sum / 256 * LED_CHANNEL_MA / 255;
  const uint32_t budget = LED_MAX_MA - LED_COUNT * LED_IDLE_MA;
  if (ma > budget)
    for (auto& led : light)
      for (auto& channel : led) channel = channel * budget / ma;
}

void ledsLoop(uint32_t now, bool suspended) {
  if (testing && now - testStart >= testLength) testing = false;
  if (active && now - lastReport > SIMHUB_TIMEOUT_MS) {
    active = false;
    clearSimHub();
  }
  const uint8_t wanted = suspended ? OFF : testing ? TEST : idleWanted(now) ? IDLE + sIdle : SIMHUB;
  if (wanted != source) {
    fadeMs = fadeTime(wanted);
    fadeAt = now;
    memcpy(before, light, sizeof(before));
    source = wanted;
    newFrame = true;
  }

  // Parado, a cor vai arredondada e o quadro só se repete. A barra de RPM do SimHub cai aqui: aparece na hora.
  const bool moving = now - fadeAt < fadeMs || source == TEST || source == IDLE + 1 || source == IDLE + 2;
  const uint32_t wait = moving ? FRAME_MS : newFrame ? 0 : REFRESH_MS;
  if (now - drawnAt < wait || ws2812Busy()) return;
  newFrame = false;
  drawnAt = now;
  compose(now);

  // Em 8 quadros (16 ms), o nível de cima aparece tantas vezes quanto pede a fração. A ordem espalha essas vezes, e cada
  // canal começa em um ponto diferente, para a barra não piscar toda junta.
  static const uint8_t ORDER[8] = {0, 4, 2, 6, 1, 5, 3, 7};
  static uint8_t turn = 0;
  turn++;
  uint8_t out[LED_COUNT][3];
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    uint8_t* led = out[sLedRev ? LED_COUNT - 1 - i : i];
    for (uint8_t c = 0; c < 3; c++) {
      const uint32_t threshold = moving ? ORDER[(turn + i * 3 + c * 5) % 8] * 32 + 16 : 127;
      led[c] = (light[i][c] >> 8) + ((light[i][c] & 255) > threshold);
    }
  }
  ws2812Send(out);
}
