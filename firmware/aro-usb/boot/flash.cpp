#include "flash.h"

#include <stm32f1xx.h>

const uint8_t* flashAt(uint32_t address) { return (const uint8_t*)address; }

static void unlock() {
  if (!(FLASH->CR & FLASH_CR_LOCK)) return;
  FLASH->KEYR = 0x45670123;
  FLASH->KEYR = 0xCDEF89AB;
}

static bool wait() {
  while (FLASH->SR & FLASH_SR_BSY) {}
  const bool ok = !(FLASH->SR & (FLASH_SR_PGERR | FLASH_SR_WRPRTERR));
  FLASH->SR = FLASH_SR_EOP | FLASH_SR_PGERR | FLASH_SR_WRPRTERR;  // escrever 1 limpa
  return ok;
}

bool flashErase(uint32_t page) {
  unlock();
  FLASH->CR = FLASH_CR_PER;
  FLASH->AR = page;
  FLASH->CR = FLASH_CR_PER | FLASH_CR_STRT;
  const bool ok = wait();
  FLASH->CR = FLASH_CR_LOCK;
  return ok;
}

bool flashWrite(uint32_t address, const uint8_t* data, uint32_t len) {
  unlock();
  FLASH->CR = FLASH_CR_PG;
  bool ok = true;
  for (uint32_t i = 0; i < len && ok; i += 2) {
    const uint16_t half = data[i] | (data[i + 1] << 8);
    *(volatile uint16_t*)(address + i) = half;
    ok = wait() && *(volatile uint16_t*)(address + i) == half;
  }
  FLASH->CR = FLASH_CR_LOCK;
  return ok;
}

// O chip calcula o mesmo CRC do zip com os bits ao contrário
void crcBegin() {
  RCC->AHBENR |= RCC_AHBENR_CRCEN;
  (void)RCC->AHBENR;
  CRC->CR = CRC_CR_RESET;
}

void crcAdd(const uint8_t* data, uint32_t len) {
  const uint32_t* word = (const uint32_t*)data;
  for (uint32_t i = 0; i < len / 4; i++) CRC->DR = __RBIT(word[i]);
}

uint32_t crcEnd() { return ~__RBIT(CRC->DR); }
