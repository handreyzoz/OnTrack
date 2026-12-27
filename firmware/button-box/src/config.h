// Configuração da montagem da button box. É o único arquivo que muda de uma montagem para outra.
//
// Montagem atual: STM32_F4VE com 12 botões, o botão MODO e 2 encoders EC11 com clique.
// Os pinos ficam fora dos que a tela, o toque, o cartão e a memória da placa usam. As ligações estão no README.md.
#pragma once

#include <Arduino.h>

#define FW_VERSION "1.3.0"
#define DEVICE_NAME "OnTrack Box"  // nome no Windows
#define BOX_MODEL "box"            // diz ao app qual desenho usar

// Identificação USB, para uso pessoal. Se a button box for distribuída, registre um par próprio.
#define USB_VID 0xF055
#define USB_PID 0xA540

// ---------- Botões ----------
// Cada botão liga entre o pino e o GND. A ordem é a numeração no jogo: 1, 2, 3...
// Os 12 primeiros são vizinhos na barra J2 da placa.
const uint32_t BUTTON_PINS[] = {
    PE5, PE6, PC0, PC1,  // botões 1 a 4
    PC2, PC3, PA1, PA2,  // botões 5 a 8
    PA3, PA4, PA5, PC4,  // botões 9 a 12
    PB9,                 // botão 13: clique do encoder 1 (KEY)
    PB6,                 // botão 14: clique do encoder 2 (KEY)
};

// Troca entre o jogo e o OnTrack (mode.h). O jogo nunca vê este botão.
// Apertado ao ligar, ele abre o modo de atualização: o pino se repete no boot/boot.cpp.
#define MODE_PIN PE2

// ---------- Encoders ----------
// {S2, S1} de cada encoder. Cada um vira 2 botões, depois dos de cima: anti-horário e horário.
// Se girar ao contrário, troque os dois pinos de lugar.
const uint32_t ENCODER_PINS[][2] = {
    {PE0, PE1},  // encoder 1: botões 15 e 16
    {PB7, PB8},  // encoder 2: botões 17 e 18
};
// Passos por clique: 4 na maioria dos EC11. Se só contar a cada dois cliques, use 2.
#define ENCODER_STEPS_PER_DETENT 4

// ---------- LEDs da placa ----------
// Acendem em LOW
#define USB_LED PA6   // D2: aceso com o PC conectado, piscando sem ele
#define MODE_LED PA7  // D3: aceso no modo OnTrack

// ---------- Tela ----------
// ILI9341 de 320 x 240 no conector de tela da placa, em 16 bits, e o toque XPT2046 (lcd.cpp e touch.cpp). Sem a tela, o resto
// funciona igual.
#define SCREEN_LIGHT PB1
// O que o toque mede na borda de cada lado da imagem. Os eixos dele são trocados: um vale para a largura e o outro para a altura.
#define TOUCH_LEFT 400
#define TOUCH_RIGHT 3882
#define TOUCH_TOP 62
#define TOUCH_BOTTOM 3918

// ---------- Contas ----------
constexpr uint8_t BUTTON_COUNT = sizeof(BUTTON_PINS) / sizeof(BUTTON_PINS[0]);
constexpr uint8_t ENCODER_COUNT = sizeof(ENCODER_PINS) / sizeof(ENCODER_PINS[0]);
constexpr uint8_t TOTAL_BUTTONS = BUTTON_COUNT + 2 * ENCODER_COUNT;
static_assert(TOTAL_BUTTONS <= 32, "o controle de jogo tem 32 botões");
