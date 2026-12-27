// O botão MODO troca quem recebe os botões: o jogo ou o OnTrack.
// Um botão é de quem o viu ser apertado, até soltar: trocar de modo com ele apertado não muda o dono.
#pragma once

#include <stdint.h>

// O app repete que está aberto, e avisa quando fecha. Sem ele, o modo OnTrack não abre, e os botões são sempre do jogo.
void modeAppHere(bool here, uint32_t now);
bool modeAppHere();

// Recebe os botões apertados e devolve os que o jogo vê. `key`: o botão MODO.
// `backMs`: sem ninguém mexer por esse tempo, volta para o jogo. 0 não volta sozinho.
uint32_t modeFilter(uint32_t buttons, bool key, uint32_t backMs, uint32_t now);

void modeTouched(uint32_t now);  // o dedo na tela também é mexer
bool modeOnTrack();
uint32_t modeAppButtons();  // os que são do OnTrack agora
