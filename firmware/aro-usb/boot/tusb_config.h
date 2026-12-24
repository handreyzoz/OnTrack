// Configuração da TinyUSB no programa de atualização: só uma interface HID.
#pragma once

#define CFG_TUSB_MCU OPT_MCU_STM32F1
#define CFG_TUSB_OS OPT_OS_NONE
#define CFG_TUSB_RHPORT0_MODE (OPT_MODE_DEVICE | OPT_MODE_FULL_SPEED)

#define CFG_TUD_ENABLED 1
#define CFG_TUD_ENDPOINT0_SIZE 64
#define CFG_TUD_INTERFACE_MAX 1
#define CFG_TUD_HID 1
#define CFG_TUD_HID_EP_BUFSIZE 64
