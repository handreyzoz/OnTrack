#include "receiver.h"

#include <stddef.h>
#include <string.h>

#include "flash.h"
#include "image.h"

static constexpr uint32_t CRC_AT = offsetof(ImageHeader, crc);
static constexpr uint32_t DATA_MAX = 56;

#ifndef RAM_END
#define RAM_END 0x20005000  // os 20 KB da Blue Pill; outra placa muda no platformio.ini
#endif

// O primeiro 1 KB tem o cabeçalho e só vai para a flash no fim, com o resto já conferido. Se o cabo soltar no meio,
// o que ficou não passa na conferência e o aro volta para cá.
static uint8_t first[ROM_PAGE] __attribute__((aligned(4)));
static uint32_t size = 0, next = 0;
static bool valid = false, checked = false;

static bool headerOk(const ImageHeader& h) {
  return h.magic == APP_MAGIC && h.size > ROM_PAGE && h.size <= APP_MAX && h.size % 4 == 0 &&
         h.stack > 0x20000000 && h.stack <= RAM_END &&
         (h.reset & 1) && h.reset > APP_START && h.reset < APP_START + h.size;
}

// start: o primeiro 1 KB, na memória ou na flash. O resto já está na flash.
static uint32_t imageCrc(const uint8_t* start, uint32_t total) {
  crcBegin();
  crcAdd(start, CRC_AT);
  crcAdd(start + CRC_AT + 4, ROM_PAGE - CRC_AT - 4);
  crcAdd(flashAt(APP_START + ROM_PAGE), total - ROM_PAGE);
  return crcEnd();
}

bool appValid() {
  ImageHeader h;
  memcpy(&h, flashAt(APP_START), sizeof(h));
  return headerOk(h) && imageCrc(flashAt(APP_START), h.size) == h.crc;
}

static bool validNow() {
  if (!checked) valid = appValid();
  checked = true;
  return valid;
}

static Status start(uint32_t total) {
  size = next = 0;
  if (total <= ROM_PAGE || total > APP_MAX || total % 4) return ST_SIZE;
  size = total;
  return ST_OK;
}

static Status store(uint32_t at, const uint8_t* data, uint32_t n) {
  if (!size || at != next) return ST_ORDER;  // a resposta diz qual é a próxima: o PC continua dali
  if (n == 0 || n > DATA_MAX || n % 4 || at + n > size) return ST_SIZE;
  if (at == 0) {
    // Confere o cabeçalho antes de apagar qualquer coisa: com o arquivo errado, o firmware antigo continua
    ImageHeader h;
    if (n < sizeof(h)) return ST_SIZE;
    memcpy(&h, data, sizeof(h));
    if (!headerOk(h) || h.size != size) {
      size = 0;
      return ST_IMAGE;
    }
  }
  while (n) {
    const uint32_t inPage = next % ROM_PAGE;
    uint32_t part = ROM_PAGE - inPage;
    if (part > n) part = n;
    if (next < ROM_PAGE) {
      memcpy(first + next, data, part);
    } else {
      checked = true;
      valid = false;
      if ((inPage == 0 && !flashErase(APP_START + next)) || !flashWrite(APP_START + next, data, part)) {
        size = 0;
        return ST_FLASH;
      }
    }
    next += part;
    data += part;
    n -= part;
  }
  return ST_OK;
}

static Status finish() {
  if (!size || next != size) return ST_ORDER;
  const uint32_t total = size;
  size = 0;
  ImageHeader h;
  memcpy(&h, first, sizeof(h));
  if (imageCrc(first, total) != h.crc) return ST_IMAGE;
  if (!flashErase(APP_START) || !flashWrite(APP_START, first, ROM_PAGE)) return ST_FLASH;
  checked = false;
  return validNow() ? ST_OK : ST_FLASH;
}

static uint32_t read32(const uint8_t* p) {
  uint32_t v;
  memcpy(&v, p, 4);
  return v;
}

void receive(const uint8_t* data, uint32_t len, Reply& reply) {
  const uint8_t command = len ? data[0] : 0;
  Status status = ST_COMMAND;
  if (command == CMD_INFO) status = ST_OK;
  else if (command == CMD_START && len >= 5) status = start(read32(data + 1));
  else if (command == CMD_DATA && len >= 6 && data[5] <= len - 6) status = store(read32(data + 1), data + 6, data[5]);
  else if (command == CMD_FINISH) status = finish();
  else if (command == CMD_RUN) status = validNow() ? ST_OK : ST_IMAGE;

  reply = {command, status, BOOT_VERSION, 0, next, size, APP_MAX, 0};
  if (command != CMD_DATA && validNow()) {
    ImageHeader h;
    memcpy(&h, flashAt(APP_START), sizeof(h));
    reply.valid = 1;
    reply.version = h.version;
  }
}

int receiveProgress() { return size ? (int)(next * 100 / size) : -1; }
