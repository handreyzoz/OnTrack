// Configuração da montagem do iFlag: Blue Pill com um painel WS2812B de 8x8. As ligações estão no README.md.
#pragma once

#include <Arduino.h>

#include "panel.h"

#define FW_VERSION "1.0.0"
#define DEVICE_NAME "OnTrack iFlag"  // nome no Windows
#define DEVICE_MODEL "iflag"

// Identificação USB, para uso pessoal. Se o iFlag for distribuído, registre um par próprio.
#define USB_VID 0xF055
#define USB_PID 0xA530

// ---------- LEDs ----------
// Os dados saem no PB15. O pino é fixo, porque usa o SPI2.
// Corrente máxima do painel, em mA. Se passar disso, o firmware baixa o brilho de todos.
// 400 é para o painel alimentado pelo USB, que dá até 500. Só aumente com uma fonte de 5 V separada.
#define LED_MAX_MA 400
// Brilho do branco que enche o painel ao ligar, em % do brilho máximo escolhido
#define LED_START_PERCENT 25
