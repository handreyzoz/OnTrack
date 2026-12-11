# Marca OnTrack

Logo, ícone, tela de início e animação do OnTrack. Os SVGs têm o texto já convertido em contorno:
abrem iguais em qualquer lugar (navegador, Qt/`QSvgRenderer`, editores) sem precisar da fonte instalada.

```
marca/
├── logo/
│   ├── ontrack-logo-fundo-escuro.svg / .png   letras brancas (uso principal)
│   ├── ontrack-logo-fundo-claro.svg / .png    letras pretas
│   ├── ontrack-icone.svg                      ícone "OT" (quadrado arredondado)
│   └── ontrack-icone-512.png / -256.png
├── splash/
│   ├── tela-inicio.html                       tela de início da versão atual (abra no navegador)
│   ├── frases-carregamento.txt                frases engraçadas sorteadas na linha de status
│   └── artes/0.2.1.jpg                        arte da 0.2.1
└── animacao/
    └── largada.html                           animação "Largada" em loop
```

## Cores

| Uso | Cor |
|---|---|
| Vermelho (primeira coluna do quadriculado, destaques) | `#E10600` |
| Preto | `#0E0E0E` |
| Branco | `#FFFFFF` |
| Fundo do app e da tela de início | `#0D0F13` |

## Logo

- Nome em **Saira Black Italic** (Google Fonts, licença OFL), em caixa alta.
- À direita, um quadriculado de 7 colunas × 4 linhas que se desfaz: a primeira coluna é vermelha e cheia,
  e cada coluna seguinte fica menor e mais transparente (tamanho 100%, 85%, 70%, 56%, 43%, 31%, 22%).
- Os quadrados seguem a inclinação do itálico (12°).
- Em fundo escuro use `fundo-escuro`; em fundo claro, `fundo-claro`. Não mude as cores nem a ordem do quadriculado.
- Abaixo de ~32 px de altura, prefira o ícone.

## Ícone

`OT` com o mesmo quadriculado, em quadrado preto de cantos arredondados (raio 26 em 120).
Em 28 px o quadriculado some e o que se lê é o `OT`. O `ontrack.ico` do app ainda é o antigo.

## Tela de início

Janela sem moldura de **900 × 520 px**, cantos arredondados de 10 px, fundo `#0D0F13`.

- **Esquerda** (460 px, margens 64 / 48 / 48 / 56 px): logo com 270 px de largura e, logo abaixo,
  "Configurador para volantes OpenFFBoard". No pé da coluna, nesta ordem:
  1. "© 2026 OnTrack. Todos os direitos reservados." e "Avisos legais e mais detalhes na tela Sobre." (12 px);
  2. status do carregamento ("Iniciando aplicativo…") com três quadradinhos piscando (12 px);
  3. "Versão X.Y.Z" (11 px, `#8C95A8`).
- **Direita**: arte da versão em **440 × 520 px**, encostada no topo, na base e na direita.
  Entregue a arte em **880 × 1040 px** para telas de alta resolução. Se a imagem tiver outra proporção,
  ela é cortada para preencher o espaço (na 0.2.1 o corte tira a sobra de baixo).

### Arte nova a cada versão

Salve a imagem em `splash/artes/<versão>.jpg` (ex.: `0.3.0.jpg`). A tela não mostra crédito da arte.

### Frases de carregamento

A tela de início é mais apresentação do que carregamento: em vez de nomes de arquivo, a linha de status
mostra frases engraçadas do mundo das corridas, sorteadas de `splash/frases-carregamento.txt`
(uma por linha; `#` é comentário). As frases depois de `# [fim]` aparecem só no final, quando o app abre.

- Troca de frase a cada ~0,8 s, com um fade curto; nenhuma repete na mesma abertura.
- Evite repetir as frases da abertura anterior.
- Mantenha cada frase com até ~50 caracteres, para caber em uma linha.

## Animação "Largada"

Ciclo de **2,6 s**, em loop enquanto o app carrega:

| Tempo | O que acontece |
|---|---|
| 0,08 s → 0,31 s | o nome entra pela esquerda (de −150 px), passa 8 px do ponto final e volta até 0,44 s |
| 0,08 s → 0,49 s | três traços de velocidade (branco, vermelho, branco) cruzam atrás do nome |
| 0,29 s → 0,55 s | o quadriculado aparece, uma coluna a cada 35 ms, vindo 24 px da esquerda |
| até 2,13 s | logo parado |
| 2,13 s → 2,39 s | logo e quadriculado saem 70 px para a direita, apagando |

Curva da entrada: `cubic-bezier(.15, .85, .3, 1)`. Com "reduzir movimento" ligado no sistema, o logo aparece parado.

### No app (PySide6)

Tudo isso dá para fazer só com o Qt, sem dependência nova: uma janela sem moldura
(`Qt.FramelessWindowHint | Qt.SplashScreen`) desenhada com `QPainter`, o logo via `QSvgRenderer`
(`ontrack-logo-fundo-escuro.svg`), a arte com `QPixmap` e a entrada animada com `QVariantAnimation`
(posição e opacidade). Lembre de incluir a pasta `marca/` no `--add-data` do PyInstaller
(`build.bat` e `.github/workflows/build.yml`).
