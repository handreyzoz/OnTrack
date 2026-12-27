# Button box (STM32_F4VE)

Button box USB do OnTrack: 12 botões, 2 encoders com clique e um botão **MODO**, que faz os mesmos botões comandarem o OnTrack sem
sair do jogo. Sem driver e sem porta COM, e atualiza pelo próprio cabo. A conversa com o app está em [PROTOCOLO.md](PROTOCOLO.md).

O que cada botão faz no modo OnTrack se escolhe no app, em **Button box OnTrack > Modo OnTrack**. Sem o app aberto, o MODO não faz nada
e tudo vai para o jogo.

## Tela
ILI9341 de 320 x 240, com toque XPT2046, encaixada no conector de tela da placa. É opcional: sem ela, o resto funciona igual. Ela tem
quatro abas:
- **Carro** e **Boxes:** doze teclas que o jogo vê como os botões 19 a 30 do controle.
- **Atalhos:** gravar (Ctrl+F9), foto (F12), microfone (Ctrl+M), música e volume. Vão como teclas de um teclado USB.
- **Ajustes:** força, rotação, efeitos, perfil e o brilho do aro e do iFlag, com − e +. Precisa do OnTrack aberto. Com o carro na
  pista, só mudam depois de apertar o MODO.

As três primeiras funcionam até sem o OnTrack. O nome, o ícone e a função de cada tecla se escolhem no app, em **Button box OnTrack >
Tela**, e ficam gravados na placa. Sem uso por 5 minutos, a luz fica mais fraca.

As letras, os ícones e o logo ficam em `src/art.cpp`, feito pelo `tools/gerar_artes.py`. Se o toque ficar deslocado em outra tela, os
limites dele estão no `src/config.h`.

## Peças
- 1 placa **STM32_F4VE** (STM32F407VET6) e 1 ST-Link, só para a primeira gravação.
- 13 botões de pressão (12 e o MODO).
- 2 encoders **EC11** com clique.
- 1 tela **ILI9341** de 320 x 240 para o conector da placa, com toque. Opcional.

## Ligações
Cada botão liga entre o pino e o **GND**. Não precisa de resistor nem de diodo.

| Barra J2 | Pino | Barra J3 | Pino |
|---|---|---|---|
| MODO | **PE2** | Encoder 1, S1 | **PE1** |
| Botões 1 a 4 | **PE5, PE6, PC0, PC1** | Encoder 1, S2 | **PE0** |
| Botões 5 a 8 | **PC2, PC3, PA1, PA2** | Encoder 1, KEY | **PB9** |
| Botões 9 a 12 | **PA3, PA4, PA5, PC4** | Encoder 2, S1 | **PB8** |
| | | Encoder 2, S2 | **PB7** |
| | | Encoder 2, KEY | **PB6** |

- Encoder em módulo, com 5 pinos: o `+` vai no **3V3**, nunca no 5V, e o `GND` no GND.
- Os outros pinos ficam livres de propósito: a maioria é da tela, do toque, do cartão e da memória da placa.
- Para mudar um pino ou a quantidade, só o `src/config.h` muda. O do MODO se repete no `boot/boot.cpp`.

## Gravar a primeira vez

| ST-Link | Conector JTAG de 20 pinos da placa |
|---|---|
| SWDIO | pino **7** (PA13) |
| SWCLK | pino **9** (PA14) |
| GND | pino **4** |
| 3.3V | solto, com a placa ligada pelo USB |

O **BT0** fica no GND. Com o [PlatformIO](https://platformio.org), nesta pasta:
```
pio run -t upload
```
Ele grava o **programa de atualização** (`boot/`) e o **firmware** (`src/`).

## Testar
Instale uma vez: `pip install hidapi`
```
python tools/testar_box.py botoes     mostra cada botão apertado
python tools/testar_box.py modo       faz o papel do OnTrack: aperte MODO e veja quem recebe cada botão
python tools/testar_box.py teclas     lista as teclas da tela
python tools/testar_box.py usb        mede o USB
```
LEDs da placa: o **D2** fica aceso com o PC conectado, e o **D3**, no modo OnTrack.

## Atualizar pelo USB
```
pio run
python tools/testar_box.py atualizar
```
Se o cabo soltar no meio, a button box espera uma nova tentativa, com D2 e D3 piscando alternados.

**Resgate:** se ela não aparecer no USB, ligue o cabo segurando o **MODO** (ou o **K0** da placa) por 1 s e repita o `atualizar`.
