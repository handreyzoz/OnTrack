"""Os jogos que o OnTrack reconhece: o nome, o programa de cada um e como ele publica a telemetria."""

from dataclasses import dataclass

from . import counter_strike, readers


@dataclass(frozen=True)
class Game:
    key: str
    name: str
    programs: tuple[str, ...]            # em minúsculas
    reader: type[readers.Reader]
    hint: str                            # o que fazer se o jogo está aberto e a telemetria não chega
    waiting: str = "você entrar na pista"        # o que falta para as luzes acenderem


GAMES = (
    Game("ace", "Assetto Corsa EVO", ("assettocorsaevo.exe",), readers.AssettoCorsaEvo,
         "Ela começa quando você entra numa sessão."),
    Game("lmu", "Le Mans Ultimate", ("le mans ultimate.exe",), readers.LeMansUltimate,
         "Ela começa quando o jogo termina de abrir. Se não vier, atualize o jogo."),
    Game("ac", "Assetto Corsa", ("acs.exe", "acs_x86.exe"), readers.AssettoCorsa,
         "Ela começa quando você entra na pista."),
    Game("ams2", "Automobilista 2", ("ams2avx.exe", "ams2.exe"), readers.Automobilista2,
         "No jogo, em Options > System, deixe Shared Memory em Project CARS 2."),
    Game("iracing", "iRacing", ("iracingsim64dx11.exe", "iracingsim64dx12.exe"), readers.IRacing,
         "Ela começa quando a sessão termina de abrir."),
    Game("ets2", "Euro Truck Simulator 2", ("eurotrucks2.exe",), readers.EuroTruck2,
         "Este jogo precisa de um plugin: copie o scs-telemetry.dll (Win64) para a pasta bin\\win_x64\\plugins do jogo. "
         "Ele está em github.com/RenCloud/scs-sdk-plugin, em Releases."),
    Game("cs2", "Counter-Strike 2", ("cs2.exe",), counter_strike.CounterStrike,
         "Este jogo precisa de um arquivo de configuração: coloque pelo botão da parte Counter-Strike 2, nesta tela. "
         "Se ele já está lá, feche o jogo e abra de novo.", waiting="a partida"),
)
