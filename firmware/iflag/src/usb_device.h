// USB do iFlag: LEDs do SimHub e canal do OnTrack, tudo por HID.
#pragma once

#include <stdint.h>

// Texto que cabe em cada relatório do canal do OnTrack: 64 bytes menos o ID e o tamanho
constexpr uint8_t APP_CHUNK = 62;

void usbBegin();
void usbTask();
bool usbMounted();
bool usbSuspended();

bool usbAppReady();
void usbAppSend(const char* text, uint8_t len);
