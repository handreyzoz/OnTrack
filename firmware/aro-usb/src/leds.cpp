#include "leds.h"

#include "settings.h"
#include "ws2812.h"

// O SimHub repete o quadro a cada 5 s mesmo sem mudança. Passou disso, ele fechou.
static constexpr uint32_t SIMHUB_TIMEOUT_MS = 6000;
static constexpr uint32_t GAME_TIMEOUT_MS = 12000;  // o aviso de jogo vem a cada 5 s
// Repete o quadro mesmo sem mudança: um LED que pegou ruído do motor se corrige sozinho
static constexpr uint32_t REFRESH_MS = 50;
static constexpr uint32_t STEP_MS = 180;      // cada LED enquanto a barra enche
static constexpr uint32_t FILL_MS = LED_COUNT * STEP_MS + 700;  // enche e fica um pouco cheia
static constexpr uint32_t BLINK_MS = 700, BLINK_ON_MS = 400;    // cada piscada do teste
static constexpr uint32_t GAP_MS = 500;       // apagado entre uma cor e outra
static constexpr uint32_t TEST_MS = FILL_MS + GAP_MS + 6 * BLINK_MS + 3 * GAP_MS;
static constexpr uint32_t IDLE_STEP_MS = 16;  // arco-íris: 256 passos, uma volta em 4 s
// Cometa: o caminho é a barra indo e voltando, em 1/256 de LED. Anda 12 LEDs por segundo, com 4 LEDs de rastro.
static constexpr uint32_t COMET_PATH = 2 * (LED_COUNT - 1) * 256, COMET_SPEED = 3, COMET_TAIL = 4 * 256;
static constexpr uint32_t LED_CHANNEL_MA = 20;  // uma cor de um LED no máximo
static constexpr uint32_t LED_IDLE_MA = 1;      // cada LED apagado

static uint8_t incoming[LED_COUNT][3];  // quadro chegando do SimHub, em partes
static uint8_t simhub[LED_COUNT][3];    // último quadro completo dele
static uint8_t shown[LED_COUNT][3];     // o que está nos LEDs, antes do brilho
static bool active = false;
static uint32_t lastReport = 0;
static bool newFrame = false;
static bool noGame = false;  // avisaram que não há jogo rodando
static uint32_t gameAt = 0;

// Teste: enche de branco e pisca as 3 cores. Ao ligar, só enche de branco.
static bool testing = false;
static uint32_t testStart = 0, testLength = 0;
static bool idling = false;  // mostrando a animação de espera

static bool redraw = true;
static uint32_t drawnAt = 0;

void ledsBegin() {
  ws2812Begin();
  testing = true;
  testStart = millis();
  testLength = FILL_MS;
}

void ledsTest(uint32_t now) {
  testing = true;
  testStart = now;
  testLength = TEST_MS;
}

bool simHubActive() { return active; }

void ledsGame(bool running, uint32_t now) {
  noGame = !running;
  gameAt = now;
}

static void show(const uint8_t frame[LED_COUNT][3]) {
  if (memcmp(frame, shown, sizeof(shown)) == 0) return;
  memcpy(shown, frame, sizeof(shown));
  redraw = true;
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

static void drawTest(uint32_t elapsed) {
  if (elapsed >= testLength) {
    testing = false;
    show(simhub);
    return;
  }
  uint8_t frame[LED_COUNT][3] = {};
  if (elapsed < FILL_MS) {
    for (uint32_t i = 0; i < LED_COUNT && i <= elapsed / STEP_MS; i++) memset(frame[i], 255, 3);
  } else if (elapsed >= FILL_MS + GAP_MS) {
    uint32_t t = elapsed - FILL_MS - GAP_MS;
    for (uint8_t color = 0; color < 3; color++) {
      const uint32_t blinks = (color + 1) * BLINK_MS;
      if (t < blinks + GAP_MS) {
        if (t < blinks && t % BLINK_MS < BLINK_ON_MS)
          for (auto& led : frame) led[color] = 255;
        break;
      }
      t -= blinks + GAP_MS;
    }
  }
  show(frame);
}

static bool idleWanted(uint32_t now) {
  if (!sIdle) return false;
  if (!active) return true;
  if (!noGame || now - gameAt > GAME_TIMEOUT_MS) return false;
  for (auto& led : simhub)
    if (led[0] | led[1] | led[2]) return false;  // o SimHub tem efeito próprio sem jogo
  return true;
}

static void rainbow(uint8_t led[3], uint8_t hue) {
  const uint8_t from = hue / 86;  // passa do vermelho para o verde, o azul e de volta
  const uint8_t mix = (hue % 86) * 3;
  led[from] = 255 - mix;
  led[(from + 1) % 3] = mix;
}

// Brilho do LED, de 0 a 256, com a cabeça do cometa em head. Cada LED fica em dois pontos do caminho: ida e volta.
static uint32_t cometGlow(uint32_t i, uint32_t head) {
  uint32_t glow = 0;
  for (const uint32_t at : {i * 256, COMET_PATH - i * 256}) {
    const uint32_t behind = (head + COMET_PATH - at) % COMET_PATH;
    const uint32_t ahead = COMET_PATH - behind;
    uint32_t g = 0;
    if (behind < COMET_TAIL) g = (COMET_TAIL - behind) * 256 / COMET_TAIL, g = g * g / 256;
    else if (ahead < 256) g = 256 - ahead;  // vai acendendo quando a cabeça chega perto
    glow = max(glow, g);
  }
  return glow;
}

static void drawIdle(uint32_t now) {
  static uint32_t drawn = 0;
  const uint32_t step = now / IDLE_STEP_MS;
  if (idling && step == drawn) return;
  idling = true;
  drawn = step;
  uint8_t frame[LED_COUNT][3] = {};
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    if (sIdle == 1) {
      rainbow(frame[i], step + i * 256 / LED_COUNT);
    } else {
      const uint32_t glow = sIdle == 2 ? cometGlow(i, now * COMET_SPEED % COMET_PATH) : 256;
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = sIdleRgb[c] * glow / 256;
    }
  }
  show(frame);
}

// Fator de brilho, de 0 a 256, já com o limite de corrente
static uint32_t brightness() {
  uint32_t sum = 0;
  for (auto& led : shown) sum += led[0] + led[1] + led[2];
  uint32_t scale = sBright * 256 / 100;
  if (idling && !testing) scale = sBright * sIdleBright * 256 / 10000;
  const uint32_t ma = sum * LED_CHANNEL_MA / 255 * scale / 256;
  const uint32_t budget = LED_MAX_MA - LED_COUNT * LED_IDLE_MA;
  if (ma > budget) scale = scale * budget / ma;
  return scale;
}

void ledsLoop(uint32_t now, bool suspended) {
  if (testing) drawTest(now - testStart);
  if (active && now - lastReport > SIMHUB_TIMEOUT_MS) {
    active = false;
    clearSimHub();
  }
  if (!testing) {
    if (idleWanted(now)) {
      drawIdle(now);
    } else if (idling || newFrame) {
      idling = false;
      show(simhub);
    }
    newFrame = false;
  }

  if ((!redraw && now - drawnAt < REFRESH_MS) || ws2812Busy()) return;
  redraw = false;
  drawnAt = now;
  uint8_t out[LED_COUNT][3] = {};
  if (!suspended) {
    const uint32_t scale = brightness();
    for (uint8_t i = 0; i < LED_COUNT; i++) {
      uint8_t* led = out[sLedRev ? LED_COUNT - 1 - i : i];
      for (uint8_t c = 0; c < 3; c++) led[c] = shown[i][c] * scale / 256;
    }
  }
  ws2812Send(out);
}
