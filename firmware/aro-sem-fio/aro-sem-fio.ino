/*
  OnTrack · Aro sem fio
  Firmware do volante (aro) sem fio com ESP32-WROOM-32.

  Para os jogos, o aro é um controle Bluetooth (BLE HID): até 32 botões e 2 eixos de embreagem.
  Para o OnTrack, ele tem um serviço Bluetooth próprio, separado de tudo do OpenFFBoard,
  que troca uma mensagem JSON por linha:

      app -> aro    {"get":"info"}     {"set":{"bite":45}}     {"cal":"start"}
      aro -> app    {"info":{...}}     {"config":{...}}        {"state":{"btn":5,...}}

  As mesmas mensagens passam pela USB (Monitor Serial a 115200, com "Nova linha").
  O contrato completo está em PROTOCOLO.md.

  Ligações em config.h. Precisa das bibliotecas NimBLE-Arduino 2.x e ArduinoJson 7.
*/

#include <Arduino.h>
#include <ArduinoJson.h>
#include <NimBLEDevice.h>
#include <NimBLEHIDDevice.h>
#include <Preferences.h>
#include <driver/rtc_io.h>
#include <esp_sleep.h>

#include "config.h"

#define FW_VERSION "1.0.0"

// Serviço do OnTrack. O app acha o aro por este UUID (PROTOCOLO.md).
#define SERVICE_UUID "0a900001-8982-49cf-a849-7882e58ae2f4"
#define RX_UUID "0a900002-8982-49cf-a849-7882e58ae2f4"  // o app escreve aqui
#define TX_UUID "0a900003-8982-49cf-a849-7882e58ae2f4"  // o aro responde aqui

// Identidade do controle no Windows. Os jogos guardam o mapeamento dos botões por ela:
// não mude depois de configurar os jogos.
#define HID_VID 0xE502
#define HID_PID 0xA1A0
#define HID_VERSION 0x0100

// De onde veio o comando e para onde vai a resposta. Fica aqui em cima porque a IDE do Arduino
// declara as funções do sketch logo no começo do arquivo.
enum Channel { CH_SERIAL, CH_BLE };

template <typename T, size_t N>
constexpr size_t countOf(const T (&)[N]) { return N; }

static_assert(countOf(DIRECT_PINS) + countOf(MATRIX_ROW_PINS) * countOf(MATRIX_COL_PINS) +
                      2 * countOf(ENCODER_PINS) <= 32,
              "No máximo 32 botões: diretos + linhas x colunas + 2 por encoder");

constexpr uint32_t DEBOUNCE_MS = 5;
constexpr uint32_t CLUTCH_READ_MS = 5;
constexpr uint32_t CLUTCH_REPORT_MS = 10;    // no máximo 100 relatórios de eixo por segundo
constexpr uint32_t CLUTCH_STREAM_MS = 50;    // e 20 por segundo para o OnTrack
constexpr uint32_t BATTERY_READ_MS = 2000;
constexpr uint32_t STATE_PERIOD_MS = 5000;    // estado ao vivo mesmo sem mudança (bateria)
constexpr uint32_t SAVE_DELAY_MS = 1500;      // ajustes vão para a memória um pouco depois da última mudança
constexpr int LOW_BATTERY_MV = 3300;          // abaixo disso por 30 s, dorme para proteger a bateria

// ---------------------------------------------------------------- ajustes (gravados no aro)

struct Setting {
  const char* name;
  int32_t* value;
  int32_t min, max, def;
};

static int32_t sClutchMode = 0;  // 0 desligada, 1 separadas, 2 juntas, 3 ponto de patinação
static int32_t sBite = 40;       // % da borboleta direita no modo ponto de patinação
static int32_t sDeadzone = 3;    // % nas duas pontas de cada borboleta
static int32_t sEncMs = 50;      // ms de cada toque de encoder
static int32_t sSleepMin = 10;   // minutos sem uso até dormir; 0 = nunca

// Os nomes são as chaves do JSON de config (PROTOCOLO.md)
static Setting SETTINGS[] = {
    {"clutchmode", &sClutchMode, 0, 3, 0},
    {"bite", &sBite, 0, 100, 40},
    {"deadzone", &sDeadzone, 0, 20, 3},
    {"encms", &sEncMs, 10, 200, 50},
    {"sleep", &sSleepMin, 0, 60, 10},
};

// Calibração das borboletas: leitura solta e leitura puxada até o fim (0 a 4095)
static int16_t calRest[2] = {0, 0};
static int16_t calFull[2] = {4095, 4095};

static Preferences prefs;
static bool settingsDirty = false;
static uint32_t settingsChangedAt = 0;

static void loadSettings() {
  prefs.begin("aro", true);
  for (Setting& s : SETTINGS) *s.value = constrain(prefs.getInt(s.name, s.def), s.min, s.max);
  calRest[0] = prefs.getShort("lrest", 0);
  calFull[0] = prefs.getShort("lfull", 4095);
  calRest[1] = prefs.getShort("rrest", 0);
  calFull[1] = prefs.getShort("rfull", 4095);
  prefs.end();
}

static void saveSettings() {
  prefs.begin("aro", false);
  for (Setting& s : SETTINGS) prefs.putInt(s.name, *s.value);
  prefs.putShort("lrest", calRest[0]);
  prefs.putShort("lfull", calFull[0]);
  prefs.putShort("rrest", calRest[1]);
  prefs.putShort("rfull", calFull[1]);
  prefs.end();
  settingsDirty = false;
}

static void markDirty() {
  settingsDirty = true;
  settingsChangedAt = millis();
}

// ---------------------------------------------------------------- botões

static int8_t direct[countOf(DIRECT_PINS)];
static int8_t rows[countOf(MATRIX_ROW_PINS)];
static int8_t cols[countOf(MATRIX_COL_PINS)];
static int8_t encPins[countOf(ENCODER_PINS)][2];
static uint8_t numDirect = 0, numRows = 0, numCols = 0, numEncoders = 0;
static uint8_t firstMatrix = 0, firstEncoder = 0, numButtons = 0;

static uint32_t stableBits = 0;      // botões físicos já sem trepidação
static uint32_t currentButtons = 0;  // o que vai para o jogo: botões físicos + toques dos encoders
static uint32_t lockUntil[32];   // cada botão ignora a trepidação por DEBOUNCE_MS depois de mudar

struct Encoder {
  uint8_t state;
  int8_t steps;
};
static Encoder encoders[countOf(ENCODER_PINS)];

// Cada clique de encoder vira um toque de sEncMs num botão, com o mesmo tempo solto entre toques
struct Pulse {
  uint8_t queued;
  bool on;
  uint32_t until;
};
static Pulse pulses[2 * countOf(ENCODER_PINS)];

static void setupInputs() {
  for (int8_t p : DIRECT_PINS) {
    if (p < 0) continue;
    pinMode(p, INPUT_PULLUP);
    direct[numDirect++] = p;
  }
  bool matrix = true;
  for (int8_t p : MATRIX_ROW_PINS) matrix &= p >= 0;
  for (int8_t p : MATRIX_COL_PINS) matrix &= p >= 0;
  if (matrix) {
    for (int8_t p : MATRIX_ROW_PINS) {
      pinMode(p, INPUT);  // linha solta; só a linha lida vai a GND
      rows[numRows++] = p;
    }
    for (int8_t p : MATRIX_COL_PINS) {
      pinMode(p, INPUT_PULLUP);
      cols[numCols++] = p;
    }
  }
  for (auto& e : ENCODER_PINS) {
    if (e[0] < 0 || e[1] < 0) continue;
    pinMode(e[0], INPUT_PULLUP);
    pinMode(e[1], INPUT_PULLUP);
    encPins[numEncoders][0] = e[0];
    encPins[numEncoders][1] = e[1];
    numEncoders++;
  }
  firstMatrix = numDirect;
  firstEncoder = firstMatrix + numRows * numCols;
  numButtons = firstEncoder + 2 * numEncoders;
}

static uint32_t readSwitches() {
  uint32_t bits = 0;
  for (uint8_t i = 0; i < numDirect; i++)
    if (digitalRead(direct[i]) == LOW) bits |= 1UL << i;
  for (uint8_t r = 0; r < numRows; r++) {
    pinMode(rows[r], OUTPUT);
    digitalWrite(rows[r], LOW);
    delayMicroseconds(5);
    for (uint8_t c = 0; c < numCols; c++)
      if (digitalRead(cols[c]) == LOW) bits |= 1UL << (firstMatrix + r * numCols + c);
    pinMode(rows[r], INPUT);
  }
  return bits;
}

// Aceita a mudança na hora (sem atraso nas trocas de marcha) e ignora a trepidação depois dela
static bool debounce(uint32_t raw, uint32_t now) {
  uint32_t diff = raw ^ stableBits;
  bool changed = false;
  while (diff) {
    uint8_t i = __builtin_ctz(diff);
    diff &= diff - 1;
    if ((int32_t)(now - lockUntil[i]) >= 0) {
      stableBits ^= 1UL << i;
      lockUntil[i] = now + DEBOUNCE_MS;
      changed = true;
    }
  }
  return changed;
}

static bool pollEncoders() {
  // Tabela de quadratura: estado anterior (2 bits) + atual (2 bits) -> -1, 0 ou +1
  static const int8_t QDEC[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  bool moved = false;
  for (uint8_t i = 0; i < numEncoders; i++) {
    Encoder& e = encoders[i];
    uint8_t ab = (digitalRead(encPins[i][0]) << 1) | digitalRead(encPins[i][1]);
    e.state = ((e.state << 2) | ab) & 0x0F;
    e.steps += QDEC[e.state];
    // Conta o clique só quando o encoder assenta no ponto de repouso: trepidação no meio não vale
    bool detent = ENCODER_STEPS_PER_DETENT >= 4 ? ab == 0b11 : (ab == 0b11 || ab == 0b00);
    if (!detent) continue;
    const int8_t half = ENCODER_STEPS_PER_DETENT / 2;
    if (e.steps >= half || e.steps <= -half) {
      Pulse& p = pulses[2 * i + (e.steps > 0 ? 0 : 1)];
      if (p.queued < 10) p.queued++;
      moved = true;
    }
    e.steps = 0;
  }
  return moved;
}

static uint32_t pulseBits(uint32_t now) {
  uint32_t bits = 0;
  for (uint8_t k = 0; k < 2 * numEncoders; k++) {
    Pulse& p = pulses[k];
    if ((int32_t)(now - p.until) >= 0) {
      if (p.on) {
        p.on = false;
        p.until = now + sEncMs;
      } else if (p.queued) {
        p.queued--;
        p.on = true;
        p.until = now + sEncMs;
      }
    }
    if (p.on) bits |= 1UL << (firstEncoder + k);
  }
  return bits;
}

// ---------------------------------------------------------------- borboletas de embreagem

static const int8_t CLUTCH_PINS[2] = {CLUTCH_LEFT_PIN, CLUTCH_RIGHT_PIN};
static float clutchRaw[2] = {0, 0};
static int clutchPermille[2] = {0, 0};  // depois da calibração e da zona morta, 0 a 1000
static int axisPermille[2] = {0, 0};    // o que vai para o jogo (eixos Rx e Ry)
static bool calibrating = false;
static int16_t calMin[2], calMax[2];

static int toPermille(float raw, int rest, int full) {
  if (rest == full) return 0;
  long v = lroundf((raw - rest) * 1000.0f / (full - rest));  // funciona nos dois sentidos de montagem
  v = constrain(v, 0L, 1000L);
  long dz = sDeadzone * 10;
  if (dz > 0) v = constrain((v - dz) * 1000L / (1000L - 2 * dz), 0L, 1000L);
  return v;
}

static void readClutch() {
  for (uint8_t i = 0; i < 2; i++) {
    if (CLUTCH_PINS[i] < 0) continue;
    clutchRaw[i] += (analogRead(CLUTCH_PINS[i]) - clutchRaw[i]) * 0.3f;  // filtro leve contra ruído
    if (calibrating) {
      int16_t r = lroundf(clutchRaw[i]);
      calMin[i] = min(calMin[i], r);
      calMax[i] = max(calMax[i], r);
    }
    clutchPermille[i] = toPermille(clutchRaw[i], calRest[i], calFull[i]);
  }
  int l = clutchPermille[0], r = clutchPermille[1];
  switch (sClutchMode) {
    case 1:  // separadas: cada borboleta no seu eixo
      axisPermille[0] = l;
      axisPermille[1] = r;
      break;
    case 2:  // juntas: a mais puxada vale, num eixo só
      axisPermille[0] = max(l, r);
      axisPermille[1] = 0;
      break;
    case 3:  // ponto de patinação: a esquerda vai até o fim, a direita para no ponto
      axisPermille[0] = max(l, (int)(r * sBite / 100));
      axisPermille[1] = 0;
      break;
    default:
      axisPermille[0] = axisPermille[1] = 0;
  }
}

static void startCalibration() {
  calibrating = true;
  for (uint8_t i = 0; i < 2; i++) {
    calMin[i] = 4095;
    calMax[i] = 0;
  }
}

// Conclui com as borboletas soltas: a leitura de agora é o repouso, a outra ponta é o fim
static bool finishCalibration() {
  calibrating = false;
  for (uint8_t i = 0; i < 2; i++)
    if (CLUTCH_PINS[i] >= 0 && calMax[i] - calMin[i] < 300) return false;  // não foi puxada até o fim
  for (uint8_t i = 0; i < 2; i++) {
    if (CLUTCH_PINS[i] < 0) continue;
    bool restIsLow = clutchRaw[i] - calMin[i] < calMax[i] - clutchRaw[i];
    calRest[i] = restIsLow ? calMin[i] : calMax[i];
    calFull[i] = restIsLow ? calMax[i] : calMin[i];
  }
  saveSettings();
  return true;
}

// ---------------------------------------------------------------- bateria

static int batteryMv = 0;
static int batteryPct = -1;  // -1 = sem medição
static uint32_t lowBatterySince = 0;

static int percentFromMv(int mv) {
  // Descarga típica de uma célula de lítio (1S)
  static const int16_t CURVE[][2] = {{3300, 0},  {3500, 5},  {3600, 12}, {3650, 20},
                                     {3700, 30}, {3750, 40}, {3800, 50}, {3900, 65},
                                     {4000, 80}, {4100, 90}, {4200, 100}};
  const size_t n = countOf(CURVE);
  if (mv <= CURVE[0][0]) return 0;
  if (mv >= CURVE[n - 1][0]) return 100;
  for (size_t i = 1; i < n; i++)
    if (mv < CURVE[i][0])
      return CURVE[i - 1][1] + (mv - CURVE[i - 1][0]) * (CURVE[i][1] - CURVE[i - 1][1]) / (CURVE[i][0] - CURVE[i - 1][0]);
  return 100;
}

// ---------------------------------------------------------------- Bluetooth

// Controle de jogo: relatório 1 com 32 botões e 2 eixos (Rx e Ry) de 0 a 32767
static const uint8_t REPORT_MAP[] = {
    0x05, 0x01,              // Usage Page (Generic Desktop)
    0x09, 0x05,              // Usage (Game Pad)
    0xA1, 0x01,              // Collection (Application)
    0x85, 0x01,              //   Report ID (1)
    0x05, 0x09,              //   Usage Page (Button)
    0x19, 0x01,              //   Usage Minimum (1)
    0x29, 0x20,              //   Usage Maximum (32)
    0x15, 0x00,              //   Logical Minimum (0)
    0x25, 0x01,              //   Logical Maximum (1)
    0x75, 0x01,              //   Report Size (1)
    0x95, 0x20,              //   Report Count (32)
    0x81, 0x02,              //   Input (Data, Variable, Absolute)
    0x05, 0x01,              //   Usage Page (Generic Desktop)
    0x09, 0x33,              //   Usage (Rx)
    0x09, 0x34,              //   Usage (Ry)
    0x16, 0x00, 0x00,        //   Logical Minimum (0)
    0x26, 0xFF, 0x7F,        //   Logical Maximum (32767)
    0x75, 0x10,              //   Report Size (16)
    0x95, 0x02,              //   Report Count (2)
    0x81, 0x02,              //   Input (Data, Variable, Absolute)
    0xC0,                    // End Collection
};

static NimBLEServer* server = nullptr;
static NimBLEHIDDevice* hid = nullptr;
static NimBLECharacteristic* inputReport = nullptr;
static NimBLECharacteristic* txChr = nullptr;
static QueueHandle_t bleRx = nullptr;

static volatile uint16_t appConn = BLE_HS_CONN_HANDLE_NONE;  // conexão em que o OnTrack assinou o TX
static volatile uint16_t appMtu = 23;
static volatile bool newConnection = false;
static volatile bool appSubscribed = false;  // o app acabou de assinar: manda o estado na hora

// Estado ao vivo ligado: pelo Bluetooth, enquanto o app assina o TX; pela USB, com {"live":true}
static volatile bool liveBle = false;
static bool liveSerial = false;

class ServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* s, NimBLEConnInfo& info) override {
    // Intervalo curto (7,5 a 15 ms): menos atraso entre apertar e o jogo ver
    s->updateConnParams(info.getConnHandle(), 6, 12, 0, 200);
    newConnection = true;
    // Continua anunciando, para o OnTrack achar o aro mesmo com o Windows já conectado nele
    NimBLEDevice::startAdvertising();
  }
  void onDisconnect(NimBLEServer* s, NimBLEConnInfo& info, int reason) override {
    if (info.getConnHandle() == appConn) {
      appConn = BLE_HS_CONN_HANDLE_NONE;
      liveBle = false;
    }
  }
  void onMTUChange(uint16_t mtu, NimBLEConnInfo& info) override {
    if (info.getConnHandle() == appConn) appMtu = mtu;
  }
};

class TxCallbacks : public NimBLECharacteristicCallbacks {
  void onSubscribe(NimBLECharacteristic* c, NimBLEConnInfo& info, uint16_t subValue) override {
    if (subValue & 1) {
      appConn = info.getConnHandle();
      appMtu = info.getMTU();
      liveBle = true;
      appSubscribed = true;
    } else if (info.getConnHandle() == appConn) {
      appConn = BLE_HS_CONN_HANDLE_NONE;
      liveBle = false;
    }
  }
};

class RxCallbacks : public NimBLECharacteristicCallbacks {
  // Roda na tarefa do Bluetooth: só enfileira; o loop() interpreta
  void onWrite(NimBLECharacteristic* c, NimBLEConnInfo& info) override {
    NimBLEAttValue v = c->getValue();
    for (size_t i = 0; i < v.size(); i++) xQueueSend(bleRx, &v.data()[i], 0);
  }
};

static ServerCallbacks serverCallbacks;
static TxCallbacks txCallbacks;
static RxCallbacks rxCallbacks;

static void setupBle() {
  NimBLEDevice::init(DEVICE_NAME);
  NimBLEDevice::setSecurityAuth(true, false, true);  // pareia e lembra, sem senha
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_NO_INPUT_OUTPUT);
  NimBLEDevice::setMTU(185);

  server = NimBLEDevice::createServer();
  server->setCallbacks(&serverCallbacks, false);
  server->advertiseOnDisconnect(true);

  hid = new NimBLEHIDDevice(server);
  hid->setManufacturer("OnTrack");
  hid->setPnp(0x02, HID_VID, HID_PID, HID_VERSION);
  hid->setHidInfo(0x00, 0x01);
  hid->setReportMap((uint8_t*)REPORT_MAP, sizeof(REPORT_MAP));
  inputReport = hid->getInputReport(1);
  hid->setBatteryLevel(100);

  NimBLEService* svc = server->createService(SERVICE_UUID);
  NimBLECharacteristic* rx = svc->createCharacteristic(RX_UUID, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR);
  rx->setCallbacks(&rxCallbacks);
  txChr = svc->createCharacteristic(TX_UUID, NIMBLE_PROPERTY::NOTIFY);
  txChr->setCallbacks(&txCallbacks);
  server->start();

  // Anúncio: aparência de controle, serviço HID e o serviço do OnTrack; o nome vai na resposta ao scan
  NimBLEAdvertisementData adv;
  adv.setFlags(BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP);
  adv.setAppearance(HID_GAMEPAD);
  adv.setCompleteServices16({NimBLEUUID((uint16_t)0x1812)});
  adv.setCompleteServices(NimBLEUUID(SERVICE_UUID));
  NimBLEAdvertisementData scan;
  scan.setName(DEVICE_NAME);
  NimBLEAdvertising* advertising = NimBLEDevice::getAdvertising();
  advertising->setAdvertisementData(adv);
  advertising->setScanResponseData(scan);
  advertising->setMinInterval(160);  // 100 ms (unidades de 0,625 ms)
  advertising->setMaxInterval(320);  // 200 ms
  advertising->start();
}

// ---------------------------------------------------------------- relatório para o jogo

static uint8_t lastReport[8];
static uint32_t lastAxisReport = 0;

static void sendReport(uint32_t buttons, uint32_t now, bool force) {
  uint8_t rep[8];
  int16_t rx = axisPermille[0] * 32767L / 1000, ry = axisPermille[1] * 32767L / 1000;
  memcpy(rep, &buttons, 4);  // o ESP32 é little-endian, como o HID
  memcpy(rep + 4, &rx, 2);
  memcpy(rep + 6, &ry, 2);
  bool buttonsChanged = memcmp(rep, lastReport, 4) != 0;
  bool axesChanged = memcmp(rep + 4, lastReport + 4, 4) != 0;
  if (!force && !buttonsChanged && !(axesChanged && now - lastAxisReport >= CLUTCH_REPORT_MS)) return;
  memcpy(lastReport, rep, sizeof(rep));
  if (axesChanged) lastAxisReport = now;
  inputReport->setValue(rep, sizeof(rep));
  inputReport->notify();
}

// ---------------------------------------------------------------- conversa com o app (PROTOCOLO.md)

static String outBle;  // mensagens juntas: menos notificações, e nada se perde num pico

static void sendLine(Channel ch, const String& line) {
  if (ch == CH_SERIAL) Serial.print(line);
  else if (appConn != BLE_HS_CONN_HANDLE_NONE && outBle.length() < 2048) outBle += line;
}

static void sendJson(Channel ch, const JsonDocument& doc) {
  String line;
  serializeJson(doc, line);
  line += '\n';
  sendLine(ch, line);
}

static void flushBle() {
  uint16_t conn = appConn;
  if (conn == BLE_HS_CONN_HANDLE_NONE) {
    outBle = "";
    return;
  }
  size_t chunk = appMtu > 23 ? appMtu - 3 : 20;
  size_t sent = 0;
  while (sent < outBle.length()) {
    size_t n = min(chunk, outBle.length() - sent);
    if (!txChr->notify((const uint8_t*)outBle.c_str() + sent, n, conn)) break;  // fila cheia: tenta no próximo loop
    sent += n;
  }
  outBle.remove(0, sent);
}

static bool isLive(Channel ch) { return ch == CH_SERIAL ? liveSerial : liveBle; }

static uint8_t clutchCount() {
  uint8_t n = 0;
  for (int8_t p : CLUTCH_PINS) n += p >= 0;
  return n;
}

static void sendInfo(Channel ch) {
  JsonDocument doc;
  JsonObject info = doc["info"].to<JsonObject>();
  info["fw"] = FW_VERSION;
  info["model"] = RIM_MODEL;
  info["name"] = DEVICE_NAME;
  info["buttons"] = numButtons;
  info["clutch"] = clutchCount();
  sendJson(ch, doc);
}

static void sendConfig(Channel ch) {
  JsonDocument doc;
  JsonObject config = doc["config"].to<JsonObject>();
  for (Setting& s : SETTINGS) config[s.name] = *s.value;
  sendJson(ch, doc);
}

static void sendState(Channel ch) {
  JsonDocument doc;
  JsonObject state = doc["state"].to<JsonObject>();
  state["btn"] = currentButtons;
  JsonArray clutch = state["clutch"].to<JsonArray>();
  clutch.add(clutchPermille[0]);
  clutch.add(clutchPermille[1]);
  JsonArray axes = state["axes"].to<JsonArray>();
  axes.add(axisPermille[0]);
  axes.add(axisPermille[1]);
  state["bat"] = batteryPct;
  state["mv"] = batteryMv;
  sendJson(ch, doc);
}

// {"cal":"ok"}, {"erro":"json"}, {"aviso":"dormindo"}...
static void sendWord(Channel ch, const char* key, const char* value) {
  JsonDocument doc;
  doc[key] = value;
  sendJson(ch, doc);
}

static Setting* findSetting(const char* name) {
  for (Setting& s : SETTINGS)
    if (strcmp(s.name, name) == 0) return &s;
  return nullptr;
}

static void handleMessage(Channel ch, const char* line) {
  JsonDocument doc;
  if (deserializeJson(doc, line) != DeserializationError::Ok || !doc.is<JsonObject>()) {
    sendWord(ch, "erro", "json");
    return;
  }
  bool known = false;

  if (doc["get"].is<const char*>()) {
    known = true;
    const char* what = doc["get"];
    if (!strcmp(what, "info")) sendInfo(ch);
    else if (!strcmp(what, "config")) sendConfig(ch);
    else if (!strcmp(what, "state")) sendState(ch);
    else sendWord(ch, "erro", "get");
  }

  if (doc["set"].is<JsonObject>()) {
    known = true;
    // Ajuste desconhecido é ignorado; valor fora da faixa vai para o limite. O config de volta
    // mostra o que valeu.
    for (JsonPair kv : doc["set"].as<JsonObject>()) {
      Setting* s = findSetting(kv.key().c_str());
      if (!s || !kv.value().is<long>()) continue;
      long v = kv.value().as<long>();
      *s->value = constrain(v, (long)s->min, (long)s->max);
      markDirty();
    }
    sendConfig(ch);
  }

  if (doc["cal"].is<const char*>()) {
    known = true;
    const char* step = doc["cal"];
    if (!strcmp(step, "start")) {
      startCalibration();
      sendWord(ch, "cal", "ok");
    } else if (!strcmp(step, "done")) {
      sendWord(ch, "cal", calibrating && finishCalibration() ? "ok" : "erro");
    } else if (!strcmp(step, "cancel")) {
      calibrating = false;
      sendWord(ch, "cal", "ok");
    } else {
      sendWord(ch, "cal", "erro");
    }
  }

  if (doc["live"].is<bool>()) {
    known = true;
    bool on = doc["live"];
    if (ch == CH_SERIAL) liveSerial = on;
    else liveBle = on;
    if (on) sendState(ch);
  }

  if (!known) sendWord(ch, "erro", "desconhecido");
}

// Junta os bytes até o fim da linha. Linha maior que o buffer é descartada inteira.
struct LineBuffer {
  char buf[256];
  uint16_t len = 0;
  bool overflow = false;
  bool feed(char c) {  // true quando buf tem uma linha completa
    if (c == '\n' || c == '\r') {
      bool ready = len > 0 && !overflow;
      buf[len] = 0;
      len = 0;
      overflow = false;
      return ready;
    }
    if (len < sizeof(buf) - 1) buf[len++] = c;
    else overflow = true;
    return false;
  }
};

static LineBuffer serialLine, bleLine;

// ---------------------------------------------------------------- energia

static uint32_t lastActivity = 0;

static void goToSleep() {
  // Avisa antes de sumir: o app mostra "o aro dormiu" em vez de "a conexão caiu"
  sendWord(CH_SERIAL, "aviso", "dormindo");
  if (liveBle) sendWord(CH_BLE, "aviso", "dormindo");
  flushBle();
  if (settingsDirty) saveSettings();
  if (LED_PIN >= 0) digitalWrite(LED_PIN, !LED_ON_LEVEL);
  delay(100);
  for (uint16_t h : server->getPeerDevices()) server->disconnect(h);  // o Windows fica sabendo na hora
  delay(200);
  if (WAKE_PIN >= 0) {
    esp_sleep_enable_ext0_wakeup((gpio_num_t)WAKE_PIN, 0);
    rtc_gpio_pullup_en((gpio_num_t)WAKE_PIN);
    rtc_gpio_pulldown_dis((gpio_num_t)WAKE_PIN);
  }
  Serial.flush();
  esp_deep_sleep_start();
}

static void updateLed(uint32_t now) {
  if (LED_PIN < 0) return;
  bool on;
  uint32_t t = now % 1000;
  if (calibrating) on = (now / 100) % 2;
  else if (batteryPct >= 0 && batteryPct < 10) on = t < 100 || (t >= 200 && t < 300);
  else if (server->getConnectedCount() > 0) on = true;
  else on = t < 100;
  digitalWrite(LED_PIN, on ? LED_ON_LEVEL : !LED_ON_LEVEL);
}

// Segurar os botões 1 e 2 ao ligar apaga os pareamentos (para parear com outro PC)
static void checkForgetPairings() {
  if (numDirect < 2) return;
  uint32_t start = millis();
  while (digitalRead(direct[0]) == LOW && digitalRead(direct[1]) == LOW) {
    if (millis() - start > 2000) {
      NimBLEDevice::deleteAllBonds();
      // Depois disso, remova o aro do Bluetooth do Windows e pareie de novo
      sendWord(CH_SERIAL, "aviso", "pareamentos apagados");
      for (int i = 0; i < 20 && LED_PIN >= 0; i++) {
        digitalWrite(LED_PIN, i % 2 ? LED_ON_LEVEL : !LED_ON_LEVEL);
        delay(50);
      }
      return;
    }
    delay(10);
  }
}

// ---------------------------------------------------------------- setup e loop

void setup() {
  setCpuFrequencyMhz(80);  // sobra para ler os botões e gasta bem menos bateria
  Serial.begin(115200);
  if (LED_PIN >= 0) pinMode(LED_PIN, OUTPUT);
  bleRx = xQueueCreate(512, sizeof(char));
  loadSettings();
  setupInputs();
  setupBle();
  checkForgetPairings();
  for (uint8_t i = 0; i < 2; i++)
    if (CLUTCH_PINS[i] >= 0) clutchRaw[i] = analogRead(CLUTCH_PINS[i]);
  lastActivity = millis();
  sendInfo(CH_SERIAL);  // no Monitor Serial: mostra que o firmware subiu e quantos botões achou
}

void loop() {
  static uint32_t lastClutchRead = 0, lastBattery = 0, lastStreamedButtons = 0, lastClutchStream = 0,
                  lastState = 0, connectedAt = 0;
  static int lastStreamedClutch[4];
  uint32_t now = millis();

  // mensagens do app
  while (Serial.available())
    if (serialLine.feed(Serial.read())) {
      lastActivity = now;
      handleMessage(CH_SERIAL, serialLine.buf);
    }
  char c;
  while (xQueueReceive(bleRx, &c, 0) == pdTRUE)
    if (bleLine.feed(c)) {
      lastActivity = now;
      handleMessage(CH_BLE, bleLine.buf);
    }

  // botões
  if (debounce(readSwitches(), now)) lastActivity = now;
  if (pollEncoders()) lastActivity = now;
  uint32_t buttons = currentButtons = stableBits | pulseBits(now);

  // borboletas
  if (now - lastClutchRead >= CLUTCH_READ_MS) {
    lastClutchRead = now;
    int before = axisPermille[0] + axisPermille[1];
    readClutch();
    if (abs(axisPermille[0] + axisPermille[1] - before) > 30) lastActivity = now;
  }

  // bateria
  if (BATTERY_PIN >= 0 && (lastBattery == 0 || now - lastBattery >= BATTERY_READ_MS)) {
    lastBattery = now;
    uint32_t sum = 0;
    for (int i = 0; i < 8; i++) sum += analogReadMilliVolts(BATTERY_PIN);
    int mv = sum / 8 * BATTERY_DIVIDER;
    batteryMv = batteryMv ? (batteryMv * 3 + mv) / 4 : mv;
    int pct = percentFromMv(batteryMv);
    if (pct != batteryPct) {
      batteryPct = pct;
      hid->setBatteryLevel(pct, true);  // o Windows mostra em Configurações > Bluetooth
    }
    // Abaixo de 2,5 V não há bateria no divisor (só USB): não é bateria fraca
    bool low = batteryMv > 2500 && batteryMv < LOW_BATTERY_MV;
    if (!low) lowBatterySince = 0;
    else if (!lowBatterySince) lowBatterySince = now;
    else if (now - lowBatterySince > 30000) goToSleep();
  }

  // relatório para o jogo; numa conexão nova, manda o estado atual depois que o Windows assinar
  if (newConnection) {
    newConnection = false;
    connectedAt = now ? now : 1;
  }
  bool force = connectedAt && now - connectedAt > 1000;
  if (force) connectedAt = 0;
  sendReport(buttons, now, force);

  // estado ao vivo para o app: botões na hora, borboletas até 20 vezes por segundo
  // (só se estiverem em uso: pino solto oscila) e, sem mudança nenhuma, a cada 5 s pela bateria
  bool clutchMoved = false;
  if (clutchCount() && (sClutchMode != 0 || calibrating) && now - lastClutchStream >= CLUTCH_STREAM_MS) {
    int cur[4] = {clutchPermille[0], clutchPermille[1], axisPermille[0], axisPermille[1]};
    for (int i = 0; i < 4; i++) {
      // ruído pequeno não conta, mas chegar a 0% ou 100% sempre conta
      bool atEnd = (cur[i] == 0 || cur[i] == 1000) && cur[i] != lastStreamedClutch[i];
      clutchMoved |= atEnd || abs(cur[i] - lastStreamedClutch[i]) >= 5;
    }
    if (clutchMoved) {
      memcpy(lastStreamedClutch, cur, sizeof(cur));
      lastClutchStream = now;
    }
  }
  bool subscribed = appSubscribed;
  if (subscribed) appSubscribed = false;
  if (buttons != lastStreamedButtons || clutchMoved || subscribed || now - lastState >= STATE_PERIOD_MS) {
    for (Channel ch : {CH_SERIAL, CH_BLE})
      if (isLive(ch)) sendState(ch);
    lastStreamedButtons = buttons;
    lastState = now;
  }
  flushBle();

  // ajustes e energia
  if (settingsDirty && now - settingsChangedAt > SAVE_DELAY_MS) saveSettings();
  updateLed(now);
  if (sSleepMin > 0 && now - lastActivity > (uint32_t)sSleepMin * 60000UL) goToSleep();

  delay(1);  // ~1000 leituras por segundo
}
