#include "inputs.h"

#include <HardwareTimer.h>

#include "config.h"
#include "settings.h"

struct Key {
  uint32_t changedAt;
  bool down;
};
static Key keys[BUTTON_COUNT], modeKey;

struct Encoder {
  uint8_t state;
  int8_t steps;
};
static Encoder encoders[ENCODER_COUNT];

// Cada clique de encoder vira um toque de sEncMs num botão, com o mesmo tempo solto entre toques
struct Pulse {
  volatile uint8_t queued;
  bool on;
  uint32_t until;
};
static Pulse pulses[2 * ENCODER_COUNT];

static void readEncoders();

void inputsBegin() {
  for (uint32_t pin : BUTTON_PINS) pinMode(pin, INPUT_PULLUP);
  pinMode(MODE_PIN, INPUT_PULLUP);
  for (auto& e : ENCODER_PINS) {
    pinMode(e[0], INPUT_PULLUP);
    pinMode(e[1], INPUT_PULLUP);
  }
  // Fora do loop, porque desenhar a tela ocupa o processador por até 1 ms de cada vez, e um giro rápido se perderia
  static HardwareTimer timer(TIM7);
  timer.setOverflow(4000, HERTZ_FORMAT);
  timer.attachInterrupt(readEncoders);
  timer.resume();
}

// Aceita a mudança na hora e ignora a trepidação depois dela
static bool readKey(Key& key, uint32_t pin, uint32_t now) {
  const bool down = digitalRead(pin) == LOW;
  if (down != key.down && now - key.changedAt >= (uint32_t)sDebounceMs) {
    key.down = down;
    key.changedAt = now;
  }
  return key.down;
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
        noInterrupts();
        p.queued--;
        interrupts();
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

uint32_t inputsRead(uint32_t now) {
  uint32_t bits = 0;
  for (uint8_t i = 0; i < BUTTON_COUNT; i++)
    if (readKey(keys[i], BUTTON_PINS[i], now)) bits |= 1UL << i;
  readKey(modeKey, MODE_PIN, now);
  return bits | pulseBits(now);
}

bool inputsModeKey() { return modeKey.down; }

void inputsDropTurns() {
  for (Pulse& p : pulses) p.queued = 0;
}
