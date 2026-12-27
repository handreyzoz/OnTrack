# Protocolo do iFlag USB ↔ OnTrack

Como o app conversa com o iFlag (firmware desta pasta, versão 1.0.0). O formato das mensagens e a atualização são iguais aos
do aro, descritos em [../aro-usb/PROTOCOLO.md](../aro-usb/PROTOCOLO.md). Aqui está só o que muda.

## Como achar o iFlag

| O quê | Valor |
|---|---|
| VID / PID | `0xF055` / `0xA530` (em `src/config.h`) |
| VID / PID no modo de atualização | `0xF055` / `0xA531` |
| Nome | `OnTrack iFlag` |
| Número de série | único por placa |

| Página de uso | Uso | Para quê | Quem abre |
|---|---|---|---|
| `0xFF00` | `0x01` | LEDs, no protocolo HID padrão do SimHub | o SimHub ou o app, um por vez |
| `0xFF01` | `0x01` | canal do OnTrack | o app |

Não há controle de jogo: o iFlag não tem botões.

## App → iFlag
São as mensagens `get` (`info`, `config` e `state`), `set`, `test` e `update` do aro. Não existe a mensagem `game`.

`{"test":"leds"}` leva uns 12 s: acende ponto por ponto na ordem de leitura, mostra um F verde de pé e pisca vermelho 1 vez,
verde 2 e azul 3.

## iFlag → app

### `info`
```json
{"info":{"fw":"1.2.1","model":"iflag","name":"OnTrack iFlag","leds":64,"boot":1}}
```

### `config`
```json
{"config":{"rot":0,"flip":0,"zigzag":0,"bright":30,"idle":13,"idler":0,"idleg":80,"idleb":255,"idlebr":50}}
```

| Ajuste | Faixa | Padrão | O que faz |
|---|---|---|---|
| `rot` | 0 a 3 | 0 | gira a imagem, em quartos de volta no sentido horário |
| `flip` | 0 ou 1 | 0 | 1 espelha a imagem |
| `zigzag` | 0 ou 1 | 0 | 1 se, no painel, uma linha de LEDs vai e a seguinte volta |
| `bright` | 0 a 100 | 30 | brilho máximo, em %. O brilho do SimHub vale em cima deste |
| `idle` | 0 a 13 | 13 | o que aparece sem jogo, da lista abaixo |
| `idler`, `idleg`, `idleb` | 0 a 255 | 0, 80, 255 | vermelho, verde e azul da cor das animações 2 a 6 |
| `idlebr` | 0 a 100 | 50 | brilho da espera, em % de `bright` |

Animações: 0 apagado, 1 arco-íris, 2 cor fixa, 3 pista, 4 chuva, 5 ondas, 6 cobrinha, 7 quadriculada, 8 Brasil, 9 contagem, 10 fogo,
11 plasma, 12 coração, 13 OnTrack (o quadriculado da logo). Da 3 em diante, só com o firmware 1.1.0, e a 13, só com o 1.2.0: um mais antigo usa a última que ele tem.

### `state`
```json
{"state":{"simhub":true}}
```
O iFlag manda sozinho quando muda e a cada 5 s. `simhub` diz se alguém está mandando imagens, seja o SimHub ou o OnTrack.

## Imagens
Vão como as [cores dos LEDs do aro](../aro-usb/PROTOCOLO.md#cores-dos-leds). São 64 cores (R, G, B), linha por linha, a partir do canto de cima à esquerda: 4 relatórios `0x68`, com 20, 20, 20 e 4 cores. O painel só
muda quando chega o último.

## Atualização
Igual à do aro, com o PID `0xA531`. No cabeçalho do arquivo, a marca é `OTF1`, e não `OTA1`: o iFlag recusa o firmware do aro, e
o aro recusa o do iFlag, sem apagar nada.
