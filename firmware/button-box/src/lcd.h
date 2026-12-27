// A tela ILI9341 no barramento de memória externa (FSMC) da placa, em 16 bits.
#pragma once

#include "draw.h"

void lcdBegin();
bool lcdFound();  // há uma tela que este firmware conhece
void lcdPush(const Canvas& canvas);
void lcdLight(int percent);
