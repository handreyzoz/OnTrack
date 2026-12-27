# iFlag (STM32 Blue Pill)

Painel de LEDs 8x8 com as bandeiras e as marchas, do OnTrack ou do SimHub. É ligado por USB, sem driver e sem porta COM, e
atualiza pelo próprio cabo. A conversa com o app está em [PROTOCOLO.md](PROTOCOLO.md).

No OnTrack, ele aparece sozinho em **Equipamentos**, com o brilho, a espera, a posição da imagem, o teste e a atualização.

## Peças
- 1 **Blue Pill** (STM32F103C8) e 1 ST-Link, só para a primeira gravação.
- 1 painel **WS2812B 8x8** (64 LEDs, 5 V).
- 1 resistor de **1 kΩ** (serve de 470 Ω a 2,2 kΩ) e 1 capacitor de **100 µF** (10 V ou mais).

## Ligações

| Painel | Blue Pill |
|---|---|
| DIN | **B15**, com o resistor de 1 kΩ entre B15 e 5V |
| 5V | **5V**, com o capacitor entre 5V e GND (o − no GND) |
| GND | **G** |

- O resistor é obrigatório: é ele que leva o sinal a 5 V.
- O B15 entra no **DIN** do painel, não no DOUT. Deixe esse fio com menos de 15 cm.
- **B0** fica livre: ligado ao GND, ele serve para o resgate (veja "Atualizar pelo USB").

### USB
Use o conector da placa ou solde o cabo direto nos pinos, nunca os dois juntos:

| Fio do cabo USB | Sinal | Pino |
|---|---|---|
| vermelho | 5V | 5V |
| preto | GND | G |
| branco | D− | A11 |
| verde | D+ | A12 |

- As cores mudam em alguns cabos: confira com o multímetro.
- Soldando nos pinos, o ideal é um resistor de 22 Ω em série em cada fio de dados, perto da placa.
- Com a placa desligada, meça entre **A12** e **3.3**: o certo é perto de **1,5 kΩ**. Se der 10 kΩ, solde um de 1,8 kΩ entre os dois.

### Energia
O firmware limita o painel a **400 mA**, para caber no que o USB dá. Marcha e imagens com poucos LEDs quase não perdem brilho, mas uma
bandeira que acende o painel inteiro fica mais fraca. Para ter mais, alimente o painel com uma fonte de 5 V separada, junte só o
GND dela com o da placa e aumente `LED_MAX_MA` no `src/config.h`.

## Gravar a primeira vez

| ST-Link | Blue Pill (4 pinos da ponta) |
|---|---|
| 3.3V | 3V3 |
| SWDIO | DIO (SWIO) |
| SWCLK | CLK (SWCLK) |
| GND | GND |

- Grave **antes de ligar o painel**. Se ele já estiver ligado, use o cabo USB para a energia e deixe o 3.3V do ST-Link solto.
- Os dois jumpers BOOT ficam em 0.

Com o [PlatformIO](https://platformio.org), nesta pasta:
```
pio run -t upload
```
Ele grava o **programa de atualização** (`boot/`, os primeiros 10 KB) e o **firmware** (`src/`). Se não conectar, segure o RESET da
placa e solte quando aparecer a tentativa de conexão.

## Testar
Ao ligar, o painel enche de branco de baixo para cima e passa para a animação de espera (de fábrica, o quadriculado da logo da OnTrack), até um jogo começar. No OnTrack, a aba **Posição**
mostra como a imagem tem que ficar e tem o botão de teste. Sem o app, use o `tools/testar_iflag.py`, que também mede o USB (instale
antes com `pip install hidapi`):
```
python tools/testar_iflag.py leds
python tools/testar_iflag.py simhub
python tools/testar_iflag.py usb
```

No teste `leds`, os pontos acendem da esquerda para a direita e de cima para baixo, e depois aparece um **F verde de pé**. Se não for assim:

| O que aparece | O que fazer |
|---|---|
| linhas alternadas ao contrário, F embaralhado | `python tools/testar_iflag.py ajustar zigzag 1` |
| F deitado ou de cabeça para baixo | `ajustar rot 1`, `2` ou `3` |
| F espelhado | `ajustar flip 1` |

## Atualizar pelo USB
No OnTrack, abra o iFlag na aba **Firmware**: ele avisa quando tem uma versão mais nova e grava com um clique. Com um firmware
compilado por você, use o botão **Usar outro arquivo…** ou:
```
pio run
python tools/testar_iflag.py atualizar
```
Leva alguns segundos. O painel fica azul e vai enchendo de verde, e o iFlag volta sozinho com os mesmos ajustes.

- **O cabo soltou no meio:** ligue de novo. O painel acende azul, e é só repetir.
- **O firmware novo não funciona:** ligue a placa com um fio entre **B0 e GND** por 1 segundo, até o painel ficar azul, e grave outro.
  Se o firmware travar 5 vezes seguidas, ele entra nesse modo sozinho.
- **Entrou nesse modo sem querer:** sem ninguém gravando, ele volta ao normal em 1 minuto.

## SimHub
Só é preciso se você quiser as imagens dele: sem o SimHub, quem mostra as marchas, as bandeiras e o carro do lado é o OnTrack.

1. Feche o SimHub, inclusive no ícone perto do relógio.
2. Rode o `simhub/instalar.bat`.
3. Abra o SimHub, vá em **Devices → Add new device** e escolha o **OnTrack iFlag**. Ele não aparece sozinho na lista.

Ele já vem com um perfil: animação sem jogo, marcha em azul que pisca vermelho na hora de trocar, todas as bandeiras e spotter. Para usar outro, abra a
matriz na página do iFlag e vá em **Profiles manager**: servem os perfis de matriz 8x8 do SimHub. O original está em `simhub/perfis/`.

- **Brilho:** o do SimHub vale em cima do ajuste `bright` do iFlag, que começa em 30%.
- **Posição:** deixe a rotação do SimHub em zero e use os ajustes do iFlag.
- **Para desinstalar:** feche o SimHub e apague `DevicesDefinitions\User\OnTrackIFlag` da pasta dele.

## LED da placa

| LED | Quer dizer |
|---|---|
| Piscando 1 vez por segundo | ligado, mas sem conversa com o PC |
| Aceso | conectado no PC |
| Piscando depressa | no modo de atualização |
| Apagado | PC dormindo, ou placa sem energia |
