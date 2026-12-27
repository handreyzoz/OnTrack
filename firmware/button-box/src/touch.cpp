#include "touch.h"

#include <Arduino.h>

#include "config.h"
#include "draw.h"

// Os pinos do toque no conector de tela da placa
static constexpr uint32_t CS = PB12, CLOCK = PB13, OUT = PB14, IN = PB15, PEN = PC5;
static constexpr uint8_t ASK_ACROSS = 0x90, ASK_DOWN = 0xD0;  // qual eixo medir
static constexpr int NEAR = 60;                               // quanto duas medidas podem diferir

static void half() {  // meio ciclo do relógio: 0,3 us
  for (volatile int i = 0; i < 8; i++) {}
}

static int measure(uint8_t ask) {
  uint32_t in = 0;
  for (int i = 0; i < 24; i++) {
    digitalWrite(IN, i < 8 && (ask >> (7 - i) & 1) ? HIGH : LOW);
    half();
    digitalWrite(CLOCK, HIGH);
    half();
    in = in << 1 | (digitalRead(OUT) ? 1 : 0);
    digitalWrite(CLOCK, LOW);
  }
  return in >> 3 & 0xFFF;
}

// A do meio entre cinco: uma medida ruim não conta
static int steady(uint8_t ask) {
  int v[5];
  for (int& x : v) x = measure(ask);
  for (int i = 1; i < 5; i++)
    for (int j = i; j && v[j] < v[j - 1]; j--) {
      const int t = v[j];
      v[j] = v[j - 1];
      v[j - 1] = t;
    }
  return v[2];
}

void touchBegin() {
  pinMode(CS, OUTPUT);
  digitalWrite(CS, HIGH);
  pinMode(CLOCK, OUTPUT);
  digitalWrite(CLOCK, LOW);
  pinMode(IN, OUTPUT);
  pinMode(OUT, INPUT_PULLUP);
  pinMode(PEN, INPUT_PULLUP);
}

bool touchRead(int& x, int& y) {
  static constexpr int MISSES = 4;  // leituras sem contato até valer que o dedo saiu: apertando de leve, ele falha
  static int lastAcross = -1, lastDown = -1, lastX = 0, lastY = 0, missed = 0;
  static bool held = false;
  if (digitalRead(PEN) == HIGH) {
    if (held && ++missed < MISSES) {
      x = lastX;
      y = lastY;
      return true;
    }
    held = false;
    lastAcross = -1;
    return false;
  }
  missed = 0;
  digitalWrite(CS, LOW);
  const int across = steady(ASK_ACROSS), down = steady(ASK_DOWN);
  digitalWrite(CS, HIGH);
  // O dedo ainda está chegando ou já saiu: a medida não presta
  if (digitalRead(PEN) == LOW && lastAcross >= 0 && abs(across - lastAcross) < NEAR && abs(down - lastDown) < NEAR) held = true;
  lastAcross = across;
  lastDown = down;
  x = lastX = constrain((across - TOUCH_LEFT) * SCREEN_W / (TOUCH_RIGHT - TOUCH_LEFT), 0, SCREEN_W - 1);
  y = lastY = constrain((down - TOUCH_TOP) * SCREEN_H / (TOUCH_BOTTOM - TOUCH_TOP), 0, SCREEN_H - 1);
  return held;
}
