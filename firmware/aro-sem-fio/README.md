# Aro sem fio com ESP32-WROOM-32

Firmware do volante (aro) sem fio do OnTrack.
- Para os jogos, o aro é um controle Bluetooth com até 32 botões e 2 eixos de embreagem.
- Para o OnTrack, ele manda bateria, botões e borboletas, e recebe os ajustes.

Ele não passa pela base: o OpenFFBoard continua igual, na USB.
Como o aro conversa com o app está em [PROTOCOLO.md](PROTOCOLO.md).

## Peças
- ESP32-WROOM-32 **DevKit de 30 pinos**.
- Bateria **18650** (3,7 V).
- Módulo **TP4056 com proteção**: o de 6 pontos (IN, B+/B-, OUT+/OUT-), com os chips DW01A e 8205A.
  O de 4 pontos não protege a bateria.
- Elevador de tensão **MT3608**.
- 1 chave liga/desliga.
- 2 resistores de **100 kΩ**, para medir a bateria.
- 2 borboletas de câmbio (microchaves) e 6 botões de pressão.
- 1 encoder rotativo **EC11**, com clique.

Os botões não precisam de diodo: cada um tem o seu pino. O diodo 1N4148 só seria necessário na
matriz de botões (veja "Para expandir").

## Ligações dos botões
Cada botão liga entre o pino e o **GND**: o ESP32 já tem o resistor de pull-up.

- **Botão de pressão de 4 pernas:** use duas pernas em diagonal. As pernas do mesmo lado podem já
  estar ligadas entre si por dentro, e aí o botão fica sempre apertado.
- **Microchave da borboleta (3 terminais):** COM no GND e NO no pino. O NC fica sem ligar; se usar o NC,
  o botão fica apertado o tempo todo e solta quando você puxa a borboleta.
- Dá para passar um fio de GND único, emendando de botão em botão, até um GND da placa.

### Mapa da placa
Placa de 30 pinos vista de cima, com a USB para baixo. Confira os nomes impressos na placa.
```
                            ┌──────────┐
                            │  antena  │
                        EN ─┤          ├─ D23
                        VP ─┤          ├─ D22 ── KEY do encoder (botão 9)
                        VN ─┤          ├─ TX0    não usar
                       D34 ─┤          ├─ RX0    não usar
 divisor da bateria ── D35 ─┤          ├─ D21 ── S1 do encoder
 borboleta sobe (1) ── D32 ─┤          ├─ D19 ── S2 do encoder
borboleta desce (2) ── D33 ─┤          ├─ D18
            botão 3 ── D25 ─┤          ├─ D5
            botão 4 ── D26 ─┤          ├─ TX2
            botão 5 ── D27 ─┤          ├─ RX2 ── botão 8
            botão 6 ── D14 ─┤          ├─ D4
                       D12 ─┤          ├─ D2     (LED da placa)
            botão 7 ── D13 ─┤          ├─ D15
     GND dos botões ── GND ─┤          ├─ GND ── MT3608 OUT- e GND do encoder
MT3608 OUT+ (5,0 V) ── VIN ─┤          ├─ 3V3 ── "5V" do encoder
                            │  [USB]   │
                            └──────────┘
```

| Função | Pino (lado da placa) | Botão no jogo |
|---|---|---|
| Borboleta de subir marcha (também acorda o aro) | D32 (esquerdo) | 1 |
| Borboleta de descer marcha | D33 (esquerdo) | 2 |
| Botões | D25, D26, D27, D14, D13 (esquerdo) e RX2 (direito) | 3 a 8 |
| Clique do encoder (os 2 pinos do lado do botão) | D22 (direito) | 9 |
| Giro do encoder: A e B (o pino do meio, C, no GND) | D21 e D19 (direito) | 10 e 11 |
| LED | D2 (já vem na placa) | |

**Encoder em módulo de 5 pinos** (GND, S1, S2, KEY, 5V):

| Pino do módulo | Liga em |
|---|---|
| GND | GND |
| S1 | D21 |
| S2 | D19 |
| KEY | D22 |
| 5V | **3V3** (nunca VIN) |

O módulo tem resistores de pull-up ligados nesse pino de alimentação. Com 5 V, os sinais iriam a 5 V,
e os pinos do ESP32 só aguentam 3,3 V. Ligado no 3V3, funciona igual.

Se o encoder contar ao contrário, troque D21 e D19 no `config.h`.
Se ele só contar a cada dois cliques, mude `ENCODER_STEPS_PER_DETENT` para 2.

**Para expandir:** o `config.h` também aceita uma matriz de botões (com um diodo 1N4148 por botão),
mais encoders e 2 borboletas de embreagem analógicas (D36 e D39). Use `-1` para desligar o que não montou.
Não use os pinos 6 a 11 (memória), 1 e 3 (USB) nem o 12.

## Alimentação
```
18650 ── TP4056 (B+ / B-)
         TP4056 OUT+ ── chave ──┬── MT3608 IN+
                                └── 100k ──┬── D35
                                           └── 100k ── GND
         TP4056 OUT- ─────────────── MT3608 IN-
                       MT3608 OUT+ (5,0 V) ── VIN do ESP32
                       MT3608 OUT- ────────── GND do ESP32
```

- **Antes de ligar no ESP32, regule o MT3608 para 5,0 V com o multímetro.**
  Ele costuma vir de fábrica em 12 V ou mais, e isso queima a placa na hora.
- **Ligue sempre no VIN, nunca no 3V3.** O regulador da própria placa baixa os 5 V para 3,3 V.
- **No B- do TP4056 vai só a bateria.** Todo o resto do GND (MT3608, divisor, ESP32) sai do OUT-.
  A proteção corta a bateria entre o B- e o OUT-: o que for ligado no B- fica sem proteção.
- **A chave é necessária.** Quando o aro "dorme", só o ESP32 dorme: o MT3608, o regulador e o
  chip USB da placa continuam gastando. Sem a chave, a bateria descarrega parada.
- **Para gravar pela USB, desligue a chave,** para não ter duas fontes de 5 V ligadas.
- **Para carregar,** ligue a USB no TP4056. Ele carrega a 1 A.
- **O divisor no D35 mede a bateria.** O aro mostra a % no OnTrack e no Bluetooth do Windows.
  Sem o divisor montado, troque `BATTERY_PIN` para `-1` no `config.h`: um pino solto lê valores sem
  sentido, e o aro dormiria achando que a bateria está fraca.

## Gravar o firmware
1. Na IDE do Arduino 2, instale:
   - a placa **esp32 by Espressif** (você já tem a 3.3.12);
   - pelo Gerenciador de Bibliotecas, a **NimBLE-Arduino** (h2zero), versão 2.x;
   - pelo Gerenciador de Bibliotecas, a **ArduinoJson** (Benoit Blanchon), versão 7 (você já tem a 7.4.3).
2. Abra `aro-sem-fio.ino` e confira o `config.h`.
3. Escolha a placa: **ESP32 Dev Module**, ou **LOLIN D32** se for ela. Depois escolha a porta COM e clique em **Carregar**.
4. Teste no **Monitor Serial**, a 115200 e com **Nova linha**:
   - Ao reiniciar, aparece `{"info":{...}}`.
   - Digite `{"live":true}` e aperte os botões: o `btn` muda.

Conferido com a placa esp32 3.3.12, NimBLE-Arduino 2.5.2 e ArduinoJson 7.4.3: compila sem avisos.

**Se a gravação parar em "Connecting...." e der "Failed to connect":**
1. Segure o botão **BOOT** da placa e dê um toque no **EN**. Depois solte o BOOT.
   A placa fica esperando a gravação.
2. Clique em **Carregar** de novo.

Se mesmo assim não conectar, o caminho do TX0 até o chip USB está rompido e precisa ser refeito com
um fio. Sem ele, o PC não recebe nada do ESP32 nem consegue gravar.

## Parear no Windows
1. Ligue o aro: o LED dá uma piscada curta por segundo.
2. No Windows, vá em **Configurações › Bluetooth e dispositivos › Adicionar dispositivo › Bluetooth**
   e escolha **OnTrack Aro**.
3. Pronto. Daqui em diante o Windows conecta sozinho sempre que o aro liga.

Para testar sem jogo:
- Aperte Win+R, digite `joy.cpl` e abra **OnTrack Aro**: os botões acendem.
- Os eixos Rx e Ry só se mexem com a embreagem ligada (ajuste `clutchmode`).

A bateria aparece em **Configurações › Bluetooth e dispositivos**.

## LED
| LED | Quer dizer |
|---|---|
| Uma piscada curta por segundo | esperando o PC |
| Aceso | conectado |
| Duas piscadas por segundo | bateria abaixo de 10% |
| Piscando rápido | calibrando as borboletas |
| 10 piscadas rápidas ao ligar | pareamentos apagados |

## Dormir e acordar
- O aro dorme depois de 10 minutos sem uso. O tempo muda no ajuste `sleep`, e 0 faz ele nunca dormir.
- Para acordar, aperte a **borboleta de subir marcha**. O Windows reconecta sozinho.
- Com a bateria abaixo de 3,3 V por 30 s, ele também dorme, para não estragar a bateria.

## Calibrar as borboletas de embreagem
Só vale se as borboletas analógicas estiverem montadas (não estão na montagem atual).
Pelo OnTrack, quando a tela do aro estiver pronta. Pelo Monitor Serial:
1. Envie `{"cal":"start"}`.
2. Puxe as duas borboletas até o fim algumas vezes e solte.
3. Envie `{"cal":"done"}`. A resposta deve ser `{"cal":"ok"}`.

## Parear com outro PC ou resolver problema de pareamento
1. Segure os **botões 1 e 2** enquanto liga o aro, por 2 segundos. O LED pisca rápido.
2. No Windows, remova **OnTrack Aro** em Bluetooth e pareie de novo.

Faça o mesmo se um firmware novo mudar os serviços Bluetooth, porque o Windows guarda a lista antiga.

## Não mude depois de configurar os jogos
- O `HID_VID` e o `HID_PID` do `aro-sem-fio.ino`: os jogos guardam o mapeamento dos botões por eles.
- A ordem dos botões no `config.h`: ela muda a numeração.
