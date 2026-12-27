#include "update.h"

#include <Arduino.h>

#include "image.h"
#include "settings.h"

static constexpr uint32_t RESTART_MS = 100;
static constexpr uint32_t HEALTHY_MS = 10000;  // funcionou esse tempo: não está travando

static uint32_t requestedAt = 0;
static bool requested = false, healthy = false;

uint32_t updateBootVersion() {
  const ImageHeader* boot = (const ImageHeader*)BOOT_START;
  return boot->magic == BOOT_MAGIC ? boot->version : 0;
}

void updateRequest(uint32_t now) {
  requested = true;
  requestedAt = now;
}

static void openNotes() {
  __HAL_RCC_PWR_CLK_ENABLE();
  HAL_PWR_EnableBkUpAccess();
}

void updateLoop(uint32_t now) {
  if (!healthy && now >= HEALTHY_MS) {
    healthy = true;
    openNotes();
    RTC->BKP1R = 0;
  }
  if (!requested || now - requestedAt < RESTART_MS) return;
  settingsSave();
  openNotes();
  RTC->BKP0R = ASK_UPDATE;
  NVIC_SystemReset();
}
