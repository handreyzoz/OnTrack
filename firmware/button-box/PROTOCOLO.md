# Protocolo da button box ↔ OnTrack

Como o app conversa com a button box (firmware desta pasta, versão 1.3.0). O caminho, o formato das mensagens e a atualização são
os mesmos do aro: veja "Formato" e "Atualização" em [`../aro-usb/PROTOCOLO.md`](../aro-usb/PROTOCOLO.md). Aqui está só o que muda.

## Como achar

| O quê | Valor |
|---|---|
| VID / PID | `0xF055` / `0xA540` (em `src/config.h`) |
| No modo de atualização | `0xF055` / `0xA541` |
| Marca do firmware | `OTX1` |
| Nome | `OnTrack Box` |

| Página de uso | Uso | Para quê |
|---|---|---|
| `0x0001` | `0x05` | controle de jogo: 32 botões e os eixos X e Y parados no centro |
| `0x0001` | `0x06` | teclado, para as teclas da tela |
| `0x000C` | `0x01` | música e volume, para as teclas da tela |
| `0xFF01` | `0x01` | **canal do OnTrack** |

## App → button box

| Mensagem | Resposta |
|---|---|
| `{"get":"info"}` | `info` |
| `{"get":"config"}` | `config` |
| `{"get":"state"}` | `state` |
| `{"set":{"back":20}}` | `config` com os valores que valeram |
| `{"app":1}` ou `{"app":0}` | nenhuma |
| `{"get":"keys"}` | 18 mensagens `key`, uma por tecla da tela |
| `{"key":[0,2,"wing",1,21,"DRS"]}` | `key`, com a tecla como ficou, ou `{"erro":"key"}` |
| `{"keys":"default"}` | as 18 `key`, já com as de fábrica |
| `{"t":[0,"Força"]}` ou `{"page":[1,0,1,450]}` | nenhuma: veja "A aba Ajustes" |
| `{"scene":1}` | nenhuma: veja "As telas da transmissão" |
| `{"update":1}` | `{"update":"ok"}`, e ela reinicia no modo de atualização |

`app` diz que o OnTrack está aberto e pronto para obedecer. O app manda `1` ao conectar e a cada 5 s, e `0` ao fechar. Com `0`, ou
depois de 12 s sem a mensagem, a button box volta para o jogo e o botão MODO para de funcionar: sem o app, nenhum botão fica sem dono.

## Button box → app

### `info`
```json
{"info":{"fw":"1.3.0","model":"box","name":"OnTrack Box","buttons":18,"encoders":2,"screen":1,"keys":18,"scenes":5,"boot":1}}
```
`screen`, `keys` e `scenes` só aparecem se há uma tela que o firmware conhece. `buttons` são os botões de verdade, sem as teclas da tela.

### `config`

| Ajuste | Faixa | Padrão | O que faz |
|---|---|---|---|
| `encms` | 10 a 200 | 50 | ms que cada clique de encoder fica apertado |
| `debounce` | 1 a 30 | 5 | ms de filtro contra trepidação dos botões |
| `back` | 0 a 60 | 10 | segundos sem mexer até o modo OnTrack voltar para o jogo, e a tela, dos Ajustes para as teclas. `0` não volta sozinho |
| `bright` | 10 a 100 | 80 | luz da tela, em %. Depois de 5 minutos sem uso, ou com o PC dormindo, um quarto disso |

### `state`
```json
{"state":{"btn":5,"mode":1,"own":4}}
```
A button box manda sozinha quando algo muda e a cada 5 s.
- `btn`: todos os botões apertados. O bit 0 é o botão 1. As teclas da tela não entram aqui.
- `mode`: `0` jogo, `1` OnTrack.
- `own`: os botões que são do OnTrack agora. **O app só obedece a estes**, e o jogo não os vê.

## O modo OnTrack
O botão MODO troca entre o jogo e o OnTrack. O jogo nunca vê o MODO, e ele não tem número.

Um botão é de quem o viu ser apertado, até soltar. No exemplo acima, o botão 1 já estava apertado quando o modo mudou e continua
com o jogo; o 3 foi apertado depois e é do OnTrack. Por isso, use o `own`, e não o `btn` com o `mode`.

## A tela
Embaixo ficam quatro abas: **Carro**, **Boxes** e **Atalhos**, de seis teclas cada, e **Ajustes**. As teclas são da button box:
funcionam sem o app, e em qualquer modo. Sem um PC ligado, ela mostra só o logo.

### `key`
```json
{"key":[0,2,"limit",1,21,"Limitador"]}
```
Aba (0 a 2), lugar (0 a 5, da esquerda para a direita e de cima para baixo), ícone, função, valor e nome. Ela grava sozinha 1,5 s
depois da última mudança.

| Função | Valor |
|---|---|
| 0: nada | 0. O lugar fica vazio na tela |
| 1: botão do controle de jogo | 1 a 32. De 1 a 18 são também os botões de verdade |
| 2: tecla do teclado | código HID da tecla, mais 256 vezes a soma de Ctrl (1), Shift (2), Alt (4) e Windows (8) |
| 3: música e volume | código HID de "consumer control" |
| 4: ajuste do OnTrack | 0 a 5, na ordem da aba Ajustes: abre a aba com ele aberto |
| 5: tela da transmissão | 0 a 4: Começando, Na pista, Já volto, Conversa e Encerramento (a partir do 1.3.0) |

- O ícone é um nome da lista em `ontrack/ui/box_icons.py`, de até 7 letras. Vazio ou desconhecido, o nome aparece grande no lugar dele.
- O nome tem até 24 bytes, que são 12 letras com acento. A mensagem inteira tem que caber num relatório.
- Um toque dura pelo menos 60 ms para o PC. Segurando o dedo, a tecla fica apertada.

### As telas da transmissão
Uma tecla com a função 5 não chega ao jogo nem ao teclado: ela manda `scene0` a `scene4` para o app, que troca a cena no OBS. O app conta
de volta o que está no ar, ao conectar e quando muda:
```json
{"scene":1}
```
De 0 a 4, a tecla daquela tela fica acesa. `-1`: o OBS está em outra cena. `-2`: o app não tem como trocar, e as teclas de tela ficam
apagadas, assim como sem o app. O toque é mandado mesmo assim, para o app dizer o que falta.

### A aba Ajustes
O app manda o conteúdo, e a button box desenha. Cada mensagem cabe num relatório, e só vai o que mudou. Ao conectar, vai tudo.
Sem o app (`app` em `0`, ou 12 s em silêncio), ela pede para abrir o OnTrack.

- `{"t":[lugar,"texto"]}`: 0 a 5, o nome dos ajustes; 6 a 11, o valor deles; 12, o nome do ajuste aberto; 13, o valor dele, grande; 14, o
  recado embaixo dele; 15 a 17, as linhas da lista; 18, o perfil da pergunta; 19, o recado no alto da lista. O que não couber termina em
  reticências.
- `{"page":[página,escolhido,liberado,mais]}`: a página é 0 os seis ajustes, 1 um ajuste aberto, 2 perfis ou 3 a pergunta "Usar este
  perfil?". `escolhido` é o ajuste ou a linha em destaque, ou -1. Com `liberado` em 0, o toque só mostra. Num ajuste aberto, `mais` é a
  barra, de 0 a 1000, ou -1 sem ela; nos perfis, 1 se a lista continua para cima, 2 para baixo e 3 para os dois lados.

O MODO leva para esta aba, e um botão do OnTrack também. Ao abrir a aba, ela começa sozinha pela página 0: **o app tem que mandar a
página de novo quando receber `tunes`, `open0` a `open5` ou a mudança do `mode`**, mesmo que para ele seja a mesma.

### `tap`
```json
{"tap":"up"}
```
Onde tocaram: `tunes` (a aba), `tune0` a `tune5` (um dos seis), `open0` a `open5` (uma tecla que abre um ajuste), `scene0` a
`scene4` (uma tecla que põe uma tela da transmissão no ar), `back`, `down`, `up`,
`use`, `row0` a `row2`, `prev`, `next` e `no`. Segurando o dedo no − ou no +, chegam até 10 `down+` ou `up+`. **O app confere de novo se
o toque está liberado.** Trocar de tela da transmissão vale sempre, também com o carro na pista.

## Numeração dos botões

| Botões | Origem |
|---|---|
| 1 a 12 | os 12 botões |
| 13, 14 | clique dos encoders 1 e 2 |
| 15, 16 | encoder 1: anti-horário, horário |
| 17, 18 | encoder 2: anti-horário, horário |
| 19 a 30 | as teclas das abas Carro e Boxes, de fábrica |
| 31, 32 | livres para as teclas da tela |

## Atualização
Os comandos são os do aro. Só muda o tempo: esta placa apaga a memória em blocos grandes e pode ficar até **2 s** sem responder.
Espere pelo menos 5 s por resposta.
