<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="marca/logo/ontrack-logo-fundo-escuro.svg">
    <img alt="OnTrack" src="marca/logo/ontrack-logo-fundo-claro.svg" width="420">
  </picture>
</p>
<p align="center">Central dos seus equipamentos de sim racing</p>

O OnTrack é um app para Windows que reúne a base, os aros, o iFlag e a button box do simulador num lugar só.
Ligue um equipamento no USB e ele aparece sozinho, com foto, estado e telas próprias.
Abra um jogo e o OnTrack também reconhece: mostra a telemetria ao vivo, acende o aro e o iFlag e aplica o perfil daquele jogo.
E para quem transmite, ele monta as telas da live no OBS.

![Início, com a base, os aros, o iFlag e a button box](docs/inicio.png)

| Equipamento | O que dá para fazer |
|---|---|
| **Base OpenFFBoard** (Direct Drive com TMC4671) | painel ao vivo, força, rotação, efeitos, filtros e perfis |
| **Aro OnTrack** ([projeto próprio](firmware/aro-usb/README.md), com STM32) | botões ao vivo, LEDs e atualização do firmware |
| **Pokornyi F499 e HYP-R** | reconhecimento e teste de botões, só leitura |
| **iFlag OnTrack** ([projeto próprio](firmware/iflag/README.md), com STM32) | brilho, espera, posição da imagem, teste e atualização do firmware |
| **Button box OnTrack** ([projeto próprio](firmware/button-box/README.md), com STM32) | tela de toque com teclas à sua escolha, os ajustes do OnTrack sem sair do jogo e atualização do firmware |

## Base OpenFFBoard
O app não substitui o firmware da placa: conversa com ela pelo mesmo protocolo USB do configurador oficial,
mas mostra só o que importa no dia a dia.

![Painel da base](docs/painel.png)

- **Painel ao vivo**: a foto do aro que está ligado gira junto com o real e mostra o ângulo. Sem nenhum aro, aparece o servo, com o eixo girando. Tem também torque, gráfico dos últimos segundos, corrente, temperatura, tensão e estado do force feedback.
- **Força e rotação**: força máxima (em % e ampères), rotação com atalhos (360°, 540°, 900°, 1080°), força dos efeitos do jogo, curva de força, limite de velocidade, rigidez do batente e inverter direção.
- **Efeitos**: mola sem jogo, amortecimento, atrito e inércia do volante, e o ganho de cada efeito do jogo.
- **Filtros**: filtro da força constante, filtros dos efeitos condicionais (padrão ou personalizado) e filtro de torque do TMC4671.
- **Atalhos**: troque a rotação sem sair do jogo, com um aviso por cima dele (veja abaixo).
- **Perfis**: um por jogo, com os ajustes da base e do aro OnTrack, aplicados com um clique ou sozinhos quando o jogo abre. Importa o `profiles.json` do configurador oficial.
- **Gravar na placa** (Ctrl+S) e **Parar motor** sempre à mão no topo.

Clique no valor de qualquer ajuste para digitar um número exato. O ícone ↺ volta ao padrão do firmware.
Os ajustes da base valem na hora; para continuarem depois de desligar a placa, use **Gravar na placa**.

| Força e rotação | Perfis |
|---|---|
| ![Força e rotação](docs/forca.png) | ![Perfis](docs/perfis.png) |

### Trocar a rotação sem sair do jogo
<p align="center"><img alt="O aviso que aparece por cima do jogo" src="docs/aviso.png" width="240"></p>

Um atalho anda por uma lista de rotações que você escolhe (360°, 540°, 900°…), e o aviso mostra a nova por 2 segundos.

- **O atalho** pode ser um botão do aro, uma combinação (segurar um encoder e girar o outro, por exemplo) ou uma tecla. Vale para o aro OnTrack, o F499 e o HYP-R.
- **O jogo também recebe os botões do aro.** Só o aro OnTrack consegue esconder dele as combinações, com o firmware 2.7.0 ou mais novo.
- **O aviso** precisa do jogo em janela sem borda. Em tela cheia exclusiva e em óculos VR ele não aparece.
- **O jogo não fica sabendo da troca.** Para o volante da tela continuar igual ao seu, mude a rotação nele também. E troque na reta: com o volante virado, a direção do carro dá um salto.

![Atalhos](docs/atalhos.png)

## Jogos
O app reconhece o jogo aberto e lê a telemetria direto dele, sem precisar do SimHub: giro, marcha, velocidade, bandeira, carro e pista.

![Jogos, com a telemetria ao vivo e o perfil de cada jogo](docs/jogos.png)

**Um perfil para cada jogo.** Escolha um perfil salvo, ou crie um com os ajustes de agora, e ele entra sozinho quando o jogo abre, na base e no aro OnTrack.
Depois disso, o que você mudar durante o jogo fica como você deixou. Os ajustes do perfil não são gravados na placa.

| Jogo | O que precisa |
|---|---|
| Assetto Corsa EVO, Assetto Corsa, Le Mans Ultimate e iRacing | nada, é só abrir |
| Automobilista 2 | nas opções do jogo, **Shared Memory** em **Project CARS 2** |
| Euro Truck Simulator 2 | o plugin [scs-sdk-plugin](https://github.com/RenCloud/scs-sdk-plugin/releases): copie o `scs-telemetry.dll` (Win64) para a pasta `bin\win_x64\plugins` do jogo |
| Counter-Strike 2 | um arquivo de configuração, que o app coloca na pasta do jogo (veja [abaixo](#counter-strike-2)) |

O OnTrack só lê: não muda nada no jogo. A única exceção é esse arquivo do Counter-Strike 2, que só entra se você pedir.

### Uma rotação para cada carro
Ligue a opção na tela **Jogos** e mude a rotação com o carro na pista, pelo atalho do volante ou pelo app. O OnTrack guarda para aquele carro, e ela volta sozinha quando você entrar nele de novo.

![Rotação de cada carro, com a lista do que foi guardado](docs/carros.png)

- **No Le Mans Ultimate** não precisa escolher: vale a rotação que o jogo informa para cada carro. Se você mudar, vale a sua.
- **Só troca com o carro devagar**, abaixo de 20 km/h, e com o volante dentro da nova rotação.
- **Ao fechar o jogo**, volta a rotação que estava antes. Nada disso é gravado na placa.
- **Se o jogo pede a rotação do volante** nas opções dele, como o Assetto Corsa, ele mesmo já adapta cada carro: deixe a base sempre com a mesma.

### Luzes do aro e do iFlag
Na pista, o aro OnTrack mostra a barra de giro e pisca em azul na hora de trocar a marcha. O iFlag mostra a marcha, as bandeiras e se há um carro do seu lado.
Você escolhe em que giro a barra começa e em que giro ela avisa a troca.

![Luzes, com quem manda nelas e a prévia ao vivo](docs/luzes.png)

- **Automático**: o OnTrack acende os dois, e dá lugar ao SimHub enquanto ele estiver aberto.
- **OnTrack**: para quem usa o SimHub para outras coisas ao mesmo tempo. Desligue nele o aro e o iFlag.
- **SimHub**: o OnTrack não acende nada.

**Carro do lado.** A borda esquerda ou direita do iFlag acende em laranja enquanto houver um carro ali, sem esconder a marcha.
Funciona no Assetto Corsa EVO, no Le Mans Ultimate, no Automobilista 2 e no iRacing. O Assetto Corsa e o Euro Truck Simulator 2 não dizem onde estão os outros.

### Counter-Strike 2
No CS2, o iFlag mostra a sua vida em número, do verde ao vermelho, e o aro mostra a munição do pente. Por cima, aparece o que acontecer na partida:

![As luzes do aro e do iFlag em cada momento da partida](docs/cs2.png)

| Na partida | iFlag | Aro |
|---|---|---|
| Pouca munição | | o que resta pisca em vermelho |
| Cegado por uma flash | branco, sumindo junto com o efeito | igual |
| Pegando fogo | chamas | laranja |
| Kill | uma caveira | um pulso branco |
| Bomba plantada | pisca em vermelho | igual |
| Fim do round | verde se o seu time ganhou, vermelho se perdeu | igual |

Para ligar, abra a tela **Jogos**, clique em **Colocar arquivo** na parte **Counter-Strike 2** e abra o jogo de novo.
O arquivo se chama `gamestate_integration_ontrack.cfg` e usa um recurso da própria Valve, o Game State Integration: é o jogo que manda os dados, só para este PC, e o OnTrack não lê a memória dele. O botão **Tirar arquivo** desfaz.

- **A bomba não tem contagem.** Quem usa este recurso relata que o jogo atrasa o aviso em até uns 2 segundos, então um cronômetro ficaria errado.
- **Depois que você morre**, a vida e a munição se apagam, porque o jogo passa a mandar as de quem você está assistindo. A bomba e o resultado continuam.

## Transmissão no OBS
As telas da sua live no YouTube, prontas: o OnTrack cria cinco cenas no OBS, com o nome do canal, a câmera, o chat e a corrida de agora.

![As cinco telas: Começando, Na pista, Já volto, Conversa e Encerramento](docs/transmissao-telas.png)

**Uma vez só:**
1. No OBS, abra **Ferramentas**, **Configurações do servidor WebSocket**, marque **Ativar servidor WebSocket** e confirme.
2. No OnTrack, abra **Transmissão**, escolha a câmera e o jogo entre as fontes que você já tem no OBS e clique em **Montar no OBS**.

**A cada live:** cole o link dela no OnTrack, e o chat aparece nas telas. Para trocar de tela, use a button box ou troque de cena no OBS.

![Transmissão, com o OBS montado](docs/transmissao.png)

- **As suas cenas ficam como estão.** O OnTrack só mexe nas que têm o nome dele na frente, e **Tirar do OBS** desfaz tudo.
- **Na pista**, escolha o canto da câmera e do chat, e o que aparece. O OBS acompanha na hora.
- **A captura automática** pega o jogo em tela cheia ou em janela sem borda. Se ela não pegar o seu, escolha uma captura que você já usa.
- **Com o OnTrack fechado**, as telas continuam funcionando, com o nome do canal e o chat. Só o jogo, a pista e o carro somem do rodapé.
- **Na button box**, aperte **MODO** e um dos botões 7 a 11, ou ponha as telas nas teclas da tela dela, onde um toque basta e a que está no ar fica acesa.
- **A contagem** recomeça quando a live começa. No zero aparece a luz verde, e a tela Na pista entra sozinha. Isso precisa do OnTrack aberto e dá para desligar.
- **No Já volto**, o microfone continua ligado: silencie no OBS.
- **O chat** é a página do próprio YouTube com outro visual, sem precisar de login. Super Chat e novos membros ainda aparecem com o visual do YouTube, e se ele mudar a página, o visual pode precisar de uma atualização do OnTrack.

## Aro OnTrack
Aro com USB próprio, feito com uma Blue Pill (STM32): 2 borboletas, 4 botões, 2 encoders e 10 LEDs de RPM.
As peças, as ligações e o firmware estão em [`firmware/aro-usb/`](firmware/aro-usb/README.md).

![Botões do aro ao vivo](docs/aro-botoes.png)

- **Botões**: cada um acende na foto quando é apertado, com o mesmo número que o jogo vê.
- **LEDs**: brilho, ordem, teste e a animação que aparece quando não há jogo (13 opções, como cometa, fogo, largada e conta-giros, ou apagado). Durante o jogo, eles mostram o giro (veja [Jogos](#jogos)).
- **Firmware**: o app avisa quando tem uma versão mais nova e grava com um clique, pelo próprio cabo USB. Se o cabo soltar no meio, é só ligar de novo e repetir.

Os ajustes ficam gravados no próprio aro.

| LEDs | Firmware |
|---|---|
| ![LEDs do aro](docs/aro-leds.png) | ![Firmware do aro](docs/aro-firmware.png) |

## Pokornyi F499 e HYP-R
O app reconhece os dois e mostra os botões e eixos ao vivo, com os mesmos números do jogo.
É só leitura: o OnTrack não grava nada neles nem mexe no firmware, e só lê o aro enquanto a tela de botões está aberta ou se um botão dele for atalho.

## iFlag OnTrack
Painel de LEDs 8x8 com as bandeiras, as marchas e o aviso de carro do lado, feito com uma Blue Pill (STM32).
As peças, as ligações, o firmware e o perfil do SimHub estão em [`firmware/iflag/`](firmware/iflag/README.md).

- **LEDs**: brilho, teste e o que aparece sem jogo (13 opções, como a bandeira da logo da OnTrack, um carro na pista e a cobrinha, ou apagado). A escolha fica gravada no iFlag: ao ligar, ela aparece sem nada aberto no PC.
- **Posição**: gira e espelha a imagem, para o painel poder ser montado de qualquer lado.
- **Firmware**: atualiza pelo próprio cabo USB, como o aro.

Durante o jogo, as imagens são do OnTrack ou do SimHub (veja [Jogos](#jogos)).

| LEDs | Posição |
|---|---|
| ![LEDs do iFlag](docs/iflag-leds.png) | ![Posição da imagem no iFlag](docs/iflag-posicao.png) |

## Button box OnTrack
Caixa de botões USB com tela de toque: 12 botões, 2 encoders e o botão **MODO**, feita com uma placa STM32_F4VE.
As peças, as ligações e o firmware estão em [`firmware/button-box/`](firmware/button-box/README.md).

![As quatro abas da tela: Carro, Boxes, Atalhos e Ajustes](docs/box-telas.png)

- **Carro e Boxes**: doze teclas que o jogo vê como botões do controle. No jogo, escolha a função e toque na tecla.
- **Atalhos**: gravar, foto, microfone, música e volume. Chegam ao PC como as teclas de um teclado, então valem também para o OBS e o Discord.
- **Ajustes**: força, rotação, efeitos, perfil e o brilho do aro e do iFlag, com − e +.

As três primeiras abas funcionam até com o OnTrack fechado. Na aba **Tela** do app você escolhe o nome, o ícone e o que cada tecla faz, e a escolha fica gravada na placa.
Uma tecla também pode trocar a tela da [transmissão no OBS](#transmissão-no-obs), com o OnTrack aberto.

![Aba Tela, com o editor das teclas](docs/box-tela.png)

**O botão MODO** faz os botões e os encoders comandarem o OnTrack, e o jogo não vê nada: o encoder 1 escolhe o ajuste e o 2 muda o valor, com um aviso por cima do jogo.
Aperte de novo para voltar. Sem mexer por 10 segundos, ela volta sozinha.

- **Com o carro na pista**, o toque não muda nenhum ajuste antes do MODO, para um esbarrão não mudar a força.
- **Um perfil** só entra depois de confirmar.
- **As telas da transmissão** ficam nos botões 7 a 11, e você pode mudar.
- **O que mudar na base** vale na hora. Para continuar depois de desligar, use **Gravar na placa**.

| Botões | Modo OnTrack |
|---|---|
| ![Botões da button box](docs/box-botoes.png) | ![O que cada botão faz no modo OnTrack](docs/box-modo.png) |

## Instalar
Baixe o `OnTrack-Setup.exe` do último release, na página **Releases** do repositório, e execute.
Depois disso, o botão **Atualizar app**, no pé da barra lateral, traz as versões novas.

Feche o configurador oficial do OpenFFBoard antes de abrir este: só um programa pode usar a porta da placa por vez.

Para ver o app sem ter os equipamentos, abra com `OnTrack.exe --demo`: a base, o aro, o iFlag e a button box OnTrack são simulados.

## Atualizações
O botão **Atualizar app** consulta o último *release* do GitHub (sem login, então o repositório precisa ser público),
compara com a versão instalada, baixa o `OnTrack-Setup.exe` anexado ao release, confere o arquivo e instala
em modo silencioso. O app fecha antes e abre de novo sozinho quando a instalação termina.

## Compatibilidade
- **Base**: feito e conferido com o firmware OpenFFBoard **v1.17**, modo FFB Wheel e driver TMC4671. Opções que o firmware não conhecer aparecem como "não disponível" em vez de quebrar. Configurações de hardware (motor, encoder, PID, calibração) continuam no configurador oficial.
- **Aro OnTrack**: para atualizar pelo app, o aro precisa do firmware 2.6.0 ou mais novo. Com um mais antigo, grave uma vez com o ST-Link. A partir do 2.7.0, ele esconde do jogo as combinações usadas como atalho, e a partir do 2.8.0 tem todas as animações de espera. No iFlag, elas chegam no 1.1.0, e a da OnTrack, no 1.2.0.
- **Button box OnTrack**: as teclas que trocam a tela da transmissão pedem o firmware 1.3.0. Atualize na aba **Firmware** dela.

## Identidade visual
Logo, ícone, cores, tela de início e animação ficam em [`marca/`](marca/README.md).
Ao abrir, o app mostra a tela de início com a arte da versão enquanto carrega:

![Tela de início](docs/abertura.png)

---
Projeto pessoal e não comercial, sem ligação com o OpenFFBoard nem com a Pokornyi Engineering.
