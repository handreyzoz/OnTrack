// Programa de atualização do iFlag: fica nos primeiros 10 KB da flash e roda antes do firmware.
// Quase sempre ele só confere o firmware e abre. Fica esperando um firmware novo pelo USB quando:
//   - o PC pediu (o iFlag reinicia com um recado);
//   - o firmware gravado não está inteiro, por exemplo porque o cabo soltou no meio de uma atualização;
//   - o B0 está ligado ao GND na hora em que a placa liga;
//   - o firmware travou várias vezes seguidas.
// Se ninguém falar com ele por um minuto e o firmware estiver inteiro, ele abre o firmware.
// Receber e gravar é com o receiver.cpp e o flash.cpp, os mesmos do aro (firmware/aro-usb/boot).

#include <stm32f1xx.h>
#include <string.h>
#include <tusb.h>

#include "image.h"
#include "panel.h"
#include "receiver.h"

static constexpr uint32_t IDLE_MS = 60000;
static constexpr uint32_t HOLD_MS = 1000;  // tempo com o B0 no GND

static volatile uint32_t ticks = 0;
extern "C" void SysTick_Handler(void) { ticks = ticks + 1; }
extern "C" uint32_t tusb_time_millis_api(void) { return ticks; }

// ---------------------------------------------------------------- abrir o firmware

static uint16_t ask, crashes;

static void readNotes() {
  RCC->APB1ENR |= RCC_APB1ENR_PWREN | RCC_APB1ENR_BKPEN;
  (void)RCC->APB1ENR;
  PWR->CR |= PWR_CR_DBP;
  ask = BKP->DR1;
  BKP->DR1 = 0;
  // O cão de guarda reinicia a placa quando o firmware trava
  crashes = RCC->CSR & RCC_CSR_IWDGRSTF ? BKP->DR2 + 1 : 0;
  RCC->CSR |= RCC_CSR_RMVF;
  if (crashes >= MAX_CRASHES) BKP->DR2 = 0;
  else BKP->DR2 = crashes;
}

static bool rescueAsked() {
  RCC->APB2ENR |= RCC_APB2ENR_IOPBEN;
  (void)RCC->APB2ENR;
  GPIOB->ODR |= 1;
  GPIOB->CRL = (GPIOB->CRL & ~0xFUL) | 0x8;  // entrada com resistor para cima
  for (volatile uint32_t i = 0; i < 2000; i = i + 1) {}
  while (!(GPIOB->IDR & 1))
    if (ticks >= HOLD_MS) return true;
  return false;
}

static void restart(uint16_t note) {
  BKP->DR1 = note;
  NVIC_SystemReset();
}

// O firmware liga o cão de guarda dele, de 1 s. Este, de uns 5 s, vale para o firmware que trava antes disso.
static void watchdogBegin() {
  IWDG->KR = 0xCCCC;  // liga
  IWDG->KR = 0x5555;  // libera os ajustes
  IWDG->PR = 4;       // relógio de 40 kHz dividido por 64
  IWDG->RLR = 3125;
  for (uint32_t from = ticks; IWDG->SR && ticks - from < 10;) {}
  IWDG->KR = 0xAAAA;  // começa a contar do valor novo
}

// Devolve o chip como ele liga e pula para o firmware
[[noreturn]] static void runApp() {
  watchdogBegin();
  SysTick->CTRL = 0;
  SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk;
  RCC->APB2RSTR = RCC_APB2RSTR_IOPBRST;
  RCC->APB2RSTR = 0;
  RCC->APB2ENR = 0;
  RCC->APB1ENR = 0;
  RCC->AHBENR = RCC_AHBENR_SRAMEN | RCC_AHBENR_FLITFEN;
  SCB->VTOR = APP_START;
  const uint32_t* vectors = (const uint32_t*)APP_START;
  __asm volatile("msr msp, %0\n dsb\n isb\n bx %1" : : "r"(vectors[0]), "r"(vectors[1]));
  __builtin_unreachable();
}

// ---------------------------------------------------------------- LEDs

// Mesma ligação do ws2812.cpp: SPI2 com DMA, 3 bits do SPI para cada bit do LED
static uint8_t leds[1 + LED_COUNT * 9 + 90];

static void ledsBegin() {
  GPIOB->CRH = (GPIOB->CRH & ~(0xFUL << 28)) | (0xFUL << 28);  // PB15: função do SPI, dreno aberto
  SPI2->CR2 = SPI_CR2_TXDMAEN;
  SPI2->CR1 = SPI_CR1_MSTR | SPI_CR1_SSM | SPI_CR1_SSI | SPI_CR1_BIDIMODE | SPI_CR1_BIDIOE | SPI_CR1_BR_1 | SPI_CR1_BR_0;
  SPI2->CR1 |= SPI_CR1_SPE;
  DMA1_Channel5->CPAR = (uint32_t)&SPI2->DR;
  DMA1_Channel5->CMAR = (uint32_t)leds;
  DMA1_Channel5->CCR = DMA_CCR_DIR | DMA_CCR_MINC;
}

// Um ajuste salvo pelo firmware, ou 0 se não houver
static uint32_t saved(uint32_t at) {
  const uint16_t* words = (const uint16_t*)SETTINGS_START;
  return words[0] == SETTINGS_MAGIC && words[1] > at && words[1] <= 64 ? words[2 + at] : 0;
}

// Esperando: tudo azul fraco. Recebendo: enche de verde, de baixo para cima.
static void ledsShow(int progress) {
  const uint32_t rot = saved(SETTING_ROT);
  const bool flip = saved(SETTING_FLIP) == 1, zigzag = saved(SETTING_ZIGZAG) == 1;
  for (uint32_t i = 0; i < LED_COUNT; i++) {
    const uint32_t x = i % PANEL_SIDE, y = PANEL_SIDE - 1 - i / PANEL_SIDE;
    const bool done = progress >= 0 && i * 100 < (uint32_t)progress * LED_COUNT;
    const uint8_t color[3] = {(uint8_t)(done ? 12 : 0), 0, (uint8_t)(done ? 0 : 5)};  // verde, vermelho, azul
    uint8_t* out = leds + 1 + 9 * panelLed(x, y, rot, flip, zigzag);
    for (uint8_t value : color) {
      uint32_t bits = 0;
      for (int b = 7; b >= 0; b--) bits = (bits << 3) | ((value >> b) & 1 ? 6 : 4);
      *out++ = bits >> 16;
      *out++ = bits >> 8;
      *out++ = bits;
    }
  }
  DMA1_Channel5->CCR &= ~DMA_CCR_EN;
  DMA1_Channel5->CNDTR = sizeof(leds);
  DMA1_Channel5->CCR |= DMA_CCR_EN;
}

// ---------------------------------------------------------------- USB

static constexpr uint8_t REPORT_ID = 1, REPORT_SIZE = 63;

static const uint8_t REPORT_DESC[] = {
    0x06, 0x02, 0xFF,  // Usage Page (0xFF02)
    0x09, 0x01,        // Usage (0x01)
    0xA1, 0x01,        // Collection (Application)
    0x85, REPORT_ID,   //   Report ID
    0x15, 0x00,        //   Logical Minimum (0)
    0x26, 0xFF, 0x00,  //   Logical Maximum (255)
    0x75, 0x08,        //   Report Size (8)
    0x95, REPORT_SIZE, //   Report Count (63)
    0x09, 0x02,        //   Usage (0x02)
    0x81, 0x02,        //   Input (Data, Variable, Absolute)
    0x09, 0x03,        //   Usage (0x03)
    0x91, 0x02,        //   Output (Data, Variable, Absolute)
    0xC0,              // End Collection
};

static const tusb_desc_device_t DEVICE_DESC = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = 0,
    .bDeviceSubClass = 0,
    .bDeviceProtocol = 0,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = 0xF055,   // o par do iFlag é F055:A530 (src/config.h)
    .idProduct = 0xA531,
    .bcdDevice = BOOT_VERSION << 8,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

static const uint8_t CONFIG_DESC[] = {
    TUD_CONFIG_DESCRIPTOR(1, 1, 0, TUD_CONFIG_DESC_LEN + TUD_HID_INOUT_DESC_LEN, 0, 500),
    TUD_HID_INOUT_DESCRIPTOR(0, 0, HID_ITF_PROTOCOL_NONE, sizeof(REPORT_DESC), 0x01, 0x81, 64, 1),
};

static uint8_t answer[REPORT_SIZE];
static bool answering = false;
static uint32_t heardAt = 0, runAt = 0;

extern "C" {

const uint8_t* tud_descriptor_device_cb(void) { return (const uint8_t*)&DEVICE_DESC; }
const uint8_t* tud_descriptor_configuration_cb(uint8_t) { return CONFIG_DESC; }
const uint8_t* tud_hid_descriptor_report_cb(uint8_t) { return REPORT_DESC; }

const uint16_t* tud_descriptor_string_cb(uint8_t index, uint16_t) {
  static uint16_t desc[32];
  uint8_t n = 0;
  if (index == 0) {
    desc[++n] = 0x0409;
  } else if (index == 3) {  // o mesmo número de série do iFlag
    for (uint32_t i = 0; i < 24; i++) {
      const uint8_t digit = (((const uint32_t*)UID_BASE)[i / 8] >> (28 - 4 * (i % 8))) & 15;
      desc[++n] = digit < 10 ? '0' + digit : 'A' + digit - 10;
    }
  } else if (index < 3) {
    for (const char* text = index == 1 ? "OnTrack" : "OnTrack iFlag - atualizacao"; *text; text++) desc[++n] = *text;
  } else {
    return nullptr;
  }
  desc[0] = (TUSB_DESC_STRING << 8) | (2 + 2 * n);
  return desc;
}

uint16_t tud_hid_get_report_cb(uint8_t, uint8_t, hid_report_type_t, uint8_t*, uint16_t) { return 0; }

void tud_hid_set_report_cb(uint8_t, uint8_t id, hid_report_type_t, const uint8_t* data, uint16_t len) {
  if (id == 0 && len) {  // veio pelo endpoint de saída: o ID é o primeiro byte
    id = *data++;
    len--;
  }
  if (id != REPORT_ID || !len) return;
  Reply reply;
  receive(data, len, reply);
  memcpy(answer, &reply, sizeof(reply));
  answering = true;
  heardAt = ticks;
  if (reply.command == CMD_RUN && reply.status == ST_OK) runAt = ticks + 100;  // dá tempo de a resposta sair
}

void USB_HP_CAN1_TX_IRQHandler(void) { tud_int_handler(0); }
void USB_LP_CAN1_RX0_IRQHandler(void) { tud_int_handler(0); }
void USBWakeUp_IRQHandler(void) { tud_int_handler(0); }

}  // extern "C"

// 72 MHz a partir do cristal de 8 MHz; o USB fica com 48 MHz
static void clockBegin() {
  RCC->CR |= RCC_CR_HSEON;
  while (!(RCC->CR & RCC_CR_HSERDY)) {}
  FLASH->ACR = FLASH_ACR_PRFTBE | FLASH_ACR_LATENCY_2;
  RCC->CFGR = RCC_CFGR_PLLSRC | RCC_CFGR_PLLMULL9 | RCC_CFGR_PPRE1_DIV2;
  RCC->CR |= RCC_CR_PLLON;
  while (!(RCC->CR & RCC_CR_PLLRDY)) {}
  RCC->CFGR |= RCC_CFGR_SW_PLL;
  while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {}
}

static void usbBegin() {
  // Puxa o D+ para baixo por um instante, para o PC perceber que o dispositivo mudou
  GPIOA->BRR = 1 << 12;
  GPIOA->CRH = (GPIOA->CRH & ~(0xFUL << 16)) | (0x2UL << 16);
  const uint32_t from = ticks;
  while (ticks - from < 20) {}
  GPIOA->CRH = (GPIOA->CRH & ~(0xFUL << 16)) | (0x4UL << 16);
  RCC->APB1ENR |= RCC_APB1ENR_USBEN;
  const tusb_rhport_init_t init = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
  tusb_init(0, &init);
}

int main() {
  readNotes();
  SysTick_Config(8000);  // 1 ms com o relógio de 8 MHz com que o chip liga
  const bool wanted = ask == ASK_UPDATE || crashes >= MAX_CRASHES || (ask != ASK_RUN && rescueAsked());
  if (!wanted && appValid()) runApp();

  clockBegin();
  SysTick_Config(72000);
  RCC->APB2ENR |= RCC_APB2ENR_IOPAEN | RCC_APB2ENR_IOPBEN | RCC_APB2ENR_IOPCEN | RCC_APB2ENR_AFIOEN;
  RCC->APB1ENR |= RCC_APB1ENR_SPI2EN;
  RCC->AHBENR |= RCC_AHBENR_DMA1EN;
  (void)RCC->AHBENR;
  GPIOC->CRH = (GPIOC->CRH & ~(0xFUL << 20)) | (0x2UL << 20);  // LED da placa no PC13
  ledsBegin();
  usbBegin();
  heardAt = ticks;

  uint32_t drawnAt = 0;
  while (true) {
    tud_task();
    const uint32_t now = ticks;
    if (answering && tud_hid_report(REPORT_ID, answer, sizeof(answer))) answering = false;
    if (now - drawnAt >= 50) {
      drawnAt = now;
      ledsShow(receiveProgress());
      GPIOC->BSRR = now / 100 % 2 ? 1 << 13 : 1 << 29;  // pisca depressa: modo de atualização
    }
    if (runAt && now >= runAt) restart(ASK_RUN);
    if (now - heardAt > IDLE_MS) {
      heardAt = now;
      if (appValid()) restart(ASK_RUN);
    }
  }
}
