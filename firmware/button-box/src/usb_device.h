// USB da button box: controle de jogo, teclado e canal do OnTrack, tudo por HID.
#pragma once

#include <stdint.h>

// Texto que cabe em cada relatório do canal do OnTrack: 64 bytes menos o ID e o tamanho
constexpr uint8_t APP_CHUNK = 62;

void usbBegin();
void usbTask();
bool usbMounted();
bool usbSuspended();

// Manda os botões para o jogo quando mudam. Chamar sempre: ele tenta de novo se o USB estiver ocupado.
void usbSendButtons(uint32_t buttons);
// O mesmo para o teclado: Ctrl, Shift, Alt e Windows nos bits de `mods`, uma tecla, e uma de música ou volume
void usbSendKeys(uint8_t mods, uint8_t key, uint16_t media);

bool usbAppReady();
void usbAppSend(const char* text, uint8_t len);
