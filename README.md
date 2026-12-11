<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="marca/logo/ontrack-logo-fundo-escuro.svg">
    <img alt="OnTrack" src="marca/logo/ontrack-logo-fundo-claro.svg" width="420">
  </picture>
</p>
<p align="center">Configurador para volantes OpenFFBoard</p>

Configurador bonito e direto ao ponto para volantes Direct Drive com **OpenFFBoard** (driver TMC4671).
Ele não substitui o firmware: conversa com a placa pelo mesmo protocolo USB do configurador oficial,
mas mostra só o que importa no dia a dia.

![Painel](docs/painel.png)

## O que tem
- **Painel ao vivo**: volante estilo fórmula que gira com o real (a tela mostra ângulo e torque, os LEDs de cima acendem com o torque e os das laterais na parada de emergência), torque, gráfico dos últimos segundos, corrente, temperatura, tensão e estado do FFB.
- **Força e rotação**: força máxima (em % e ampères), rotação com atalhos (360°, 540°, 900°, 1080°), força dos efeitos do jogo, curva de força, limite de velocidade, rigidez do batente, inverter direção.
- **Efeitos**: mola sem jogo, amortecimento, atrito e inércia do volante, e o ganho de cada efeito do jogo.
- **Filtros**: filtro da força constante, filtros dos efeitos condicionais (padrão ou personalizado) e filtro de torque do TMC4671.
- **Perfis**: um por jogo, aplicados com um clique. Importa o `profiles.json` do configurador oficial.
- **Gravar na placa** (Ctrl+S) e **Parar motor** sempre à mão no topo.
- **Modo demonstração** para ver tudo sem o volante: `OnTrack.exe --demo`.
- **Atualizar app** no rodapé da barra lateral: procura uma versão nova, baixa e instala sozinho.

Clique no valor de qualquer ajuste para digitar um número exato. O ícone ↺ volta ao padrão do firmware.
Os ajustes valem na hora; para continuarem depois de desligar a placa, use **Gravar na placa**.

| Força e rotação | Perfis |
|---|---|
| ![Força](docs/forca.png) | ![Perfis](docs/perfis.png) |

## Identidade visual
Logo, ícone, cores, tela de início e animação ficam em [`marca/`](marca/README.md).
Ao abrir, o app mostra a tela de início com a arte da versão enquanto carrega:

![Tela de início](docs/inicio.png)

## Instalar
Baixe o `OnTrack-Setup.exe` do último release, na página **Releases** do repositório, e execute.
Depois disso, o botão **Atualizar app** traz as versões novas.

Feche o configurador oficial antes de abrir este: só um programa pode usar a porta da placa por vez.

## Atualizações
O botão **Atualizar app** consulta o último *release* do GitHub (sem login, então o repositório precisa ser público),
compara com a versão instalada, baixa o `OnTrack-Setup.exe` anexado ao release, confere o arquivo e instala
em modo silencioso. O app fecha antes e abre de novo sozinho quando a instalação termina.

Para publicar uma versão:
1. Suba o número em `ontrack/__init__.py` (por exemplo `0.3.0`) e leve isso para a `main`.
2. Crie a tag na `main` e envie: `git tag v0.3.0` e depois `git push origin v0.3.0`.

O CI roda os testes, gera o instalador e publica o release `v0.3.0` com o `OnTrack-Setup.exe` anexado.
Se a tag não bater com o número de `ontrack/__init__.py`, ele para sem publicar.

Rodando pelo código (`python main.py`), o botão só avisa que há versão nova; atualize com `git pull`.

## Compatibilidade
Feito e conferido com o firmware OpenFFBoard **v1.17**, modo FFB Wheel e driver TMC4671.
Opções que o firmware não conhecer aparecem como "não disponível" em vez de quebrar.
Configurações de hardware (motor, encoder, PID, calibração) continuam no configurador oficial.

## Rodar do código
```
pip install -r requirements.txt
python main.py          # procura o volante
python main.py --demo   # placa simulada
```
Testes: `python -m unittest discover -s tests -t .`

No VS Code, rode a tarefa **Criar ambiente (.venv) e instalar dependências** (Terminal → Run Task) uma vez;
depois o F5 abre o app e os testes aparecem na aba Testing.

Para gerar o `.exe` e o instalador no Windows, dê dois cliques em `build.bat` (precisa do Python e, para o instalador, do [Inno Setup 6](https://jrsoftware.org/isinfo.php)).
