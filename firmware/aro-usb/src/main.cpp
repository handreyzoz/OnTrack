// Aro com fio do OnTrack: controle de jogo USB com barra de RPM pelo SimHub.
// Montagem e gravação no README.md; conversa com o app no PROTOCOLO.md.

#include <IWatchdog.h>

#include "app_channel.h"
#include "combos.h"
#include "config.h"
#include "inputs.h"
#include "leds.h"
#include "settings.h"
#include "update.h"
#include "usb_device.h"

// LED da placa: aceso com o PC conectado, piscando sem ele. Acende em LOW.
static void updateStatusLed(uint32_t now) {
  const bool on = usbMounted() ? !usbSuspended() : now % 1000 < 100;
  digitalWrite(PC13, on ? LOW : HIGH);
}

void setup() {
  IWatchdog.begin(1000000);  // travou por 1 s: reinicia
  pinMode(PC13, OUTPUT);
  settingsLoad();
  inputsBegin();
  ledsBegin();
  usbBegin();
}

void loop() {
  IWatchdog.reload();
  usbTask();
  const uint32_t now = millis();
  const uint32_t buttons = inputsRead(now);
  usbSendButtons(combosFilter(buttons, WAITING_BUTTONS, sEncMs, now));
  ledsLoop(now, usbSuspended());
  appLoop(now, buttons);
  settingsLoop(now);
  updateLoop(now);
  updateStatusLed(now);
}
