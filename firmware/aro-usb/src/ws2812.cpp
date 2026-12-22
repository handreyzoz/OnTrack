#include "ws2812.h"

// SPI2 a 36 MHz / 16 = 2,25 MHz: cada bit do SPI dura 0,44 us. Cada bit do LED usa 3 bits do SPI:
// 100 é zero (0,44 us em alto) e 110 é um (0,89 us em alto).
static constexpr size_t DATA_BYTES = LED_COUNT * 3 * 3;
static constexpr size_t RESET_BYTES = 90;  // 320 us em baixo: os LEDs mostram as cores que chegaram
// Um zero antes dos dados, para a linha começar em baixo
static uint8_t buffer[1 + DATA_BYTES + RESET_BYTES];

void ws2812Begin() {
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_SPI2_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();

  // Dreno aberto: o resistor de 1 k para o 5V dá o nível alto que o LED pede
  GPIO_InitTypeDef pin = {};
  pin.Pin = GPIO_PIN_15;
  pin.Mode = GPIO_MODE_AF_OD;
  pin.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(GPIOB, &pin);

  // Mestre, só transmissão, /16. SCK e MISO ficam sem uso: o PB13 e o PB14 são do encoder 2.
  SPI2->CR2 = SPI_CR2_TXDMAEN;
  SPI2->CR1 = SPI_CR1_MSTR | SPI_CR1_SSM | SPI_CR1_SSI | SPI_CR1_BIDIMODE | SPI_CR1_BIDIOE |
              SPI_CR1_BR_1 | SPI_CR1_BR_0;
  SPI2->CR1 |= SPI_CR1_SPE;

  // O canal 5 do DMA1 é o do SPI2_TX
  DMA1_Channel5->CPAR = (uint32_t)&SPI2->DR;
  DMA1_Channel5->CMAR = (uint32_t)buffer;
  DMA1_Channel5->CCR = DMA_CCR_DIR | DMA_CCR_MINC | DMA_CCR_PL_1;
}

bool ws2812Busy() { return (DMA1_Channel5->CCR & DMA_CCR_EN) && DMA1_Channel5->CNDTR != 0; }

static void encode(uint8_t value, uint8_t* out) {
  uint32_t bits = 0;
  for (int8_t i = 7; i >= 0; i--) bits = (bits << 3) | ((value >> i) & 1 ? 0b110 : 0b100);
  out[0] = bits >> 16;
  out[1] = bits >> 8;
  out[2] = bits;
}

void ws2812Send(const uint8_t rgb[LED_COUNT][3]) {
  uint8_t* out = buffer + 1;
  for (uint8_t i = 0; i < LED_COUNT; i++) {
    encode(rgb[i][1], out);  // o WS2812B recebe verde, vermelho, azul
    encode(rgb[i][0], out + 3);
    encode(rgb[i][2], out + 6);
    out += 9;
  }
  DMA1_Channel5->CCR &= ~DMA_CCR_EN;
  DMA1_Channel5->CNDTR = sizeof(buffer);
  DMA1_Channel5->CCR |= DMA_CCR_EN;
}
