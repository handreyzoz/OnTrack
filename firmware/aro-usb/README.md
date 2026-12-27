# Aro USB (STM32 Blue Pill)

Firmware de um aro com fio: o USB passa pelo engate rápido. Os jogos veem um controle comum, o OnTrack ou o SimHub
acende os 10 LEDs de RPM, e o OnTrack mostra os botões e muda os ajustes. Não precisa de driver nem de porta COM.

A conversa com o app está em [PROTOCOLO.md](PROTOCOLO.md).

## Peças
- 1 **Blue Pill** (STM32F103C8) e 1 ST-Link para a primeira gravação. Depois o aro atualiza pelo cabo USB.
- 2 borboletas de câmbio (microchaves) e 4 botões de pressão.
- 2 encoders **EC11** em módulo de 5 pinos (GND, S1, S2, KEY, 5V).
- 10 LEDs **WS2812B** de 5 V.
- 1 resistor de **1 kΩ** (serve de 470 Ω a 2,2 kΩ) e 1 capacitor de **100 µF** (10 V ou mais), para os LEDs.
- Engate rápido com 4 vias e anel coletor (slip ring).
- Recomendado: fusível rearmável de 500 mA, do lado da base.

## Mapa da placa
Vista de cima, com a USB para cima. Na placa os nomes vêm sem o "P": PA7 é `A7`.
```
                             ┌──[USB]──┐
      KEY do encoder 2 ─ B12 ┤         ├ G   ── GND dos botões
       S1 do encoder 2 ─ B13 ┤         ├ G   ── GND dos encoders
       S2 do encoder 2 ─ B14 ┤         ├ 3.3 ── "5V" dos encoders
          DIN dos LEDs ─ B15 ┤         ├ R
                         A8  ┤         ├ B11
                         A9  ┤         ├ B10
                         A10 ┤         ├ B1  ── borboleta sobe (1)
                         A11 ┤         ├ B0  ── borboleta desce (2)
                         A12 ┤         ├ A7  ── botão 3
                         A15 ┤         ├ A6  ── botão 4
                         B3  ┤         ├ A5  ── botão 5
                         B4  ┤         ├ A4  ── botão 6
                         B5  ┤         ├ A3
       S1 do encoder 1 ─ B6  ┤         ├ A2
       S2 do encoder 1 ─ B7  ┤         ├ A1
      KEY do encoder 1 ─ B8  ┤         ├ A0
                         B9  ┤         ├ C15
           5V dos LEDs ─ 5V  ┤         ├ C14
          GND dos LEDs ─ G   ┤         ├ C13
                         3.3 ┤         ├ VB
                             └─[SWD]───┘
```
Confira os nomes impressos na sua placa antes de soldar. Os pinos A0 a A3 estão livres para mais 4 botões: acrescente no
`src/config.h`. O A11 e o A12 são da USB, não ligue nada neles.

## Ligações

### Onde cada um fica no aro
Olhando de frente, como no desenho da aba Aro do SimHub:

| | Esquerda | Direita |
|---|---|---|
| Borboleta | B0: desce, número 2 | B1: sobe, número 1 |
| Botões, da esquerda para a direita | A7: número 3, A6: número 4 | A5: número 5, A4: número 6 |
| Encoder | 1 (B6, B7 e B8): números 7, 9 e 10 | 2 (B12, B13 e B14): números 8, 11 e 12 |

Se um botão acender no lugar errado do desenho, troque os fios ou a ordem dos pinos no `src/config.h`.

### Botões
Cada um liga entre o pino e o **GND**, sem resistor e sem diodo. Um fio de GND só serve para todos.
- **Botão de 4 pernas:** use duas em diagonal. As do mesmo lado podem já estar ligadas por dentro.
- **Microchave da borboleta:** COM no GND e NO no pino. O NC fica solto.

### Encoders
O pino **"5V" do módulo vai no 3.3** da placa. Se girar ao contrário, troque os dois pinos dele no `src/config.h`.

### LEDs
```
5V  ──┬──────────┬── 5V da fita
      │          │
    1 kΩ      100 µF (+)
      │          │
B15 ──┴── DIN    │
                 │
GND ─────────────┴── GND da fita   (− do capacitor)
```
- O resistor entre B15 e 5V é obrigatório: é ele que leva o sinal a 5 V. Serve de 470 Ω a 2,2 kΩ. O resistor que já vem
  na plaquinha de cada LED é outra coisa e não substitui este.
- Deixe o fio entre o B15 e o primeiro LED curto, com menos de 15 cm.
- Não troque o capacitor por um maior: ele puxa corrente da USB cada vez que o aro encaixa.
- A fita tem sentido: o B15 entra no **DIN**, não no DOUT.

### USB pelo engate e pelo anel coletor
```
PC ── cabo USB ── fusível no 5V ── anel coletor ── engate (4 vias) ── plugue micro USB ── Blue Pill
```

| Fio do cabo USB | Sinal |
|---|---|
| vermelho | 5V |
| preto | GND |
| verde | D+ |
| branco | D− |

- As cores mudam em alguns cabos: confira com o multímetro.
- **D+ e D− trançados** e em vias vizinhas do anel, longe dos fios do motor.
- Se o anel tiver vias sobrando, use duas para o 5V e duas para o GND.
- **Antes de ligar no PC,** confira que 5V e GND não estão em curto nem trocados, também com o aro girando.

## Gravar a primeira vez

### Antes da primeira vez
Com a placa desligada, meça a resistência entre **A12** e **3.3**. O certo é perto de **1,5 kΩ**. Se der 10 kΩ, solde um
resistor de 1,8 kΩ entre os dois, ou o PC não reconhece o aro.

### Ligar o ST-Link

| ST-Link | Blue Pill (4 pinos da ponta) |
|---|---|
| 3.3V | 3V3 |
| SWDIO | DIO (SWIO) |
| SWCLK | CLK (SWCLK) |
| GND | GND |

Se o cabo USB já estiver ligado, não ligue o 3.3V do ST-Link. Os dois jumpers BOOT ficam em 0.

### Compilar e gravar
Com o [PlatformIO](https://platformio.org), nesta pasta:
```
pio run -t upload
```
A primeira vez demora alguns minutos, porque ele baixa as ferramentas. Se a gravação não conectar, segure o RESET da
placa e solte quando aparecer a tentativa de conexão.

Ele grava dois programas: o **programa de atualização** (`boot/`, os primeiros 10 KB da memória) e o **firmware do aro** (`src/`).
Os ajustes ficam no último 1 KB. O primeiro só o ST-Link troca, então deixe os 4 pinos dele alcançáveis na case.

### LED da placa

| LED | Quer dizer |
|---|---|
| Piscando 1 vez por segundo | ligado, mas sem conversa com o PC |
| Aceso | conectado no PC |
| Piscando depressa | no modo de atualização |
| Apagado | PC dormindo, ou placa sem energia |

## Atualizar pelo USB
Sem ST-Link e sem abrir o aro, de um destes jeitos:
- **Na aba Aro do SimHub:** quando ela traz um firmware mais novo que o do aro, aparece o botão **Atualizar**.
- **Sem o SimHub:** compile com `pio run` e rode `python tools/testar_aro.py atualizar`.

Leva alguns segundos. O aro some do PC, a barra fica azul e vai enchendo de verde, e ele volta sozinho com os mesmos ajustes.

- **O cabo soltou no meio:** ligue de novo. A barra acende azul, e é só repetir a atualização.
- **O firmware novo não funciona:** ligue o aro segurando **as duas borboletas** por 1 segundo, até a barra ficar azul, e grave
  outro. Se o firmware travar 5 vezes seguidas, o aro entra nesse modo sozinho.
- **Entrou nesse modo sem querer:** sem ninguém gravando, ele volta ao normal em 1 minuto. Tirar e pôr o cabo também resolve.

## Testar
Ao ligar, a barra enche de branco, da esquerda para a direita, e passa aos poucos para a animação de espera (de fábrica, um arco-íris), até um jogo começar
(o ajuste `idle` troca a animação ou desliga). No Windows, abra o `joy.cpl`: o "OnTrack Aro" aparece com
os botões.

O `tools/testar_aro.py` testa o resto sem o SimHub (instale antes com `pip install hidapi`):
```
python tools/testar_aro.py botoes
python tools/testar_aro.py leds
python tools/testar_aro.py cores
python tools/testar_aro.py animacao
python tools/testar_aro.py usb
```

**Faça o teste `usb` antes de montar o aro,** três vezes:
1. com o cabo direto na placa;
2. pelo anel e pelo engate, com o motor desligado;
3. pelo anel e pelo engate, com o motor fazendo força e o volante girando.

Tem que dar `PASSOU` nas três, com atraso parecido. Para a prova final, rode 10 minutos: `testar_aro.py usb 600`.

## SimHub
Só é preciso se você quiser os efeitos dele: sem o SimHub, quem mostra o RPM é o OnTrack. O SimHub manda o RPM para os LEDs, e a aba **Aro**, na página do dispositivo, muda os ajustes do aro. O código está em `simhub/`.

### Instalar
1. Feche o SimHub, inclusive no ícone perto do relógio.
2. Compile o firmware com `pio run`: ele vai dentro da aba, para atualizar o aro por ela.
3. Na pasta `simhub/`, compile com `dotnet build -c Release` e rode o `instalar.bat`.
4. Abra o SimHub, vá em **Devices → Add new device** e escolha o **OnTrack Aro**. Ele não aparece sozinho na lista.

Para desinstalar, feche o SimHub e apague `OnTrackAro.dll` e `DevicesDefinitions\User\OnTrackAro` da pasta dele.

### Barra de RPM
O dispositivo novo vem sem efeito nenhum, e por isso a barra fica apagada com o jogo aberto. Na página do aro, nos LEDs, abra
**Profiles manager → Import profile**, escolha `simhub/perfis/OnTrack Aro - RPM.ledsprofile` e carregue o perfil.
Os LEDs acendem de 70% a 97% do giro de troca (4 verdes, 3 amarelos e 3 vermelhos), e na troca a barra pisca azul.

### Aba Aro
- **Desenho do aro:** o botão apertado acende no lugar dele. Os números são os mesmos do jogo.
- O que você muda vale na hora e fica gravado no aro, não no SimHub.
- **Brilho máximo:** vale para tudo e começa em 30%. O brilho escolhido no SimHub vale em cima deste.
- **Brilho da espera:** mexer no brilho do aro no SimHub, geral ou dos LEDs, muda este também. Para a espera ficar diferente da barra de RPM, ajuste este depois.
- **Espera:** aparece quando não há jogo rodando e nenhum efeito do SimHub está aceso.
- **Firmware:** mostra a versão do aro e atualiza pelo USB. Só funciona com o jogo fechado.

### Cadastro à mão
O `instalar.bat` já faz isto. Se um dia precisar refazer, use **Devices → Utilities → Device definition authoring tools → New**,
com 10 LEDs de RPM e a interface HID do [protocolo padrão](https://manual.simhubdash.com/device-definition-authoring/device-communication-protocols):

| Campo | Valor |
|---|---|
| VID | `0xF055` |
| PID | `0xA520` |
| Usage page | `0xFF00` |
| Usage | `0x01` |
| Report ID | `0x68` |
| Report length | 64 |

## Problemas comuns

| O que acontece | O que olhar |
|---|---|
| "Dispositivo USB não reconhecido" | o resistor entre A12 e 3.3, e se D+ e D− não estão trocados |
| LED da placa piscando com o cabo ligado | cabo só de carga, sem os fios de dados |
| LEDs com cores erradas ou piscando | o resistor entre B15 e 5V, o GND da fita e o tamanho do fio de dados |
| Barra de RPM ao contrário | ajuste `ledrev` |
| Um toque conta duas vezes | aumente o ajuste `debounce` |
| Encoder só conta a cada dois cliques | `ENCODER_STEPS_PER_DETENT` 2 no `src/config.h` |
| O aro cai com o motor ligado | fios do USB perto do motor, blindagem do cabo e contatos do anel |

Para mudar um ajuste sem o app: `python tools/testar_aro.py falar "{\"set\":{\"ledrev\":1}}"`
