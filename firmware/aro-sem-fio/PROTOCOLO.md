# Protocolo do aro sem fio ↔ OnTrack

Como o app conversa com o aro sem fio (firmware desta pasta, versão 1.0.0).
É separado de tudo do OpenFFBoard: o aro não passa pela USB da base, e `ontrack/board.py` e
`ontrack/protocol.py` não participam.

O aro tem dois papéis no Bluetooth:
- **Controle de jogo (HID):** os jogos veem um controle à parte, com até 32 botões e os eixos Rx e Ry
  (embreagem). O Windows conecta sozinho depois de pareado.
- **Serviço do OnTrack:** informações, estado ao vivo e ajustes, descritos abaixo.

## Como achar o aro

| O quê | Valor |
|---|---|
| Serviço do OnTrack (no anúncio) | `0a900001-8982-49cf-a849-7882e58ae2f4` |
| Nome (na resposta ao scan) | `OnTrack Aro` (o usuário pode mudar em `config.h`) |
| Aparência | `0x03C4` (gamepad), com o serviço HID `0x1812` |
| Controle no Windows | VID `0xE502`, PID `0xA1A0` |

O aro continua anunciando, a cada 100 a 200 ms, mesmo com o Windows já conectado nele.
Assim um scan BLE sempre acha o aro ligado. O app usa a conexão que o Windows já mantém e não precisa parear de novo.

## Serviço

| Característica | UUID | Propriedades | Direção |
|---|---|---|---|
| RX | `0a900002-8982-49cf-a849-7882e58ae2f4` | write, write without response | app → aro |
| TX | `0a900003-8982-49cf-a849-7882e58ae2f4` | notify | aro → app |

Nenhuma das duas exige criptografia.
**Assinar o TX liga o estado ao vivo** (veja `state`), e cancelar a assinatura desliga.

## Formato

- Uma mensagem JSON (UTF-8) por linha, terminada em `\n`.
- O app pode quebrar uma linha em várias escritas no RX: o aro junta tudo até o `\n`.
- O aro quebra as notificações no tamanho do MTU menos 3 (ele pede MTU de 185).
  **O app precisa juntar os pedaços e separar por `\n`.**
- Linha com mais de 255 bytes é descartada.
- As mesmas mensagens funcionam pela USB (serial a 115200), para testar no Monitor Serial.

## App → aro

| Mensagem | Resposta |
|---|---|
| `{"get":"info"}` | `info` |
| `{"get":"config"}` | `config` |
| `{"get":"state"}` | `state` |
| `{"set":{"bite":45,"clutchmode":3}}` | `config` com os valores que valeram |
| `{"cal":"start"}` | `{"cal":"ok"}` |
| `{"cal":"done"}` | `{"cal":"ok"}`, ou `{"cal":"erro"}` se uma borboleta não foi puxada até o fim (fica a calibração antiga) |
| `{"cal":"cancel"}` | `{"cal":"ok"}` |
| `{"live":true}` / `{"live":false}` | `state` (quando liga) |

- `live` só é necessário pela USB. Pelo Bluetooth, assinar o TX já liga.
- Num `set`, chave desconhecida é ignorada e valor fora da faixa vai para o limite. O `config` de volta mostra o que valeu.
- Erros:
  - JSON inválido: `{"erro":"json"}`
  - `get` de algo que não existe: `{"erro":"get"}`
  - nenhuma chave conhecida: `{"erro":"desconhecido"}`

## Aro → app

### `info`
```json
{"info":{"fw":"1.0.0","model":"formula","name":"OnTrack Aro","buttons":11,"clutch":0}}
```
| Campo | Significado |
|---|---|
| `fw` | versão do firmware (semver). Mudança no primeiro número = protocolo incompatível. |
| `model` | modelo do aro. O app escolhe por ele a foto e onde ficam os botões nela. |
| `name` | nome do Bluetooth |
| `buttons` | quantos botões estão montados (no máximo 32) |
| `clutch` | quantas borboletas analógicas estão montadas (0 a 2) |

### `config`
```json
{"config":{"clutchmode":0,"bite":40,"deadzone":3,"encms":50,"sleep":10}}
```
| Chave | Faixa | Padrão | Significado |
|---|---|---|---|
| `clutchmode` | 0–3 | 0 | 0 desligada · 1 separadas (esquerda no Rx, direita no Ry) · 2 juntas (a mais puxada, no Rx) · 3 ponto de patinação (Rx = maior entre a esquerda e a direita × `bite`%) |
| `bite` | 0–100 | 40 | % até onde a borboleta direita vai no modo 3 |
| `deadzone` | 0–20 | 3 | % de folga nas duas pontas de cada borboleta |
| `encms` | 10–200 | 50 | ms que cada clique de encoder fica apertado |
| `sleep` | 0–60 | 10 | minutos sem uso até o aro dormir (0 = nunca) |

O aro grava os ajustes na própria memória 1,5 s depois da última mudança. Não existe comando de "gravar".

### `state`
```json
{"state":{"btn":5,"clutch":[250,0],"axes":[250,0],"bat":82,"mv":3980}}
```
| Campo | Significado |
|---|---|
| `btn` | botões apertados. O bit 0 é o botão 1, na mesma numeração do Windows e dos jogos. |
| `clutch` | `[esquerda, direita]` de 0 a 1000, já com calibração e zona morta |
| `axes` | `[Rx, Ry]` de 0 a 1000: o que o jogo recebe |
| `bat` | bateria de 0 a 100, ou -1 quando o aro não mede |
| `mv` | tensão da bateria em mV (0 quando o aro não mede) |

Com o estado ao vivo ligado, o aro manda `state`:
- na hora em que um botão muda;
- quando uma borboleta muda 0,5% ou chega a 0% ou 100%.
  É no máximo 20 vezes por segundo, e só se `clutchmode` não for 0 ou se estiver calibrando.
- logo depois de o app assinar o TX;
- a cada 5 s, mesmo sem mudança (para a bateria).

### Avisos
- `{"aviso":"dormindo"}`: o aro vai dormir e a conexão cai em seguida.
  - Ele acorda pelo botão 1 (borboleta de subir marcha).
  - Quando volta, o Windows reconecta sozinho.
- `{"aviso":"pareamentos apagados"}`: só pela USB, ao ligar segurando os botões 1 e 2.

## Numeração dos botões (montagem atual)

| Botões | Origem |
|---|---|
| 1, 2 | borboletas de câmbio (1 sobe, 2 desce) |
| 3 a 8 | 6 botões |
| 9 | clique do encoder |
| 10 | giro do encoder no sentido horário |
| 11 | giro do encoder no sentido anti-horário |

Nesta montagem não há borboletas de embreagem (`info.clutch` = 0), e a bateria é medida (18650).
A montagem muda em `config.h`, e `info.buttons` diz o total.
Quais botões ficam em que ponto da foto de cada `model` é decisão do app.

## Exemplo
```
app → {"get":"info"}
aro ← {"info":{"fw":"1.0.0","model":"formula","name":"OnTrack Aro","buttons":11,"clutch":0}}
app → {"get":"config"}
aro ← {"config":{"clutchmode":0,"bite":40,"deadzone":3,"encms":50,"sleep":10}}
aro ← {"state":{"btn":0,"clutch":[0,0],"axes":[0,0],"bat":82,"mv":3980}}
aro ← {"state":{"btn":1,"clutch":[0,0],"axes":[0,0],"bat":82,"mv":3980}}      (borboleta de subir marcha)
app → {"set":{"clutchmode":3}}
aro ← {"config":{"clutchmode":3,"bite":40,"deadzone":3,"encms":50,"sleep":10}}
```

## Notas para o app

### Teste no Windows (17/12/2026)
Ambiente: Windows 11, adaptador Realtek Bluetooth 5.0, aro já pareado e aparecendo como
"Controlador de jogo compatível com HID".

- **`bleak` 3.1.0 funcionou.**
  - Achou o aro pelo UUID do serviço em 0,6 s e conectou em 0,8 s, com MTU 185.
  - Assinar o TX trouxe um `state` na hora, e `get` `info`, `config` e `state` responderam.
- **`QtBluetooth` do PySide6 6.8.1 travou.**
  - Acha o aro (`QBluetoothDeviceDiscoveryAgent`), conecta e lista os serviços, inclusive o `0a900001-…`.
  - Depois trava em `QLowEnergyService.discoverDetails()` e não volta nunca, mesmo com `SkipValueDiscovery`.
  - Ao fechar, o processo fica preso esperando a thread interna do Qt.

Como o firmware respondeu certo pela `bleak`, o problema está no backend Windows do QtBluetooth, não no aro.
A escolha da biblioteca fica com o app. A `bleak` usa asyncio: rodar numa thread própria, ou usar `qasync`,
evita travar a interface.

### Detalhes
- Para achar o aro: filtre pelo UUID do serviço `0a900001-…` nos anúncios. O nome vem na resposta de scan
  e pode chegar vazio (a `bleak` devolveu `None`). Use o `info.name` depois de conectar.
- Para receber as notificações: ative as notificações do TX (`start_notify` na `bleak`; no Qt, escrever
  `01 00` no descritor `0x2902`).
- Escreva no RX sem resposta (`response=False` na `bleak`), uma ou mais linhas terminadas em `\n`.
- O aro continua anunciando enquanto está conectado ao Windows (veja "Como achar o aro").
- Se for usar o QtBluetooth: `QBluetoothUuid` não aceita texto; use `QBluetoothUuid(QUuid("0a900001-..."))`.
