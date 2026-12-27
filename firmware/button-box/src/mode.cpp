#include "mode.h"

static constexpr uint32_t FORGET_MS = 12000;  // o app fechou, ou a conversa caiu: ele repete a cada 5 s

static bool appHere = false, onTrack = false, keyBefore = false;
static uint32_t heardAt = 0, touchedAt = 0;
static uint32_t last = 0, appButtons = 0;

void modeAppHere(bool here, uint32_t now) {
  appHere = here;
  heardAt = now;
}

uint32_t modeFilter(uint32_t buttons, bool key, uint32_t backMs, uint32_t now) {
  if (appHere && now - heardAt > FORGET_MS) appHere = false;
  if (buttons || key) touchedAt = now;
  if (key && !keyBefore) onTrack = !onTrack;
  keyBefore = key;
  if (!appHere || (backMs && now - touchedAt >= backMs)) onTrack = false;

  const uint32_t pressed = buttons & ~last;
  last = buttons;
  appButtons = (appButtons | (onTrack ? pressed : 0)) & buttons;
  return buttons & ~appButtons;
}

void modeTouched(uint32_t now) { touchedAt = now; }
bool modeAppHere() { return appHere; }
bool modeOnTrack() { return onTrack; }
uint32_t modeAppButtons() { return appButtons; }
