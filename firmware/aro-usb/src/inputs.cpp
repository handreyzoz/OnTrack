#include "inputs.h"

#include "combos.h"
#include "settings.h"

static uint32_t stableBits = 0;  // botões já sem trepidação
static uint32_t changedAt[BUTTON_COUNT];

struct Encoder {
  uint8_t state;
  int8_t steps;
};
static Encoder encoders[ENCODER_COUNT];

// Cada clique de encoder vira um toque de sEncMs num botão, com o mesmo tempo solto entre toques
struct Pulse {
  uint8_t queued;
  bool on;
  uint32_t until;
};
static Pulse pulses[2 * ENCODER_COUNT];

// Os toques saem em fila, mais devagar do que a mão gira. Um botão de combinação solto antes de ela acabar espera
// por ela, senão os últimos giros sairiam sem ele.
static uint32_t lateBits = 0;
static uint32_t lateUntil[BUTTON_COUNT];

void inputsBegin() {
  for (uint32_t pin : BUTTON_PINS) pinMode(pin, INPUT_PULLUP);
  for (auto& e : ENCODER_PINS) {
    pinMode(e[0], INPUT_PULLUP);
    pinMode(e[1], INPUT_PULLUP);
  }
}

// Aceita a mudança na hora (sem atraso nas trocas de marcha) e ignora a trepidação depois dela
static void readButtons(uint32_t now) {
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    const bool down = digitalRead(BUTTON_PINS[i]) == LOW;
    if (down == ((stableBits >> i) & 1) || now - changedAt[i] < (uint32_t)sDebounceMs) continue;
    stableBits ^= 1UL << i;
    changedAt[i] = now;
  }
}

static void readEncoders() {
  // Tabela de quadratura: estado anterior (2 bits) + atual (2 bits) -> -1, 0 ou +1
  static const int8_t QDEC[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  for (uint8_t i = 0; i < ENCODER_COUNT; i++) {
    Encoder& e = encoders[i];
    const uint8_t ab = (digitalRead(ENCODER_PINS[i][0]) << 1) | digitalRead(ENCODER_PINS[i][1]);
    e.state = ((e.state << 2) | ab) & 0x0F;
    e.steps += QDEC[e.state];
    // Conta o clique só quando o encoder assenta no ponto de repouso: trepidação no meio não vale
    const bool detent = ENCODER_STEPS_PER_DETENT >= 4 ? ab == 0b11 : (ab == 0b11 || ab == 0b00);
    if (!detent) continue;
    const int8_t half = ENCODER_STEPS_PER_DETENT / 2;
    if (e.steps >= half || e.steps <= -half) {
      Pulse& p = pulses[2 * i + (e.steps > 0 ? 1 : 0)];  // anti-horário, horário
      if (p.queued < 10) p.queued++;
    }
    e.steps = 0;
  }
}

static uint32_t pulseBits(uint32_t now) {
  uint32_t bits = 0;
  for (uint8_t k = 0; k < 2 * ENCODER_COUNT; k++) {
    Pulse& p = pulses[k];
    if ((int32_t)(now - p.until) >= 0) {
      if (p.on) {
        p.on = false;
        p.until = now + sEncMs;
      } else if (p.queued) {
        p.queued--;
        p.on = true;
        p.until = now + sEncMs;
      } else {
        p.until = now;  // parado: não deixa o prazo envelhecer até o millis() dar a volta
      }
    }
    if (p.on) bits |= 1UL << (BUTTON_COUNT + k);
  }
  return bits;
}

// Quanto falta para saírem os toques que já estão na fila destes giros
static uint32_t queueMs(uint32_t turns, uint32_t now) {
  uint32_t longest = 0;
  for (uint8_t k = 0; k < 2 * ENCODER_COUNT; k++) {
    const Pulse& p = pulses[k];
    if (!((turns >> (BUTTON_COUNT + k)) & 1) || (!p.on && !p.queued)) continue;
    const int32_t left = p.until - now;
    const uint32_t ms = (left > 0 ? left : 0) + 2 * sEncMs * p.queued - (p.on ? 0 : sEncMs);
    if (ms > longest) longest = ms;
  }
  return longest;
}

static void keepLate(uint32_t released, uint32_t now) {
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    const uint32_t bit = 1UL << i;
    if (released & WAITING_BUTTONS & bit) {
      if (const uint32_t ms = queueMs(combosWith(bit), now)) {
        lateBits |= bit;
        lateUntil[i] = now + ms;
      }
    } else if ((lateBits & bit) && (int32_t)(now - lateUntil[i]) >= 0) {
      lateBits &= ~bit;
    }
  }
}

uint32_t inputsRead(uint32_t now) {
  const uint32_t before = stableBits;
  readButtons(now);
  readEncoders();
  keepLate(before & ~stableBits, now);
  return stableBits | lateBits | pulseBits(now);
}
