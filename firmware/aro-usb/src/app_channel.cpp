#include "app_channel.h"

#include <ArduinoJson.h>

#include "combos.h"
#include "config.h"
#include "inputs.h"
#include "leds.h"
#include "settings.h"
#include "update.h"
#include "usb_device.h"

static constexpr uint32_t STATE_PERIOD_MS = 5000;  // estado mesmo sem mudança
static constexpr uint32_t STALE_MS = 500;          // ninguém leu por esse tempo: o app está fechado

// ---------------------------------------------------------------- saída

static char out[512];
static uint16_t outLen = 0;
static uint32_t lastSent = 0;
static bool cutLine = false;  // o último pedaço enviado parou no meio de uma linha

// A mensagem entra inteira ou não entra
static void sendJson(const JsonDocument& doc) {
  const size_t need = measureJson(doc) + 1 + (cutLine && outLen == 0 ? 1 : 0);
  if (outLen + need > sizeof(out)) return;
  if (outLen == 0) {
    lastSent = millis();
    // Fecha a linha que ficou pela metade, para não grudar nesta
    if (cutLine) out[outLen++] = '\n';
  }
  outLen += serializeJson(doc, out + outLen, sizeof(out) - outLen);
  out[outLen++] = '\n';
}

static void flush(uint32_t now) {
  if (outLen == 0) return;
  if (usbAppReady()) {
    const uint8_t n = min<uint16_t>(outLen, APP_CHUNK);
    usbAppSend(out, n);
    cutLine = out[n - 1] != '\n';
    outLen -= n;
    memmove(out, out + n, outLen);
    lastSent = now;
  } else if (now - lastSent > STALE_MS) {
    outLen = 0;
  }
}

// ---------------------------------------------------------------- mensagens

static uint32_t currentButtons = 0;

static void sendInfo() {
  JsonDocument doc;
  JsonObject info = doc["info"].to<JsonObject>();
  info["fw"] = FW_VERSION;
  info["model"] = RIM_MODEL;
  info["name"] = DEVICE_NAME;
  info["buttons"] = TOTAL_BUTTONS;
  info["encoders"] = ENCODER_COUNT;
  info["leds"] = LED_COUNT;
  if (const uint32_t boot = updateBootVersion()) info["boot"] = boot;
  sendJson(doc);
}

static void sendConfig() {
  JsonDocument doc;
  JsonObject config = doc["config"].to<JsonObject>();
  for (size_t i = 0; i < SETTINGS_COUNT; i++) config[SETTINGS[i].key] = *SETTINGS[i].value;
  sendJson(doc);
}

static void sendState() {
  JsonDocument doc;
  JsonObject state = doc["state"].to<JsonObject>();
  state["btn"] = currentButtons;
  state["simhub"] = simHubActive();
  sendJson(doc);
}

static void sendWord(const char* key, const char* value) {
  JsonDocument doc;
  doc[key] = value;
  sendJson(doc);
}

static void handleMessage(const char* line) {
  JsonDocument doc;
  if (deserializeJson(doc, line) != DeserializationError::Ok || !doc.is<JsonObject>()) {
    sendWord("erro", "json");
    return;
  }
  bool known = false;

  if (doc["get"].is<const char*>()) {
    known = true;
    const char* what = doc["get"];
    if (!strcmp(what, "info")) sendInfo();
    else if (!strcmp(what, "config")) sendConfig();
    else if (!strcmp(what, "state")) sendState();
    else sendWord("erro", "get");
  }

  if (doc["set"].is<JsonObject>()) {
    known = true;
    // Ajuste desconhecido é ignorado; valor fora da faixa vai para o limite. O config de volta
    // mostra o que valeu.
    for (JsonPair kv : doc["set"].as<JsonObject>())
      if (kv.value().is<long>()) settingsSet(kv.key().c_str(), kv.value().as<long>());
    sendConfig();
  }

  if (doc["test"].is<const char*>()) {
    known = true;
    if (!strcmp(doc["test"], "leds")) {
      ledsTest(millis());
      sendWord("test", "ok");
    } else {
      sendWord("erro", "test");
    }
  }

  if (doc["update"].is<int>()) {  // reinicia no modo de atualização
    known = true;
    if (doc["update"].as<int>() == 1 && updateBootVersion()) {
      updateRequest(millis());
      sendWord("update", "ok");
    } else {
      sendWord("erro", "update");
    }
  }

  if (doc["game"].is<int>()) {  // repetido a cada 5 s, por isso não tem resposta
    known = true;
    ledsGame(doc["game"].as<int>() != 0, millis());
  }

  if (doc["hide"].is<JsonArray>()) {  // idem
    known = true;
    uint32_t combos[MAX_COMBOS];
    uint8_t count = 0;
    for (JsonVariant v : doc["hide"].as<JsonArray>())
      if (v.is<uint32_t>() && count < MAX_COMBOS) combos[count++] = v.as<uint32_t>();
    combosSet(combos, count, millis());
  }

  if (!known) sendWord("erro", "desconhecido");
}

// ---------------------------------------------------------------- entrada

// Junta o texto até o fim da linha. Linha maior que o buffer é descartada inteira.
static char lineBuf[256];
static uint16_t lineLen = 0;
static bool lineOverflow = false;

void appReceive(const uint8_t* data, uint16_t len) {
  if (len < 2) return;
  const uint16_t n = min<uint16_t>(data[0], len - 1);
  for (uint16_t i = 1; i <= n; i++) {
    const char c = data[i];
    if (c != '\n' && c != '\r') {
      if (lineLen < sizeof(lineBuf) - 1) lineBuf[lineLen++] = c;
      else lineOverflow = true;
      continue;
    }
    lineBuf[lineLen] = 0;
    if (lineOverflow) sendWord("erro", "json");
    else if (lineLen > 0) handleMessage(lineBuf);
    lineLen = 0;
    lineOverflow = false;
  }
}

void appLoop(uint32_t now, uint32_t buttons) {
  static uint32_t sentButtons = 0, sentAt = 0;
  static bool sentSimHub = false;
  currentButtons = buttons;

  // Espera a fila esvaziar: com o USB ocupado, sai só o estado mais novo
  const bool changed = buttons != sentButtons || simHubActive() != sentSimHub;
  if (outLen == 0 && usbMounted() && (changed || now - sentAt > STATE_PERIOD_MS)) {
    sentButtons = buttons;
    sentSimHub = simHubActive();
    sentAt = now;
    sendState();
  }
  flush(now);
}
