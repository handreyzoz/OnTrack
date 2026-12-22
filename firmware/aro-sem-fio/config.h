// Ligações do aro. Mude aqui para combinar com a sua montagem.
//
// Montagem atual: ESP32 DevKit de 30 pinos, com 2 borboletas de câmbio, 6 botões e 1 encoder EC11,
// alimentado por 18650 + TP4056 (com proteção) + MT3608 regulado em 5,0 V no VIN.
//
// Todos os botões ligam entre o pino e o GND (o pino tem resistor de pull-up interno).
// Use -1 para desligar uma parte que você não montou.
//
// Pinos que NÃO podem ser usados no ESP32-WROOM-32:
//   6 a 11  memória flash
//   1 e 3   USB (Monitor Serial)
//   12      se estiver em nível alto ao ligar, o ESP32 não inicia
//   34 a 39 só servem de entrada e não têm pull-up: use só para as borboletas analógicas e a bateria

#pragma once

// Nome que aparece no Bluetooth do Windows e no OnTrack
#define DEVICE_NAME "OnTrack Aro"

// Modelo do aro: o OnTrack usa para escolher a foto e onde ficam os botões nela
#define RIM_MODEL "formula"

// ---------- Botões ligados direto ----------
// Um fio por botão. São os primeiros botões do jogo, na ordem desta lista.
const int8_t DIRECT_PINS[] = {
    32,  // botão 1: borboleta de subir marcha (também acorda o aro)
    33,  // botão 2: borboleta de descer marcha
    25,  // botão 3
    26,  // botão 4
    27,  // botão 5
    14,  // botão 6
    13,  // botão 7
    16,  // botão 8 (RX2)
    22,  // botão 9: clique do encoder (os dois pinos do lado do botão do EC11)
};

// ---------- Matriz de botões ----------
// Para mais botões: linhas x colunas, com um diodo 1N4148 em cada botão (a listra virada para a linha).
// Desligada nesta montagem.
const int8_t MATRIX_ROW_PINS[] = {-1};
const int8_t MATRIX_COL_PINS[] = {-1};

// ---------- Encoders rotativos ----------
// Pino A e pino B de cada encoder; o pino do meio (C) vai no GND.
// Cada encoder vira 2 botões (um para cada lado), numerados depois dos diretos: aqui, 10 e 11.
// Se girar ao contrário, troque A e B. Para desligar: {{-1, -1}}.
// Módulo de 5 pinos com S1 no D21 e S2 no D19: nesta ordem, o sentido horário é o botão 10.
const int8_t ENCODER_PINS[][2] = {{19, 21}};
// Passos por clique: 4 na maioria dos EC11. Se só contar a cada dois cliques, use 2.
#define ENCODER_STEPS_PER_DETENT 4

// ---------- Borboletas de embreagem (analógicas) ----------
// Potenciômetro ou sensor hall: pontas no 3V3 e no GND, meio no pino.
// Só pinos do ADC1 (32 a 39): os outros não funcionam com o Bluetooth ligado.
// Desligadas nesta montagem (seriam 36 = VP e 39 = VN).
#define CLUTCH_LEFT_PIN -1
#define CLUTCH_RIGHT_PIN -1

// ---------- Bateria ----------
// Divisor de tensão: 100k da entrada do MT3608 (depois da chave) até o pino e 100k do pino ao GND = 2.0.
// Sem o divisor montado, use -1: pino solto lê lixo e o aro dormiria por "bateria fraca".
#define BATTERY_PIN 35
#define BATTERY_DIVIDER 2.0f

// ---------- Acordar ----------
// O aro dorme depois de um tempo sem uso (ajustável no OnTrack) e acorda quando este botão é apertado.
// O botão EN da placa também acorda (reinicia).
// Precisa ser um pino RTC (0, 2, 4, 12 a 15, 25 a 27, 32 a 39). Padrão: borboleta de subir marcha.
#define WAKE_PIN 32

// ---------- LED ----------
// Pisca devagar: procurando o PC. Aceso: conectado. Duas piscadas: bateria fraca. Rápido: calibrando.
#define LED_PIN 2        // LED azul da placa. -1 desliga.
#define LED_ON_LEVEL HIGH
