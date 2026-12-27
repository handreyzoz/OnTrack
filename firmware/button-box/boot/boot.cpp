// Programa de atualização da button box: fica nos primeiros 16 KB da flash e roda antes do firmware.
// Quase sempre ele só confere o firmware e abre. Fica esperando um firmware novo pelo USB quando:
//   - o PC pediu (a button box reinicia com um recado);
//   - o firmware gravado não está inteiro, por exemplo porque o cabo soltou no meio de uma atualização;
//   - o botão MODO, ou o K0 da placa, está apertado ao ligar;
//   - o firmware travou várias vezes seguidas.
// Se ninguém falar com ela por um minuto e o firmware estiver inteiro, ele abre o firmware.

#include <stm32f4xx.h>
#include <string.h>
#include <tusb.h>

#include "image.h"
#include "receiver.h"

static constexpr uint32_t IDLE_MS = 60000;
static constexpr uint32_t HOLD_MS = 1000;  // tempo segurando o botão

static volatile uint32_t ticks = 0;
extern "C" void SysTick_Handler(void) { ticks = ticks + 1; }
extern "C" uint32_t tusb_time_millis_api(void) { return ticks; }

// ---------------------------------------------------------------- abrir o firmware

static uint32_t ask, crashes;

static void readNotes() {
  RCC->APB1ENR |= RCC_APB1ENR_PWREN;
  (void)RCC->APB1ENR;
  PWR->CR |= PWR_CR_DBP;
  while (!(PWR->CR & PWR_CR_DBP)) {}
  ask = RTC->BKP0R;
  RTC->BKP0R = 0;
  // O cão de guarda reinicia a button box quando o firmware trava
  crashes = RCC->CSR & RCC_CSR_IWDGRSTF ? RTC->BKP1R + 1 : 0;
  RCC->CSR |= RCC_CSR_RMVF;
  RTC->BKP1R = crashes >= MAX_CRASHES ? 0 : crashes;
}

// O MODO no PE2 e o K0 da placa no PE4, ligados ao GND
static bool keyHeld() {
  static constexpr uint32_t KEYS = 1 << 2 | 1 << 4;
  RCC->AHB1ENR |= RCC_AHB1ENR_GPIOEEN;
  (void)RCC->AHB1ENR;
  GPIOE->PUPDR = 1 << 4 | 1 << 8;  // resistor para cima
  for (volatile uint32_t i = 0; i < 2000; i = i + 1) {}
  while ((GPIOE->IDR & KEYS) != KEYS)
    if (ticks >= HOLD_MS) return true;
  return false;
}

static void restart(uint32_t note) {
  RTC->BKP0R = note;
  NVIC_SystemReset();
}

// O firmware liga o cão de guarda dele, de 1 s. Este, de uns 5 s, vale para o firmware que trava antes disso.
static void watchdogBegin() {
  IWDG->KR = 0xCCCC;  // liga
  IWDG->KR = 0x5555;  // libera os ajustes
  IWDG->PR = 4;       // relógio de 32 kHz dividido por 64
  IWDG->RLR = 2500;
  for (uint32_t from = ticks; IWDG->SR && ticks - from < 10;) {}
  IWDG->KR = 0xAAAA;  // começa a contar do valor novo
}

// Devolve o chip como ele liga e pula para o firmware
[[noreturn]] static void runApp() {
  watchdogBegin();
  SysTick->CTRL = 0;
  SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk;
  RCC->AHB1RSTR = RCC_AHB1RSTR_GPIOERST;
  RCC->AHB1RSTR = 0;
  RCC->AHB1ENR = RCC_AHB1ENR_CCMDATARAMEN;
  RCC->APB1ENR = 0;
  SCB->VTOR = APP_START;
  const uint32_t* vectors = (const uint32_t*)APP_START;
  __asm volatile("msr msp, %0\n dsb\n isb\n bx %1" : : "r"(vectors[0]), "r"(vectors[1]));
  __builtin_unreachable();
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
    .idVendor = 0xF055,   // o par da button box é F055:A540 (src/config.h)
    .idProduct = 0xA541,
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
  } else if (index == 3) {  // o mesmo número de série do firmware
    for (uint32_t i = 0; i < 24; i++) {
      const uint8_t digit = (((const uint32_t*)UID_BASE)[i / 8] >> (28 - 4 * (i % 8))) & 15;
      desc[++n] = digit < 10 ? '0' + digit : 'A' + digit - 10;
    }
  } else if (index < 3) {
    for (const char* text = index == 1 ? "OnTrack" : "OnTrack Box - atualizacao"; *text; text++) desc[++n] = *text;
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

void OTG_FS_IRQHandler(void) { tud_int_handler(0); }

}  // extern "C"

// 168 MHz a partir do cristal de 8 MHz; o USB fica com 48 MHz
static void clockBegin() {
  RCC->CR |= RCC_CR_HSEON;
  while (!(RCC->CR & RCC_CR_HSERDY)) {}
  // 8 MHz / 8 * 336 = 336 MHz: dividido por 2 para o processador e por 7 para o USB
  RCC->PLLCFGR = 8 << RCC_PLLCFGR_PLLM_Pos | 336 << RCC_PLLCFGR_PLLN_Pos | 7 << RCC_PLLCFGR_PLLQ_Pos | RCC_PLLCFGR_PLLSRC_HSE;
  RCC->CR |= RCC_CR_PLLON;
  while (!(RCC->CR & RCC_CR_PLLRDY)) {}
  FLASH->ACR = FLASH_ACR_ICEN | FLASH_ACR_LATENCY_5WS;  // sem o cache de dados: ele mostraria a flash de antes de apagar
  while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_5WS) {}
  RCC->CFGR = RCC_CFGR_PPRE1_DIV4 | RCC_CFGR_PPRE2_DIV2;
  RCC->CFGR |= RCC_CFGR_SW_PLL;
  while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {}
  SystemCoreClock = 168000000;  // a TinyUSB acerta o tempo do USB por ele
}

static void usbBegin() {
  // Puxa o D+ para baixo por um instante, para o PC perceber que o dispositivo mudou
  GPIOA->BSRR = 1 << (12 + 16);
  GPIOA->MODER = (GPIOA->MODER & ~(3UL << 24)) | 1UL << 24;
  const uint32_t from = ticks;
  while (ticks - from < 20) {}
  GPIOA->OSPEEDR |= 0xFUL << 22;
  GPIOA->AFR[1] = (GPIOA->AFR[1] & ~(0xFFUL << 12)) | 0xAAUL << 12;  // PA11 e PA12: USB
  GPIOA->MODER = (GPIOA->MODER & ~(0xFUL << 22)) | 0xAUL << 22;
  RCC->AHB2ENR |= RCC_AHB2ENR_OTGFSEN;
  (void)RCC->AHB2ENR;
  const tusb_rhport_init_t init = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
  tusb_init(0, &init);
}

int main() {
  readNotes();
  SysTick_Config(16000);  // 1 ms com o relógio de 16 MHz com que o chip liga
  const bool wanted = ask == ASK_UPDATE || crashes >= MAX_CRASHES || (ask != ASK_RUN && keyHeld());
  if (!wanted && appValid()) runApp();

  clockBegin();
  SysTick_Config(168000);
  RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
  (void)RCC->AHB1ENR;
  GPIOA->MODER = (GPIOA->MODER & ~(0xFUL << 12)) | 5UL << 12;  // os LEDs da placa, no PA6 e no PA7
  usbBegin();
  heardAt = ticks;

  while (true) {
    tud_task();
    const uint32_t now = ticks;
    if (answering && tud_hid_report(REPORT_ID, answer, sizeof(answer))) answering = false;
    // Os dois LEDs piscam alternados: modo de atualização. Mais depressa, está recebendo.
    const bool first = now / (receiveProgress() < 0 ? 400 : 80) % 2;
    GPIOA->BSRR = first ? 1 << 6 | 1 << (7 + 16) : 1 << 7 | 1 << (6 + 16);
    if (runAt && now >= runAt) restart(ASK_RUN);
    if (now - heardAt > IDLE_MS) {
      heardAt = now;
      if (appValid()) restart(ASK_RUN);
    }
  }
}
