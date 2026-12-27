# Protocolo do aro USB ↔ OnTrack

Como o app conversa com o aro com fio (firmware desta pasta, versão 2.7.0).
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
| `0xFF00` | `0x01` | LEDs, no protocolo HID padrão do SimHub | o SimHub ou o app, um por vez |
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
| `{"hide":[2112,1088]}` | nenhuma |
| `{"update":1}` | `{"update":"ok"}`, e o aro reinicia no modo de atualização (veja "Atualização") |

No `set`, podem ir vários ajustes de uma vez. Ajuste desconhecido é ignorado, e valor fora da faixa vai para o limite.
O aro grava os ajustes nele mesmo, 1,5 s depois da última mudança.

`game` diz se há um jogo rodando, e quem sabe disso repete a mensagem a cada 5 s. Com `0`, a espera aparece mesmo com o
SimHub aberto, desde que ele esteja deixando todos os LEDs apagados. Depois de 12 s sem a mensagem, o aro esquece o aviso.
Quem manda é a aba do aro no SimHub; o OnTrack não precisa mandar.

`hide` (firmware 2.7.0) diz quais combinações de botões o jogo não deve ver, porque são atalhos do OnTrack. Cada número é
uma combinação, com o bit 0 no botão 1: `2112` são os botões 7 e 12, o clique do encoder 1 com o giro horário do 2. São
até 8, e a lista nova substitui a anterior. O app manda ao conectar, quando ela muda e a cada 5 s; depois de 12 s sem a
mensagem, ou com `[]`, o jogo volta a ver tudo. Enquanto vale:
- A combinação completa não chega ao jogo, e os botões dela continuam escondidos até serem soltos.
- Quem faz parte de uma combinação espera: só chega ao jogo ao soltar, num toque de `encms`, e só se ela não aconteceu.
- Não esperam, e chegam na hora se a combinação não estiver completa: os giros de encoder e as borboletas (`PADDLE_BUTTONS`, em `src/config.h`).
- O `state` não muda: o app continua vendo todos os botões.

## Aro → app

### `info`
```json
{"info":{"fw":"2.8.0","model":"formula","name":"OnTrack Aro","buttons":12,"encoders":2,"leds":10,"boot":1}}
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
| `idle` | 0 a 13 | 1 | animação de espera, da lista abaixo |
| `idler`, `idleg`, `idleb` | 0 a 255 | 0, 80, 255 | vermelho, verde e azul da cor das animações 2 a 7 |
| `idlebr` | 0 a 100 | 50 | brilho da espera, em % de `bright` |

A espera aparece enquanto o SimHub não está mandando cores. Com ele aberto, veja `game` abaixo.

Animações: 0 apagado, 1 arco-íris, 2 cometa, 3 cor fixa, 4 respirar, 5 do centro, 6 onda, 7 estrelas, 8 fogo, 9 aurora, 10 largada,
11 conta-giros, 12 safety car, 13 Brasil. Da 4 em diante, só com o firmware 2.8.0 ou mais novo: um mais antigo usa a 3 no lugar.

### `state`
```json
{"state":{"btn":5,"simhub":true}}
```
O aro manda sozinho quando algo muda e a cada 5 s. Não precisa pedir nem assinar.
- `btn`: o bit 0 é o botão 1, com a mesma numeração do Windows. No exemplo, os botões 1 e 3. Inclui os que o `hide` esconde do jogo.
- `simhub`: se alguém está mandando cores para os LEDs, seja o SimHub ou o OnTrack.

### Erros
`{"erro":"json"}`, `{"erro":"get"}`, `{"erro":"test"}`, `{"erro":"update"}` e `{"erro":"desconhecido"}`.

## Numeração dos botões

| Botões | Origem |
|---|---|
| 1, 2 | borboletas de câmbio (1 sobe, 2 desce) |
| 3 a 6 | 4 botões |
| 7, 8 | clique dos encoders 1 e 2 |
| 9, 10 | encoder 1: anti-horário, horário |
| 11, 12 | encoder 2: anti-horário, horário |

A montagem muda em `src/config.h`, e `info.buttons` diz o total.
Quais botões ficam em que ponto da foto de cada `model` é decisão do app.

## Cores dos LEDs
Vão pela página de uso `0xFF00`, em relatórios de 64 bytes, só do PC para o aro. É o protocolo HID padrão do SimHub:

| Byte | Conteúdo |
|---|---|
| 0 | ID do relatório: `0x68` |
| 1 | primeiro LED deste relatório, a partir do 0 |
| 2 | quantos LEDs vêm a seguir, no máximo 20 |
| 3 | `0` ainda falta um pedaço do quadro, `1` acabou, pode mostrar, `2` alguém conectou, `3` não vou mandar mais |
| 4 a 63 | vermelho, verde e azul de cada LED |

- Repita o quadro mesmo sem mudança: depois de 6 s sem nenhum, o aro volta para a espera. Com `3`, ele volta na hora.
- O aro não sabe quem está mandando, e dois programas juntos fariam as luzes pular de um para o outro. Por isso, antes de começar,
  o OnTrack olha o `simhub` do `state`: se já está `true`, outro programa está mandando, e ele espera.

## Atualização
Só existe se o `info` tiver `boot`, a versão do programa de atualização. Depois do `{"update":1}`, o aro sai do USB e volta como
**outro dispositivo**: VID `0xF055`, PID `0xA521`, página de uso `0xFF02`, com o mesmo número de série.

O PC manda um comando por vez e espera a resposta. São relatórios de 64 bytes, com o ID `0x01` no primeiro e números em
little-endian:

| Comando | Bytes a partir do 1 | O que faz |
|---|---|---|
| Informar | `1` | só responde |
| Começar | `2`, tamanho (4) | prepara para receber |
| Dados | `3`, posição (4), quantidade (1), até 56 bytes | em ordem, em múltiplos de 4 |
| Terminar | `4` | confere tudo e grava o começo do firmware |
| Abrir | `5` | reinicia com o firmware gravado |

| Byte da resposta | Conteúdo |
|---|---|
| 1 | o comando |
| 2 | `0` certo, `1` tamanho, `2` fora de ordem, `3` arquivo errado, `4` a memória não gravou, `5` comando desconhecido |
| 3 | versão do programa de atualização |
| 4 | `1` se há um firmware inteiro gravado |
| 5 a 8 | próxima posição esperada: se der `2`, continue dela |
| 9 a 12 | tamanho do que está chegando |
| 13 a 16 | maior firmware que cabe |
| 17 a 20 | versão do firmware gravado: 2.6.0 é `0x00020600` |

- O arquivo é o `firmware.bin` que o `pio run` gera. O cabeçalho dele está em `src/image.h`, e o aro confere antes de apagar o antigo.
- Na resposta de "Dados", os bytes 4 e 17 a 20 vêm zerados. Para saber o que está gravado, mande "Informar".
- Se nada chegar por 1 minuto e o firmware estiver inteiro, o aro volta ao normal sozinho.
- Exemplo pronto: `cmd_update` em `tools/testar_aro.py`.

## Notas para o app
- O PySide6 não tem acesso a HID. A biblioteca `hidapi` (`pip install hidapi`, `import hid`) funciona no Windows sem driver.
- `tools/testar_aro.py` é um exemplo completo e curto: abrir pela página de uso, mandar, juntar as linhas e tratar queda.
- A leitura com espera (`read(64, timeout)`) trava quem chama: use uma thread, ou um `QTimer` com espera zero.
- Toda escrita leva os 64 bytes, com o ID no primeiro.
- Pelo canal do OnTrack vão só `bright`, `ledrev`, os ajustes de espera e o teste. As cores vão pelo canal dos LEDs, acima.
