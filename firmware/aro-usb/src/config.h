// Configuração da montagem do aro. É o único arquivo que muda de um aro para outro.
//
// Montagem atual: Blue Pill com 2 borboletas de câmbio, 4 botões, 2 encoders EC11 com clique e 10 LEDs WS2812B.
// As ligações estão no README.md.
#pragma once

#include <Arduino.h>

#define FW_VERSION "2.7.0"
#define DEVICE_NAME "OnTrack Aro"  // nome no Windows
#define RIM_MODEL "formula"        // diz ao app qual foto do aro usar

// Identificação USB, para uso pessoal. Se o aro for distribuído, registre um par próprio.
#define USB_VID 0xF055
#define USB_PID 0xA520

// ---------- Botões ----------
// Cada botão liga entre o pino e o GND. A ordem é a numeração no jogo: 1, 2, 3...
// O desenho da aba do SimHub conta com esta quantidade e esta ordem (Spots, em simhub/RimModel.cs).
const uint32_t BUTTON_PINS[] = {
    PB1,   // botão 1: borboleta de subir marcha
    PB0,   // botão 2: borboleta de descer marcha
    PA7,   // botões 3 a 6
    PA6,
    PA5,
    PA4,
    PB8,   // botão 7: clique do encoder 1 (KEY)
    PB12,  // botão 8: clique do encoder 2 (KEY)
};

// Os que nunca esperam para saber se são parte de uma combinação do OnTrack (combos.h): a troca de marcha
// chega ao jogo na hora. O bit 0 é o botão 1.
#define PADDLE_BUTTONS 0b11

// ---------- Encoders ----------
// {S2, S1} de cada encoder. Cada um vira 2 botões, depois dos de cima: anti-horário e horário.
// Se girar ao contrário, troque os dois pinos de lugar.
const uint32_t ENCODER_PINS[][2] = {
    {PB7, PB6},    // encoder 1: botões 9 e 10
    {PB14, PB13},  // encoder 2: botões 11 e 12
};
// Passos por clique: 4 na maioria dos EC11. Se só contar a cada dois cliques, use 2.
#define ENCODER_STEPS_PER_DETENT 4

// ---------- LEDs ----------
// WS2812B com os dados no PB15. O pino é fixo, porque usa o SPI2.
#define LED_COUNT 10
// Corrente máxima dos LEDs, em mA. Se passar disso, o firmware baixa o brilho de todos.
#define LED_MAX_MA 250
// Brilho do branco que enche a barra ao ligar, em % do brilho máximo escolhido
#define LED_START_PERCENT 25
