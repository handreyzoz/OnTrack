// Button box do OnTrack: controle de jogo USB que também comanda o OnTrack.
// Montagem e gravação no README.md; conversa com o app no PROTOCOLO.md.

#include <IWatchdog.h>

#include "app_channel.h"
#include "config.h"
#include "inputs.h"
#include "keys.h"
#include "lcd.h"
#include "mode.h"
#include "screen.h"
#include "settings.h"
#include "touch.h"
#include "update.h"
#include "usb_device.h"

static void updateLeds(uint32_t now) {
  const bool connected = usbMounted() ? !usbSuspended() : now % 1000 < 100;
  digitalWrite(USB_LED, connected ? LOW : HIGH);
  digitalWrite(MODE_LED, modeOnTrack() ? LOW : HIGH);
}

// `used`: alguém mexeu em algum botão
static void updateScreen(uint32_t now, bool used) {
  if (!lcdFound()) return;
  static uint32_t touchAt = 0;
  screenTick(now, usbMounted() && !usbSuspended(), modeAppHere(), modeOnTrack(), modeAppButtons(), 1000 * sBack);
  if (used) screenUsed(now);
  if (now - touchAt >= 10) {
    touchAt = now;
    int x = 0, y = 0;
    const bool down = touchRead(x, y);
    if (down) modeTouched(now);
    screenTouch(down, x, y, now);
  }
  // Um pedaço pequeno por volta: os botões e o USB não esperam a tela
  static uint16_t pixels[3840];
  Canvas canvas;
  canvas.pixels = pixels;
  if (screenPaint(canvas, sizeof(pixels) / sizeof(pixels[0]))) lcdPush(canvas);
  lcdLight(screenDim() ? max<int32_t>(sBright / 4, 5) : sBright);
}

void setup() {
  settingsLoad();
  lcdBegin();  // antes do cão de guarda: a tela demora a acordar
  if (lcdFound()) touchBegin();
  screenRepaint();
  IWatchdog.begin(1000000);  // travou por 1 s: reinicia
  pinMode(USB_LED, OUTPUT);
  pinMode(MODE_LED, OUTPUT);
  inputsBegin();
  usbBegin();
}

void loop() {
  IWatchdog.reload();
  usbTask();
  const uint32_t now = millis();
  const uint32_t buttons = inputsRead(now);
  const bool before = modeOnTrack();
  const uint32_t forGame = modeFilter(buttons, inputsModeKey(), 1000 * sBack, now);
  if (modeOnTrack() != before) inputsDropTurns();
  const KeyOutput touched = keysRead(now);
  usbSendButtons(forGame | touched.buttons);
  usbSendKeys(touched.mods, touched.key, touched.media);
  appLoop(now, buttons);
  settingsLoop(now);
  updateLoop(now);
  updateLeds(now);
  updateScreen(now, buttons || inputsModeKey());
}
