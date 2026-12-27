#include "lcd.h"

#include <Arduino.h>

#include "config.h"

// O fio A18 (PD13) escolhe entre comando e dado: por isso são dois endereços
static volatile uint16_t* const COMMAND = (volatile uint16_t*)0x60000000;
static volatile uint16_t* const DATA = (volatile uint16_t*)0x60080000;

static bool found = false;

static void command(uint16_t c) { *COMMAND = c; }
static void data(uint16_t d) { *DATA = d; }

static void busPins(GPIO_TypeDef* port, uint32_t pins) {
  GPIO_InitTypeDef init = {};
  init.Pin = pins;
  init.Mode = GPIO_MODE_AF_PP;
  init.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
  init.Alternate = GPIO_AF12_FSMC;
  HAL_GPIO_Init(port, &init);
}

static uint32_t readId(uint16_t c) {
  command(c);
  (void)*DATA;  // a primeira leitura não vale
  uint32_t id = 0;
  for (int i = 0; i < 3; i++) id = id << 8 | (*DATA & 0xFF);
  return id;
}

// Tempos do barramento, em ciclos de 6 ns. Ler é bem mais lento que escrever.
static void timing(uint32_t setup, uint32_t hold) { FSMC_Bank1->BTCR[1] = setup | hold << FSMC_BTR1_DATAST_Pos; }

void lcdBegin() {
  pinMode(SCREEN_LIGHT, OUTPUT);
  digitalWrite(SCREEN_LIGHT, LOW);  // acende só depois de ter o que mostrar
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOE_CLK_ENABLE();
  __HAL_RCC_FSMC_CLK_ENABLE();
  busPins(GPIOD, GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_4 | GPIO_PIN_5 | GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10 | GPIO_PIN_13 |
                     GPIO_PIN_14 | GPIO_PIN_15);
  busPins(GPIOE, GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10 | GPIO_PIN_11 | GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15);
  timing(15, 60);
  FSMC_Bank1->BTCR[0] = FSMC_BCR1_WREN | FSMC_BCR1_MWID_0 | FSMC_BCR1_MBKEN;
  delay(120);
  command(0x01);  // reinicia a tela
  delay(150);
  found = readId(0xD3) == 0x009341;
  if (!found) return;
  command(0x11);  // acorda
  delay(130);
  command(0x3A), data(0x55);  // 16 bits por ponto
  command(0x36), data(0x28);  // deitada
  command(0x29);              // liga a imagem
  timing(4, 8);
}

bool lcdFound() { return found; }

void lcdPush(const Canvas& canvas) {
  const Rect& r = canvas.area;
  const uint16_t x1 = r.x + r.w - 1, y1 = r.y + r.h - 1;
  command(0x2A), data(r.x >> 8), data(r.x & 255), data(x1 >> 8), data(x1 & 255);
  command(0x2B), data(r.y >> 8), data(r.y & 255), data(y1 >> 8), data(y1 & 255);
  command(0x2C);
  const uint16_t* p = canvas.pixels;
  for (int n = r.w * r.h; n > 0; n--) *DATA = *p++;
}

void lcdLight(int percent) {
  static int now = -1;
  if (percent == now) return;
  now = percent;
  analogWrite(SCREEN_LIGHT, percent * 255 / 100);
}
