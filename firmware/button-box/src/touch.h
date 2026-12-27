// O toque da tela: um XPT2046, em pinos comuns.
#pragma once

void touchBegin();
// Onde está o dedo, em pontos da tela. Chamar de 10 em 10 ms: só vale depois de duas medidas parecidas.
bool touchRead(int& x, int& y);
