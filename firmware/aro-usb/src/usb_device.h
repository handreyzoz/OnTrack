// USB do aro: controle de jogo, LEDs do SimHub e canal do OnTrack, tudo por HID.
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

bool usbAppReady();
void usbAppSend(const char* text, uint8_t len);
