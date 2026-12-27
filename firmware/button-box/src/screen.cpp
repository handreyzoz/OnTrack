#include "screen.h"

#include <stdio.h>
#include <string.h>

#include <initializer_list>

#include "keys.h"

// ---------------------------------------------------------------- o conteúdo

static char texts[TEXT_COUNT][64];
static PageState state;
static uint8_t tab = TAB_CAR, lastKeys = TAB_CAR;  // `lastKeys`: para onde os Ajustes voltam
static bool pcHere = false, appHere = false, modeOn = false;
static uint32_t clockNow = 0, pageAt = 0, usedAt = 0;
static int8_t onAir = SCENE_UNKNOWN;  // vale só com o app aberto

static bool onKeys() { return pcHere && tab < TAB_TUNES; }
static bool onPage(uint8_t page) { return pcHere && appHere && tab == TAB_TUNES && state.page == page; }

// ---------------------------------------------------------------- o que mudou

static Rect dirty[24];
static uint8_t dirtyCount = 0;
static int16_t doneRows = 0;  // do dirty[0], linhas já desenhadas

static void touchUp(const Rect& r) {
  // O que está sendo desenhado (o primeiro) recomeça numa entrada nova: uma parte dele pode já ter saído
  for (uint8_t i = doneRows ? 1 : 0; i < dirtyCount; i++)
    if (!memcmp(&dirty[i], &r, sizeof(r))) return;
  if (dirtyCount == sizeof(dirty) / sizeof(dirty[0])) {
    screenRepaint();
    return;
  }
  dirty[dirtyCount++] = r;
}

void screenRepaint() {
  dirty[0] = {0, 0, SCREEN_W, SCREEN_H};
  dirtyCount = 1;
  doneRows = 0;
}

// ---------------------------------------------------------------- as partes

constexpr int16_t NAV_Y = 200, NAV_H = 40, WIDE = 125, NARROW = 65;  // a aba aberta é larga, com o nome
constexpr Rect BACK_AREA = {0, 0, 160, 42}, TITLE = {34, 8, 200, 22};
constexpr Rect DOWN = {6, 44, 80, 98}, UP = {234, 44, 80, 98}, MIDDLE = {90, 44, 140, 98};
constexpr Rect BAR = {14, 152, 294, 22}, NOTE = {6, 178, 308, 18};
constexpr Rect ROWS[] = {{6, 46, 250, 46}, {6, 96, 250, 46}, {6, 146, 250, 46}};
constexpr Rect PREV = {262, 46, 52, 71}, NEXT = {262, 121, 52, 71}, FOOT = {110, 8, 202, 22};
constexpr Rect NO = {6, 118, 151, 74}, YES = {163, 118, 151, 74}, ASKED = {10, 38, 300, 72};
constexpr int SEGMENTS = 22;

static Rect cell(int i) { return {(int16_t)(6 + i % 3 * 105), (int16_t)(6 + i / 3 * 97), 98, 90}; }

static Rect tabRect(uint8_t t) {
  const int16_t x = t * NARROW + (t > tab ? WIDE - NARROW : 0);
  return {x, NAV_Y, t == tab ? WIDE : NARROW, NAV_H};
}

enum Hit : uint8_t {
  NOTHING, KEYS_TAB, TUNES_TAB = KEYS_TAB + TAB_TUNES, KEY, TILE = KEY + KEYS_IN_PAGE, LESS = TILE + 6, MORE, USE, ROW, BACKWARD = ROW + 3,
  FORWARD, CANCEL, RETURN, HIT_COUNT, OPEN = HIT_COUNT, SCENE = OPEN + 6, TAP_COUNT = SCENE + SCENE_COUNT
};
// O que o app recebe de cada toque. As teclas e as abas delas não são com ele.
static constexpr const char* NAMES[TAP_COUNT] = {
    "", "", "", "", "tunes", "", "", "", "", "", "", "tune0", "tune1", "tune2", "tune3", "tune4", "tune5", "down", "up", "use",
    "row0", "row1", "row2", "prev", "next", "no", "back", "open0", "open1", "open2", "open3", "open4", "open5",
    "scene0", "scene1", "scene2", "scene3", "scene4"};
static_assert(NAMES[TUNES_TAB][0] == 't' && NAMES[TILE][4] == '0' && NAMES[ROW][3] == '0' && NAMES[OPEN][4] == '0' &&
              NAMES[SCENE][5] == '0');
static uint8_t pressed = NOTHING;

static bool isKey(uint8_t hit) { return hit >= KEY && hit < TILE; }

static Rect hitRect(uint8_t hit) {
  if (hit >= KEYS_TAB && hit <= TUNES_TAB) return tabRect(hit - KEYS_TAB);
  if (isKey(hit)) return cell(hit - KEY);
  if (hit >= TILE && hit < LESS) return cell(hit - TILE);
  if (hit >= ROW && hit < BACKWARD) return ROWS[hit - ROW];
  switch (hit) {
    case LESS: return DOWN;
    case MORE: return UP;
    case USE: return state.page == PAGE_ASK ? YES : MIDDLE;
    case BACKWARD: return PREV;
    case FORWARD: return NEXT;
    case CANCEL: return NO;
    case RETURN: return BACK_AREA;
  }
  return {0, 0, 0, 0};
}

static uint8_t hitAt(int x, int y) {
  if (!pcHere) return NOTHING;
  for (uint8_t h = KEYS_TAB; h <= TUNES_TAB; h++)
    if (hitRect(h).has(x, y)) return h;
  const auto among = [x, y](uint8_t first, uint8_t last) -> uint8_t {
    for (uint8_t h = first; h <= last; h++)
      if (hitRect(h).has(x, y)) return h;
    return NOTHING;
  };
  if (onKeys()) {
    const uint8_t h = among(KEY, TILE - 1);
    return h && keys[tab * KEYS_IN_PAGE + h - KEY].kind != KEY_NONE ? h : (uint8_t)NOTHING;
  }
  if (!appHere) return NOTHING;
  uint8_t h = NOTHING;
  switch (state.page) {
    case PAGE_TUNES: return among(TILE, LESS - 1);
    case PAGE_ASK: h = among(CANCEL, CANCEL); return h ? h : state.allowed ? among(USE, USE) : (uint8_t)NOTHING;
    case PAGE_TUNE: h = among(RETURN, RETURN); return h ? h : state.allowed ? among(LESS, state.more < 0 ? USE : MORE) : (uint8_t)NOTHING;
    case PAGE_LIST: h = among(ROW, FORWARD); break;
  }
  if (!h) return among(RETURN, RETURN);
  if (h == BACKWARD) return state.more & 1 ? h : (uint8_t)NOTHING;
  if (h == FORWARD) return state.more & 2 ? h : (uint8_t)NOTHING;
  return state.allowed && texts[TEXT_ROW + h - ROW][0] ? h : (uint8_t)NOTHING;
}

// ---------------------------------------------------------------- trocar de página

// A página embaixo do dedo mudou: o que ele apertava não vale mais
static void changed() {
  if (isKey(pressed)) keysRelease();
  pressed = NOTHING;
  pageAt = clockNow;
  screenRepaint();
}

static void openTab(uint8_t t) {
  usedAt = clockNow;
  if (t < TAB_TUNES) lastKeys = t;
  tab = t;
  changed();
}

// Os Ajustes desde o começo. O app também volta ao começo e sempre manda a página de novo.
static void openTunes() {
  state.page = PAGE_TUNES;
  openTab(TAB_TUNES);
}

static void touchUpScenes() {
  for (uint8_t i = 0; onKeys() && i < KEYS_IN_PAGE; i++)
    if (keys[tab * KEYS_IN_PAGE + i].kind == KEY_SCENE) touchUp(cell(i));
}

void screenScene(int8_t scene) {
  if (scene == onAir) return;
  onAir = scene;
  touchUpScenes();
}

void screenTick(uint32_t now, bool pc, bool app, bool mode, uint32_t own, uint32_t backMs) {
  static uint32_t lastOwn = 0;
  clockNow = now;
  if (pc != pcHere) {
    pcHere = pc;
    usedAt = now;
    changed();
  }
  if (app != appHere) {
    appHere = app;
    if (tab == TAB_TUNES) changed();
    touchUpScenes();
  }
  if (mode != modeOn) {
    modeOn = mode;
    if (mode) openTunes();
    else if (tab == TAB_TUNES) openTab(lastKeys);
  }
  if (own & ~lastOwn && tab != TAB_TUNES) openTab(TAB_TUNES);  // um botão mudou um ajuste: mostra
  lastOwn = own;
  if (tab == TAB_TUNES && !modeOn && backMs && now - usedAt >= backMs) openTab(lastKeys);
}

void screenUsed(uint32_t now) { usedAt = now; }

bool screenDim() {
  static constexpr uint32_t IDLE_MS = 5 * 60 * 1000;
  return !pcHere || clockNow - usedAt > IDLE_MS;
}

void screenKeyChanged(uint8_t index) {
  if (onKeys() && index / KEYS_IN_PAGE == tab) touchUp(cell(index % KEYS_IN_PAGE));
}

// ---------------------------------------------------------------- o que chega do app

static void copyText(char* to, const char* from) {
  size_t n = strlen(from);
  if (n > sizeof(texts[0]) - 1) {
    n = sizeof(texts[0]) - 1;
    while (n && (from[n] & 0xC0) == 0x80) n--;  // não corta uma letra no meio
  }
  memcpy(to, from, n);
  to[n] = 0;
}

void screenText(uint8_t slot, const char* text) {
  if (slot >= TEXT_COUNT || !strcmp(texts[slot], text)) return;
  copyText(texts[slot], text);
  if (onPage(PAGE_TUNES) && slot < TEXT_TITLE) touchUp(cell(slot % 6));
  if (onPage(PAGE_TUNE)) {
    if (slot == TEXT_TITLE) touchUp(TITLE);
    if (slot == TEXT_BIG) touchUp(MIDDLE);
    if (slot == TEXT_NOTE) touchUp(NOTE);
  }
  if (onPage(PAGE_LIST)) {
    if (slot >= TEXT_ROW && slot < TEXT_ASK) touchUp(ROWS[slot - TEXT_ROW]);
    if (slot == TEXT_FOOT) touchUp(FOOT);
  }
  if (onPage(PAGE_ASK) && slot == TEXT_ASK) touchUp(ASKED);
}

static int filled(int more) { return more < 0 ? -1 : more >= 1000 ? SEGMENTS : more * SEGMENTS / 1000; }

void screenPage(const PageState& next) {
  if (next.page >= PAGE_COUNT) return;
  const PageState before = state;
  state = next;
  if (!onPage(next.page)) return;
  if (next.page != before.page) return changed();
  if (next.allowed != before.allowed) return screenRepaint();
  if (next.page == PAGE_TUNES && next.selected != before.selected)
    for (int i : {before.selected, next.selected})
      if (i >= 0 && i < 6) touchUp(cell(i));
  if (next.page == PAGE_TUNE && filled(next.more) != filled(before.more)) touchUp(BAR);
  if (next.page == PAGE_LIST) {
    if (next.selected != before.selected)
      for (int i : {before.selected, next.selected})
        if (i >= 0 && i < 3) touchUp(ROWS[i]);
    if (next.more != before.more) {
      touchUp(PREV);
      touchUp(NEXT);
    }
  }
}

// ---------------------------------------------------------------- o toque

static constexpr uint32_t SETTLE_MS = 250;  // a página acabou de mudar: um segundo toque sem querer não vale
static constexpr uint32_t REPEAT_AFTER_MS = 450, REPEAT_MS = 150;
static constexpr uint8_t MAX_REPEATS = 10;  // algo encostado na tela não muda um ajuste para sempre

static uint8_t taps[4];
static uint8_t tapCount = 0;
constexpr uint8_t REPEATED = 0x80;

static void tap(uint8_t hit) {
  if (appHere && tapCount < sizeof(taps)) taps[tapCount++] = hit;
}

const char* screenTap() {
  if (!tapCount) return nullptr;
  if (taps[0] == (REPEATED | LESS)) return "down+";
  if (taps[0] == (REPEATED | MORE)) return "up+";
  return NAMES[taps[0]];
}

void screenTapSent() {
  if (!tapCount) return;
  tapCount--;
  memmove(taps, taps + 1, tapCount);
}

static void press(uint8_t hit) {
  if (hit >= KEYS_TAB && hit <= TUNES_TAB) {
    if (hit != TUNES_TAB) return openTab(hit - KEYS_TAB);
    openTunes();
    tap(TUNES_TAB);
    return;
  }
  if (isKey(hit)) {
    const uint8_t i = tab * KEYS_IN_PAGE + hit - KEY;
    if (keys[i].kind == KEY_TUNE) {
      const uint8_t tune = keys[i].value;
      openTunes();
      tap(OPEN + tune);
      return;
    }
    if (keys[i].kind == KEY_SCENE) tap(SCENE + keys[i].value);
    else keysPress(i);
  } else {
    tap(hit);
  }
  pressed = hit;
  touchUp(hitRect(hit));
}

void screenTouch(bool down, int x, int y, uint32_t now) {
  static bool before = false;
  static uint32_t nextAt = 0;
  static uint8_t repeats = 0;
  clockNow = now;
  if (!appHere) tapCount = 0;
  if (down) usedAt = now;
  if (down && !before) {
    const uint8_t hit = now - pageAt < SETTLE_MS ? (uint8_t)NOTHING : hitAt(x, y);
    if (hit) press(hit);
    nextAt = now + REPEAT_AFTER_MS;
    repeats = 0;
  } else if (down && (pressed == LESS || pressed == MORE) && (int32_t)(now - nextAt) >= 0 && repeats < MAX_REPEATS && state.allowed) {
    tap(REPEATED | pressed);
    nextAt = now + REPEAT_MS;
    repeats++;
  } else if (!down && pressed) {
    if (isKey(pressed)) keysRelease();
    const Rect r = hitRect(pressed);
    pressed = NOTHING;
    touchUp(r);
  }
  before = down;
}

// ---------------------------------------------------------------- as páginas

static void drawTabs() {
  static const char* const TITLES[TAB_COUNT] = {"Carro", "Boxes", "Atalhos", "Ajustes"};
  fill({0, NAV_Y, SCREEN_W, NAV_H}, NAV);
  for (uint8_t t = 0; t < TAB_COUNT; t++) {
    Rect r = tabRect(t);
    if (t != tab) {
      icon(TAB_ICONS[t], TAB_ICON, r.x + (r.w - TAB_ICON) / 2, r.y + 8, FAINT);
      continue;
    }
    // Inclinada dos dois lados, menos onde encosta na borda da tela
    Rect red = {r.x, r.y, (int16_t)(r.w - 16), r.h};
    if (!t) red.x -= 20, red.w += 20;
    if (t == TAB_COUNT - 1) red.w += 40;
    slant(red, ACCENT);
    icon(TAB_ICONS[t], TAB_ICON, r.x + 14, r.y + 8, TEXT);
    text(ITALIC, r.x + 42, r.y + 14, TITLES[t], TEXT);
  }
}

// O quadriculado do logo se desfazendo, no canto da tecla apertada
static void drawChecks(const Rect& r) {
  static constexpr uint8_t SIZES[] = {8, 7, 6}, SHADES[] = {7, 6, 5};
  for (int col = 0; col < 3; col++)
    for (int row = col & 1; row < 4; row += 2) {
      const int16_t s = SIZES[col], x = r.x + 66 + col * 8 + (8 - s) / 2 + (3 - row) * 17 / 10, y = r.y + 8 + row * 8 + (8 - s) / 2;
      slant({x, y, s, s}, mix(ACCENT, TEXT, SHADES[col]));
    }
}

static void drawKeys() {
  for (int i = 0; i < KEYS_IN_PAGE; i++) {
    const Key& k = keys[tab * KEYS_IN_PAGE + i];
    const Rect r = cell(i);
    const bool on = pressed == KEY + i;
    if (k.kind == KEY_NONE) {
      card(r, NAV);
      continue;
    }
    const int8_t scene = appHere ? onAir : SCENE_UNKNOWN;
    const uint16_t ink = k.kind == KEY_SCENE && scene == SCENE_UNKNOWN && !on ? FAINT : TEXT;
    card(r, on || (k.kind == KEY_SCENE && scene == (int8_t)k.value) ? ACCENT : CARD);
    if (on) drawChecks(r);
    if (k.icon < ICON_COUNT && k.name[0]) {
      icon(ICONS[k.icon].at, KEY_ICON, r.x + 30, r.y + 14, ink);
      textIn(SMALL, {(int16_t)(r.x + 4), (int16_t)(r.y + 61), 90, 20}, k.name, ink);
    } else if (k.icon < ICON_COUNT) {
      icon(ICONS[k.icon].at, KEY_ICON, r.x + 30, r.y + 26, ink);
    } else {
      textIn(ITALIC, {(int16_t)(r.x + 5), r.y, 88, r.h}, k.name, ink, 2);
    }
  }
}

static bool isNumber(const char* s) {
  if (!*s) return false;
  for (; *s; s++)
    if (!strchr("0123456789%-", *s) && (uint8_t)*s != 0xC2 && (uint8_t)*s != 0xB0) return false;  // C2 B0 é o °
  return true;
}

static void drawTunes() {
  for (int i = 0; i < 6; i++) {
    const Rect r = cell(i);
    const bool on = pressed == TILE + i || state.selected == i;
    const char* value = texts[TEXT_VALUE + i];
    card(r, on ? ACCENT : CARD);
    textIn(SMALL, {(int16_t)(r.x + 4), (int16_t)(r.y + 12), 90, 20}, texts[TEXT_NAME + i], on ? TEXT : MUTED);
    const Rect at = {(int16_t)(r.x + 4), (int16_t)(r.y + 34), 90, 48};
    if (isNumber(value) && textWidth(VALUE, value) <= at.w) textIn(VALUE, at, value, TEXT);
    else textIn(ITALIC, at, value, TEXT, 2);
  }
}

static void drawHeader(const char* title) {
  icon(BACK_ICON, TAB_ICON, 6, 7, pressed == RETURN ? ACCENT : TEXT);
  text(MEDIUM, TITLE.x, 11, title, TEXT);
}

// O número grande, com a unidade menor
static void drawBig(const char* s) {
  const int n = strlen(s), unit = n > 1 && s[n - 1] == '%' ? 1 : n > 2 && (uint8_t)s[n - 1] == 0xB0 ? 2 : 0;
  const int w = textWidth(BIG, s, n - unit), x = MIDDLE.x + (MIDDLE.w - w - textWidth(VALUE, s + n - unit)) / 2;
  const int y = MIDDLE.y + (MIDDLE.h - BIG.height) / 2;
  text(BIG, x, y, s, TEXT, n - unit);
  text(VALUE, x + w, unit == 1 ? y + BIG.height - VALUE.height : y, s + n - unit, TEXT);
}

static void drawTune() {
  drawHeader(texts[TEXT_TITLE]);
  for (const Rect& r : {DOWN, UP}) {
    const bool more = r.x == UP.x;
    card(r, pressed == (more ? MORE : LESS) ? ACCENT : CARD);
    const int16_t cx = r.x + r.w / 2, cy = r.y + r.h / 2;
    const uint16_t sign = state.allowed ? TEXT : FAINT;
    fill({(int16_t)(cx - 13), (int16_t)(cy - 2), 26, 4}, sign);
    if (more) fill({(int16_t)(cx - 2), (int16_t)(cy - 13), 4, 26}, sign);
  }
  if (pressed == USE) card(MIDDLE, CARD);
  const char* big = texts[TEXT_BIG];
  if (isNumber(big) && textWidth(BIG, big) <= MIDDLE.w + 20) drawBig(big);
  else textIn(MEDIUM, MIDDLE, big, TEXT, 3);
  const int n = filled(state.more);
  for (int i = 0; n >= 0 && i < SEGMENTS; i++)
    slant({(int16_t)(BAR.x + i * 40 / 3), BAR.y, 9, BAR.h}, i >= n ? OFF : i == n - 1 ? TEXT : ACCENT);
  textIn(SMALL, NOTE, texts[TEXT_NOTE], MUTED);
}

static void arrow(Rect r, bool down, bool on) {
  card(r, on && pressed == (down ? FORWARD : BACKWARD) ? ACCENT : on ? CARD : NAV);
  for (int i = 0; i < 12; i++)
    fill({(int16_t)(r.x + r.w / 2 - 1 - i), (int16_t)(r.y + r.h / 2 + (down ? 6 - i : i - 6)), (int16_t)(2 * i + 2), 1}, on ? TEXT : OFF);
}

static void drawList() {
  drawHeader("Perfis");
  const char* foot = texts[TEXT_FOOT];
  if (!texts[TEXT_ROW][0]) return textIn(SMALL, {20, 60, 280, 100}, foot, MUTED, 3);
  for (int i = 0; i < 3; i++) {
    const char* name = texts[TEXT_ROW + i];
    if (!name[0]) continue;
    const Rect& r = ROWS[i];
    const bool on = i == state.selected;
    card(r, pressed == ROW + i ? ACCENT : CARD);
    if (on) slant({(int16_t)(r.x + 12), (int16_t)(r.y + 13), 7, 20}, pressed == ROW + i ? TEXT : ACCENT);
    const int16_t left = on ? 32 : 14;
    textIn(MEDIUM, {(int16_t)(r.x + left), r.y, (int16_t)(r.w - left - 12), r.h}, name, state.allowed || on ? TEXT : MUTED, 1, true);
  }
  arrow(PREV, false, state.more & 1);
  arrow(NEXT, true, state.more & 2);
  const int16_t wide = textWidth(SMALL, foot), w = wide < FOOT.w ? wide : FOOT.w;  // encostado na direita
  textIn(SMALL, {(int16_t)(FOOT.x + FOOT.w - w), FOOT.y, w, FOOT.h}, foot, MUTED, 1, true);
}

static void drawAsk() {
  textIn(SMALL, {0, 12, SCREEN_W, 20}, "Usar este perfil?", MUTED);
  textIn(MEDIUM, ASKED, texts[TEXT_ASK], TEXT, 2);
  card(NO, pressed == CANCEL ? OFF : CARD);
  textIn(MEDIUM, NO, "Cancelar", TEXT);
  card(YES, !state.allowed ? NAV : pressed == USE ? OFF : ACCENT);
  textIn(MEDIUM, YES, "Usar", state.allowed ? TEXT : FAINT);
}

static void drawPage() {
  if (!pcHere) return picture(LOGO, (SCREEN_W - LOGO.w) / 2, (SCREEN_H - LOGO.h) / 2);
  if (onKeys()) {
    drawKeys();
  } else if (!appHere) {
    picture(LOGO, (SCREEN_W - LOGO.w) / 2, 66);
    textIn(SMALL, {0, 122, SCREEN_W, 20}, "Abra o OnTrack no PC", MUTED);
  } else {
    switch (state.page) {
      case PAGE_TUNES: drawTunes(); break;
      case PAGE_TUNE: drawTune(); break;
      case PAGE_LIST: drawList(); break;
      case PAGE_ASK: drawAsk(); break;
    }
  }
  drawTabs();
}

// ---------------------------------------------------------------- um pedaço por vez

bool screenPaint(Canvas& canvas, int size) {
  if (!dirtyCount) return false;
  const Rect& r = dirty[0];
  int rows = size / r.w;
  if (rows > r.h - doneRows) rows = r.h - doneRows;
  canvas.area = {r.x, (int16_t)(r.y + doneRows), r.w, (int16_t)rows};
  drawOn(canvas);
  fill(canvas.area, BACK);
  drawPage();
  doneRows += rows;
  if (doneRows >= r.h) {
    doneRows = 0;
    memmove(dirty, dirty + 1, --dirtyCount * sizeof(Rect));
  }
  return true;
}
