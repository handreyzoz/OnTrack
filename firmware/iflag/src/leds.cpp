#include "leds.h"

#include "settings.h"
#include "ws2812.h"

// O SimHub repete o quadro a cada 5 s mesmo sem mudança. Passou disso, ele fechou.
static constexpr uint32_t SIMHUB_TIMEOUT_MS = 6000;
// Repete o quadro mesmo sem mudança: um LED que pegou ruído se corrige sozinho
static constexpr uint32_t REFRESH_MS = 50;
// Animação: um quadro a cada 3 ms, porque mandar os 64 LEDs leva 2,4. Os quadros se alternam entre dois níveis vizinhos
// do LED, e o olho vê o meio deles. Sem isso, uma espera com brilho baixo teria poucos degraus.
static constexpr uint32_t FRAME_MS = 3;
static constexpr uint32_t FULL = 255 * 256;  // um canal no máximo: nível do LED em 1/256

// Ao ligar: o painel enche de branco de baixo para cima
static constexpr uint32_t FILL_EDGE = 512;  // a frente pega 2 linhas, em 1/256 de linha
static constexpr uint32_t FILL_PATH = (PANEL_SIDE - 1) * 256 + FILL_EDGE;
static constexpr uint32_t FILL_RUN_MS = 1200, START_MS = FILL_RUN_MS + 500;  // enche e fica um pouco cheio

// Teste
static constexpr uint32_t SWEEP_LED_MS = 40;  // ponto por ponto
static constexpr uint32_t SWEEP_MS = LED_COUNT * SWEEP_LED_MS + 400;
static constexpr uint32_t LETTER_MS = 2500;
static constexpr uint32_t BLINK_MS = 700, BLINK_ON_MS = 400;
static constexpr uint32_t GAP_MS = 500;  // apagado entre uma parte e outra
static constexpr uint32_t TEST_MS = SWEEP_MS + GAP_MS + LETTER_MS + GAP_MS + 6 * BLINK_MS + 3 * GAP_MS;
// O F não se repete em nenhum giro nem no espelho: se ele aparece de pé, o painel está certo.
// Uma linha por byte, com o ponto da esquerda no bit mais alto.
static constexpr uint8_t LETTER[PANEL_SIDE] = {0x7E, 0x60, 0x60, 0x7C, 0x60, 0x60, 0x60, 0x00};

static constexpr uint32_t RAINBOW_MS = 6000;    // uma volta do arco-íris
static constexpr uint32_t LED_CHANNEL_MA = 20;  // uma cor de um LED no máximo
static constexpr uint32_t LED_IDLE_MA = 1;      // cada LED apagado

// Os quadros ficam na ordem da imagem, linha por linha. A posição de cada ponto no painel só entra na hora de mandar.
static uint8_t incoming[LED_COUNT][3];  // quadro chegando do SimHub, em partes
static uint8_t simhub[LED_COUNT][3];    // último quadro completo dele
static bool active = false;
static uint32_t lastReport = 0;
static bool newFrame = false;

// O que o painel está mostrando. De um para outro, as luzes passam aos poucos.
static constexpr uint8_t OFF = 0, START = 1, TEST = 2, SIMHUB = 3, IDLE = 4;  // IDLE + sIdle: cada espera é uma fonte
static constexpr uint8_t RAINBOW = IDLE + 1;  // a outra é a cor fixa
static uint8_t source = OFF;
static uint8_t show = OFF;  // START ou TEST enquanto um deles roda
static uint32_t showAt = 0;
static uint16_t light[LED_COUNT][3];   // a luz de cada ponto agora, já com o brilho, até FULL
static uint16_t before[LED_COUNT][3];  // a de quando a fonte mudou
static uint32_t fadeAt = 0, fadeMs = 0;
static uint32_t drawnAt = 0;

void ledsBegin() {
  ws2812Begin();
  show = START;
  showAt = millis();
}

void ledsTest(uint32_t now) {
  show = TEST;
  showAt = now;
}

bool simHubActive() { return active; }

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

static void drawStart(uint32_t elapsed, uint16_t frame[LED_COUNT][3]) {
  const uint32_t front = min(elapsed, FILL_RUN_MS) * FILL_PATH / FILL_RUN_MS;
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    const uint32_t row = PANEL_SIDE - 1 - i / PANEL_SIDE;  // a contar de baixo
    const uint32_t in = front > row * 256 ? min(front - row * 256, FILL_EDGE) : 0;
    const uint32_t white = square(ease(in * 1024 / FILL_EDGE)) * 255 >> 8;
    for (uint8_t c = 0; c < 3; c++) frame[i][c] = white;
  }
}

static void drawTest(uint32_t t, uint16_t frame[LED_COUNT][3]) {
  if (t < SWEEP_MS) {
    // Um quarto da luz: assim o limite de corrente não vai baixando o brilho enquanto enche
    for (uint32_t i = 0; i < LED_COUNT && i * SWEEP_LED_MS <= t; i++)
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = FULL / 4;
    return;
  }
  if (t < SWEEP_MS + GAP_MS) return;
  t -= SWEEP_MS + GAP_MS;
  if (t < LETTER_MS) {
    for (uint32_t i = 0; i < LED_COUNT; i++)
      if (LETTER[i / PANEL_SIDE] >> (PANEL_SIDE - 1 - i % PANEL_SIDE) & 1) frame[i][1] = FULL;
    return;
  }
  if (t < LETTER_MS + GAP_MS) return;
  t -= LETTER_MS + GAP_MS;
  for (uint8_t color = 0; color < 3; color++) {
    const uint32_t blinks = (color + 1) * BLINK_MS;
    if (t < blinks + GAP_MS) {
      if (t < blinks && t % BLINK_MS < BLINK_ON_MS)
        for (uint32_t i = 0; i < LED_COUNT; i++) frame[i][color] = FULL;
      return;
    }
    t -= blinks + GAP_MS;
  }
}

// hue: de 0 a 65535, a volta completa
static void rainbow(uint16_t led[3], uint16_t hue) {
  const uint8_t from = hue / 21846;  // passa do vermelho para o verde, o azul e de volta
  const uint32_t mix = hue % 21846 * 3 * 255 >> 8;
  led[from] = FULL - mix;
  led[(from + 1) % 3] = mix;
}

static void drawIdle(uint32_t now, uint16_t frame[LED_COUNT][3]) {
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    if (source == RAINBOW) {  // em diagonal; o painel mostra quase meia volta por vez
      const uint32_t place = (i % PANEL_SIDE + i / PANEL_SIDE) * 65536 / (4 * PANEL_SIDE);
      rainbow(frame[i], now % RAINBOW_MS * 65536 / RAINBOW_MS + place);
    } else {
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = sIdleRgb[c] * 256;
    }
  }
}

// Quanto tempo leva para o painel passar para outra fonte
static uint32_t fadeTime(uint8_t to) {
  if (to == OFF || to == START) return 0;
  if (to == TEST) return 200;
  if (to == SIMHUB && active) return 250;
  return source == START ? 900 : 600;
}

// Calcula a luz de cada ponto neste instante
static void compose(uint32_t now) {
  uint16_t frame[LED_COUNT][3] = {};
  if (source == START) drawStart(now - showAt, frame);
  else if (source == TEST) drawTest(now - showAt, frame);
  else if (source > IDLE) drawIdle(now, frame);
  else if (source == SIMHUB)
    for (uint32_t i = 0; i < LED_COUNT; i++)
      for (uint8_t c = 0; c < 3; c++) frame[i][c] = simhub[i][c] * 256;

  const uint32_t percent = source > IDLE ? sIdleBright : source == START ? LED_START_PERCENT : 100;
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
  constexpr uint32_t BUDGET = LED_MAX_MA - LED_COUNT * LED_IDLE_MA;
  if (ma > BUDGET)
    for (auto& led : light)
      for (auto& channel : led) channel = channel * BUDGET / ma;
}

void ledsLoop(uint32_t now, bool suspended) {
  if ((show == START && now - showAt >= START_MS) || (show == TEST && now - showAt >= TEST_MS)) show = OFF;
  if (active && now - lastReport > SIMHUB_TIMEOUT_MS) {
    active = false;
    clearSimHub();
  }
  const uint8_t idle = sIdle ? IDLE + sIdle : OFF;
  const uint8_t wanted = suspended ? OFF : show ? show : active ? SIMHUB : idle;
  if (wanted != source) {
    fadeMs = fadeTime(wanted);
    fadeAt = now;
    memcpy(before, light, sizeof(before));
    source = wanted;
    newFrame = true;
  }

  // Parado, a cor vai arredondada e o quadro só se repete. O SimHub cai aqui: a imagem dele aparece na hora.
  const bool moving = now - fadeAt < fadeMs || source == START || source == RAINBOW;
  const uint32_t wait = moving ? FRAME_MS : newFrame ? 0 : REFRESH_MS;
  if (now - drawnAt < wait || ws2812Busy()) return;
  newFrame = false;
  drawnAt = now;
  compose(now);

  // Em 4 quadros (12 ms), o nível de cima aparece tantas vezes quanto pede a fração. Cada canal começa em um ponto
  // diferente, para o painel não piscar todo junto.
  static const uint8_t ORDER[4] = {0, 2, 1, 3};
  static uint8_t turn = 0;
  turn++;
  uint8_t out[LED_COUNT][3];
  for (uint32_t y = 0; y < PANEL_SIDE; y++)
    for (uint32_t x = 0; x < PANEL_SIDE; x++) {
      const uint16_t* from = light[y * PANEL_SIDE + x];
      uint8_t* led = out[panelLed(x, y, sRot, sFlip, sZigzag)];
      for (uint8_t c = 0; c < 3; c++) {
        const uint32_t threshold = moving ? ORDER[(turn + x + 2 * y + c) % 4] * 64 + 32 : 127;
        led[c] = (from[c] >> 8) + ((from[c] & 255) > threshold);
      }
    }
  ws2812Send(out);
}
