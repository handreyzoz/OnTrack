# Protocolo do aro USB ↔ OnTrack

Como o app conversa com o aro com fio (firmware desta pasta, versão 2.5.1).
É separado de tudo do OpenFFBoard: `ontrack/board.py` e `ontrack/protocol.py` não participam.

**Substitui o protocolo Bluetooth** de `firmware/aro-sem-fio/PROTOCOLO.md`. As mensagens JSON são quase as mesmas;
o que muda é o caminho: agora é HID por USB, sem parear e sem porta COM.

## Como achar o aro

| O quê | Valor |
|---|---|
| VID / PID | `0xF055` / `0xA520` (em `src/config.h`) |
| Nome | `OnTrack Aro` |
| Número de série | único por placa |

O aro aparece no Windows como três dispositivos HID. Cada programa abre só o seu, e todos funcionam ao mesmo tempo:

| Página de uso | Uso | Para quê | Quem abre |
|---|---|---|---|
| `0x0001` | `0x05` | controle de jogo: 32 botões e os eixos X e Y parados no centro | os jogos |
| `0xFF00` | `0x01` | LEDs, no protocolo HID padrão do SimHub | o SimHub |
| `0xFF01` | `0x01` | **canal do OnTrack** | o app |

O app acha o aro procurando VID, PID e página de uso `0xFF01`. Tirar o aro do engate é igual a tirar o cabo USB:
a leitura dá erro e o dispositivo some da lista.

## Formato

Relatórios de 64 bytes, com o mesmo formato nos dois sentidos:

| Byte | Conteúdo |
|---|---|
| 0 | ID do relatório: `0x01` |
| 1 | quantos bytes de texto vêm a seguir, de 0 a 62 |
| 2 a 63 | texto; o que sobrar é ignorado |

- O texto é uma mensagem JSON (UTF-8) por linha, terminada em `\n`.
- Uma linha pode vir em vários relatórios, e um relatório pode ter mais de uma linha.
  **O app precisa juntar os pedaços e separar por `\n`.**
- Ao abrir o canal, a primeira linha pode vir cortada ou vazia. Ignore linhas que não são JSON.
- Linha do app com mais de 255 bytes é descartada, e o aro responde `{"erro":"json"}`.

## App → aro

| Mensagem | Resposta |
|---|---|
| `{"get":"info"}` | `info` |
| `{"get":"config"}` | `config` |
| `{"get":"state"}` | `state` |
| `{"set":{"bright":40}}` | `config` com os valores que valeram |
| `{"test":"leds"}` | `{"test":"ok"}`, e os LEDs fazem o teste por uns 9 s: enchem de branco e piscam vermelho 1 vez, verde 2 e azul 3 |
| `{"game":0}` ou `{"game":1}` | nenhuma |

No `set`, podem ir vários ajustes de uma vez. Ajuste desconhecido é ignorado, e valor fora da faixa vai para o limite.
O aro grava os ajustes nele mesmo, 1,5 s depois da última mudança.

`game` diz se há um jogo rodando, e quem sabe disso repete a mensagem a cada 5 s. Com `0`, a espera aparece mesmo com o
SimHub aberto, desde que ele esteja deixando todos os LEDs apagados. Depois de 12 s sem a mensagem, o aro esquece o aviso.
Quem manda é a aba do aro no SimHub; o OnTrack não precisa mandar.

## Aro → app

### `info`
```json
{"info":{"fw":"2.5.1","model":"formula","name":"OnTrack Aro","buttons":16,"encoders":2,"leds":10}}
```
`model` diz qual foto e quais posições de botão usar.

### `config`
```json
{"config":{"encms":50,"debounce":5,"bright":30,"ledrev":0,"idle":1,"idler":0,"idleg":80,"idleb":255,"idlebr":50}}
```

| Ajuste | Faixa | Padrão | O que faz |
|---|---|---|---|
| `encms` | 10 a 200 | 50 | ms que cada clique de encoder fica apertado |
| `debounce` | 1 a 30 | 5 | ms de filtro contra trepidação dos botões |
| `bright` | 0 a 100 | 30 | brilho máximo dos LEDs, em %. O brilho do SimHub vale em cima deste, e só para as cores que ele manda |
| `ledrev` | 0 ou 1 | 0 | 1 inverte a ordem dos LEDs |
| `idle` | 0 a 3 | 1 | animação de espera: 0 apagado, 1 arco-íris, 2 cometa, 3 cor fixa |
| `idler`, `idleg`, `idleb` | 0 a 255 | 0, 80, 255 | vermelho, verde e azul da cor do cometa e da cor fixa |
| `idlebr` | 0 a 100 | 50 | brilho da espera, em % de `bright` |

A espera aparece enquanto o SimHub não está mandando cores. Com ele aberto, veja `game` abaixo.

### `state`
```json
{"state":{"btn":5,"simhub":true}}
```
O aro manda sozinho quando algo muda e a cada 5 s. Não precisa pedir nem assinar.
- `btn`: o bit 0 é o botão 1, com a mesma numeração do Windows. No exemplo, os botões 1 e 3.
- `simhub`: se o SimHub está mandando cores para os LEDs.

### Erros
`{"erro":"json"}`, `{"erro":"get"}`, `{"erro":"test"}` e `{"erro":"desconhecido"}`.

## Numeração dos botões

| Botões | Origem |
|---|---|
| 1, 2 | borboletas de câmbio (1 sobe, 2 desce) |
| 3 a 10 | 8 botões |
| 11, 12 | clique dos encoders 1 e 2 |
| 13, 14 | encoder 1: horário, anti-horário |
| 15, 16 | encoder 2: horário, anti-horário |

A montagem muda em `src/config.h`, e `info.buttons` diz o total.
Quais botões ficam em que ponto da foto de cada `model` é decisão do app.

## Notas para o app
- O PySide6 não tem acesso a HID. A biblioteca `hidapi` (`pip install hidapi`, `import hid`) funciona no Windows sem driver.
- `tools/testar_aro.py` é um exemplo completo e curto: abrir pela página de uso, mandar, juntar as linhas e tratar queda.
- A leitura com espera (`read(64, timeout)`) trava quem chama: use uma thread, ou um `QTimer` com espera zero.
- Toda escrita leva os 64 bytes, com o ID no primeiro.
- Os LEDs são do SimHub. O app não manda cores, só `bright`, `ledrev`, os ajustes de espera e o teste.
