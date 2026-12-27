#include "usb_device.h"

#include <tusb.h>

#include "app_channel.h"
#include "config.h"

// O jogo fica numa interface só dele: o app não atrasa os botões
enum { ITF_GAMEPAD, ITF_APP, ITF_KEYBOARD, ITF_COUNT };
enum : uint8_t { REPORT_APP = 0x01, REPORT_KEYS = 0x01, REPORT_MEDIA = 0x02 };

struct __attribute__((packed)) GamepadReport {
  uint32_t buttons;
  int8_t x, y;
};

// ---------------------------------------------------------------- descritores

static const uint8_t GAMEPAD_DESC[] = {
    0x05, 0x01,  // Usage Page (Generic Desktop)
    0x09, 0x05,  // Usage (Game Pad)
    0xA1, 0x01,  // Collection (Application)
    0x05, 0x09,  //   Usage Page (Button)
    0x19, 0x01,  //   Usage Minimum (1)
    0x29, 0x20,  //   Usage Maximum (32)
    0x15, 0x00,  //   Logical Minimum (0)
    0x25, 0x01,  //   Logical Maximum (1)
    0x75, 0x01,  //   Report Size (1)
    0x95, 0x20,  //   Report Count (32)
    0x81, 0x02,  //   Input (Data, Variable, Absolute)
    // Eixos parados no centro: alguns jogos ignoram controle sem eixo
    0x05, 0x01,  //   Usage Page (Generic Desktop)
    0x09, 0x30,  //   Usage (X)
    0x09, 0x31,  //   Usage (Y)
    0x15, 0x81,  //   Logical Minimum (-127)
    0x25, 0x7F,  //   Logical Maximum (127)
    0x75, 0x08,  //   Report Size (8)
    0x95, 0x02,  //   Report Count (2)
    0x81, 0x02,  //   Input (Data, Variable, Absolute)
    0xC0,        // End Collection
};

static const uint8_t APP_DESC[] = {
    0x06, 0x01, 0xFF,  // Usage Page (0xFF01)
    0x09, 0x01,        // Usage (0x01)
    0xA1, 0x01,        // Collection (Application)
    0x85, REPORT_APP,  //   Report ID
    0x15, 0x00,        //   Logical Minimum (0)
    0x26, 0xFF, 0x00,  //   Logical Maximum (255)
    0x75, 0x08,        //   Report Size (8)
    0x95, 0x3F,        //   Report Count (63)
    0x09, 0x02,        //   Usage (0x02)
    0x81, 0x02,        //   Input (Data, Variable, Absolute)
    0x09, 0x03,        //   Usage (0x03)
    0x91, 0x02,        //   Output (Data, Variable, Absolute)
    0xC0,              // End Collection
};

static const uint8_t KEYBOARD_DESC[] = {TUD_HID_REPORT_DESC_KEYBOARD(HID_REPORT_ID(REPORT_KEYS)),
                                        TUD_HID_REPORT_DESC_CONSUMER(HID_REPORT_ID(REPORT_MEDIA))};

enum { STR_LANG, STR_MANUFACTURER, STR_PRODUCT, STR_SERIAL };

static const tusb_desc_device_t DEVICE_DESC = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = 0,
    .bDeviceSubClass = 0,
    .bDeviceProtocol = 0,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = USB_VID,
    .idProduct = USB_PID,
    .bcdDevice = 0x0120,
    .iManufacturer = STR_MANUFACTURER,
    .iProduct = STR_PRODUCT,
    .iSerialNumber = STR_SERIAL,
    .bNumConfigurations = 1,
};

static const uint8_t CONFIG_DESC[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_COUNT, 0, TUD_CONFIG_DESC_LEN + 2 * TUD_HID_DESC_LEN + TUD_HID_INOUT_DESC_LEN, 0, 500),
    TUD_HID_DESCRIPTOR(ITF_GAMEPAD, 0, HID_ITF_PROTOCOL_NONE, sizeof(GAMEPAD_DESC), 0x81, 8, 1),
    TUD_HID_INOUT_DESCRIPTOR(ITF_APP, 0, HID_ITF_PROTOCOL_NONE, sizeof(APP_DESC), 0x02, 0x82, 64, 1),
    TUD_HID_DESCRIPTOR(ITF_KEYBOARD, 0, HID_ITF_PROTOCOL_NONE, sizeof(KEYBOARD_DESC), 0x83, 16, 1),
};

extern "C" {

const uint8_t* tud_descriptor_device_cb(void) { return (const uint8_t*)&DEVICE_DESC; }
const uint8_t* tud_descriptor_configuration_cb(uint8_t) { return CONFIG_DESC; }
const uint8_t* tud_hid_descriptor_report_cb(uint8_t itf) {
  return itf == ITF_GAMEPAD ? GAMEPAD_DESC : itf == ITF_APP ? APP_DESC : KEYBOARD_DESC;
}

const uint16_t* tud_descriptor_string_cb(uint8_t index, uint16_t) {
  static uint16_t desc[32];
  char serial[25];
  const char* text;
  switch (index) {
    case STR_LANG:
      desc[0] = (TUSB_DESC_STRING << 8) | 4;
      desc[1] = 0x0409;
      return desc;
    case STR_MANUFACTURER: text = "OnTrack"; break;
    case STR_PRODUCT: text = DEVICE_NAME; break;
    case STR_SERIAL:  // número único do chip
      snprintf(serial, sizeof(serial), "%08lX%08lX%08lX", HAL_GetUIDw0(), HAL_GetUIDw1(), HAL_GetUIDw2());
      text = serial;
      break;
    default: return nullptr;
  }
  uint8_t n = 0;
  while (text[n] && n < 31) {
    desc[1 + n] = (uint8_t)text[n];
    n++;
  }
  desc[0] = (TUSB_DESC_STRING << 8) | (2 + 2 * n);
  return desc;
}

// ---------------------------------------------------------------- relatórios

static GamepadReport gamepad;
static bool gamepadPending = true;
static uint8_t keyMods = 0, keyCode = 0;
static uint16_t keyMedia = 0;
static bool keysPending = false, mediaPending = false;

uint16_t tud_hid_get_report_cb(uint8_t itf, uint8_t, hid_report_type_t type, uint8_t* buffer, uint16_t len) {
  if (itf != ITF_GAMEPAD || type != HID_REPORT_TYPE_INPUT || len < sizeof(gamepad)) return 0;
  memcpy(buffer, &gamepad, sizeof(gamepad));
  return sizeof(gamepad);
}

void tud_hid_set_report_cb(uint8_t itf, uint8_t id, hid_report_type_t, const uint8_t* data, uint16_t len) {
  if (itf != ITF_APP || len == 0) return;
  if (id == 0) {  // veio pelo endpoint de saída: o ID é o primeiro byte
    id = *data++;
    len--;
  }
  if (id == REPORT_APP) appReceive(data, len);
}

void tud_mount_cb(void) { gamepadPending = true; }
void tud_resume_cb(void) { gamepadPending = true; }

void OTG_FS_IRQHandler(void) { tud_int_handler(0); }

}  // extern "C"

void usbBegin() {
  // Além do resistor do D+ que o chip liga sozinho, a placa tem um fixo (R21). Por causa dele, o PC só reconhece a
  // button box de novo, depois de gravar ou reiniciar, se a linha for puxada para baixo por um instante.
  pinMode(PA12, OUTPUT);
  digitalWrite(PA12, LOW);
  delay(20);

  __HAL_RCC_GPIOA_CLK_ENABLE();
  GPIO_InitTypeDef pins = {};
  pins.Pin = GPIO_PIN_11 | GPIO_PIN_12;
  pins.Mode = GPIO_MODE_AF_PP;
  pins.Pull = GPIO_NOPULL;
  pins.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
  pins.Alternate = GPIO_AF10_OTG_FS;
  HAL_GPIO_Init(GPIOA, &pins);

  // O PA9 fica livre: a TinyUSB já não vigia os 5 V do cabo por ele (vbus_sensing)
  __HAL_RCC_USB_OTG_FS_CLK_ENABLE();
  const tusb_rhport_init_t init = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
  tusb_init(0, &init);
}

void usbTask() { tud_task(); }
bool usbMounted() { return tud_mounted(); }
bool usbSuspended() { return tud_suspended(); }

void usbSendButtons(uint32_t buttons) {
  if (buttons != gamepad.buttons) {
    gamepad.buttons = buttons;
    gamepadPending = true;
  }
  if (gamepadPending && tud_hid_n_ready(ITF_GAMEPAD) && tud_hid_n_report(ITF_GAMEPAD, 0, &gamepad, sizeof(gamepad)))
    gamepadPending = false;
}

void usbSendKeys(uint8_t mods, uint8_t key, uint16_t media) {
  if (mods != keyMods || key != keyCode) {
    keyMods = mods;
    keyCode = key;
    keysPending = true;
  }
  if (media != keyMedia) {
    keyMedia = media;
    mediaPending = true;
  }
  if (keysPending && tud_hid_n_ready(ITF_KEYBOARD)) {
    uint8_t codes[6] = {keyCode};
    if (tud_hid_n_keyboard_report(ITF_KEYBOARD, REPORT_KEYS, keyMods, codes)) keysPending = false;
  }
  if (mediaPending && tud_hid_n_ready(ITF_KEYBOARD) && tud_hid_n_report(ITF_KEYBOARD, REPORT_MEDIA, &keyMedia, sizeof(keyMedia)))
    mediaPending = false;
}

bool usbAppReady() { return tud_hid_n_ready(ITF_APP); }

void usbAppSend(const char* text, uint8_t len) {
  uint8_t report[1 + APP_CHUNK] = {};
  report[0] = len;
  memcpy(report + 1, text, len);
  tud_hid_n_report(ITF_APP, REPORT_APP, report, sizeof(report));
}
