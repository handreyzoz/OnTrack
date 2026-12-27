#include "flash.h"

#include <stm32f4xx.h>

#include "sectors.h"

const uint8_t* flashAt(uint32_t address) { return (const uint8_t*)address; }

static void unlock() {
  if (!(FLASH->CR & FLASH_CR_LOCK)) return;
  FLASH->KEYR = 0x45670123;
  FLASH->KEYR = 0xCDEF89AB;
}

static constexpr uint32_t ERRORS = FLASH_SR_WRPERR | FLASH_SR_PGAERR | FLASH_SR_PGPERR | FLASH_SR_PGSERR;

static bool wait() {
  while (FLASH->SR & FLASH_SR_BSY) {}
  const bool ok = !(FLASH->SR & ERRORS);
  FLASH->SR = FLASH_SR_EOP | ERRORS;  // escrever 1 limpa
  return ok;
}

// Apagar para o processador: até 0,5 s num setor de 16 KB e 2 s num de 128 KB
bool flashErase(uint32_t page) {
  const int sector = sectorToErase(page);
  if (sector < 0) return true;
  unlock();
  wait();
  FLASH->CR = FLASH_CR_PSIZE_1 | FLASH_CR_SER | sector << FLASH_CR_SNB_Pos;
  FLASH->CR |= FLASH_CR_STRT;
  const bool ok = wait();
  FLASH->CR = FLASH_CR_LOCK;
  return ok;
}

// address e len múltiplos de 4
bool flashWrite(uint32_t address, const uint8_t* data, uint32_t len) {
  unlock();
  FLASH->CR = FLASH_CR_PSIZE_1 | FLASH_CR_PG;  // de 32 em 32 bits
  bool ok = true;
  for (uint32_t i = 0; i < len && ok; i += 4) {
    const uint32_t word = data[i] | data[i + 1] << 8 | data[i + 2] << 16 | (uint32_t)data[i + 3] << 24;
    *(volatile uint32_t*)(address + i) = word;
    ok = wait() && *(volatile uint32_t*)(address + i) == word;
  }
  FLASH->CR = FLASH_CR_LOCK;
  return ok;
}

// O chip calcula o mesmo CRC do zip com os bits ao contrário
void crcBegin() {
  RCC->AHB1ENR |= RCC_AHB1ENR_CRCEN;
  (void)RCC->AHB1ENR;
  CRC->CR = CRC_CR_RESET;
}

void crcAdd(const uint8_t* data, uint32_t len) {
  const uint32_t* word = (const uint32_t*)data;
  for (uint32_t i = 0; i < len / 4; i++) CRC->DR = __RBIT(word[i]);
}

uint32_t crcEnd() { return ~__RBIT(CRC->DR); }
