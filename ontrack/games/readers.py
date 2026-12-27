"""Como cada jogo publica a telemetria.

Os números são a posição de cada dado na memória do jogo. De onde veio cada uma está no leitor. Quando um jogo muda
a telemetria numa atualização, é aqui que se conserta.
"""

import math
import re
import struct
from dataclasses import dataclass

from .memory import Memory
from .spotter import Spotter

GREEN, YELLOW, BLUE, WHITE, RED, BLACK = "Verde", "Amarela", "Azul", "Branca", "Vermelha", "Preta"
WARNING, REPAIR, SLIPPERY, CHECKERED = "Preta e branca", "Preta e laranja", "Escorregadia", "Quadriculada"


@dataclass(frozen=True)
class Telemetry:
    driving: bool = False                # no carro; falso no menu, em pausa e em replay
    rpm: int = 0
    max_rpm: int = 0
    gear: int = 0                        # -1 ré, 0 neutro
    speed: float = 0.0                   # km/h
    flag: str = ""
    car: str = ""
    track: str = ""
    left: bool = False                   # há um carro do lado
    right: bool = False
    wheel_range: int = 0                 # rotação do volante deste carro, em graus de batente a batente; 0: o jogo não diz


def _text(raw: bytes) -> str:
    raw = raw.split(b"\0")[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace").strip()


def _wide(raw: bytes) -> str:
    return raw.decode("utf-16-le", "replace").split("\0")[0].strip()


def _place(track: str, layout: str) -> str:
    return f"{track}, {layout}" if track and layout else track or layout


class Reader:
    MAPS: tuple[str, ...] = ()

    def __init__(self, open_memory=Memory):
        """Dá OSError enquanto o jogo não publicar a telemetria."""
        self.spotter = Spotter()
        self.maps = []
        try:
            for name in self.MAPS:
                self.maps.append(open_memory(name))
        except OSError:
            self.close()
            raise

    def close(self):
        for m in self.maps:
            m.close()
        self.maps = []

    def read(self) -> Telemetry | None:
        """None se a memória ainda não tiver nada, ou se for de uma versão desconhecida."""
        raise NotImplementedError


class AssettoCorsaEvo(Reader):
    """Documento da memória compartilhada do AC EVO, versão de 28/04/2026. As posições conferem com as do MarvinsAIRA
    Refactored, validadas com uma captura do jogo 0.8.1."""

    MAPS = "Local\\acevo_pmf_physics", "Local\\acevo_pmf_graphics", "Local\\acevo_pmf_static"
    PLACES, IDS, MAX_CARS = 3124, 3940, 60       # onde está cada carro, e de quem é cada lugar da lista
    FLAGS = {1: WHITE, 2: GREEN, 3: RED, 4: BLUE, 5: YELLOW, 6: BLACK, 7: WARNING, 8: CHECKERED, 9: REPAIR, 10: SLIPPERY}

    def read(self):
        physics, graphics, static = self.maps
        gear, rpm, _, speed = physics.get("iiff", 16)
        mine, everyone = graphics.get("ii", 2404)
        left, right = self._beside(speed)
        return Telemetry(driving=graphics.get("i", 4)[0] == 2, rpm=rpm, max_rpm=physics.get("i", 588)[0], gear=gear - 1, speed=speed,
                         flag=self.FLAGS.get(mine) or self.FLAGS.get(everyone, ""), car=_text(graphics.raw(3086, 33)),
                         track=_place(_text(static.raw(136, 33)), _text(static.raw(169, 33))), left=left, right=right)

    def _beside(self, speed: float) -> tuple[bool, bool]:
        physics, graphics, _ = self.maps
        ids = graphics.raw(self.IDS, 16 * self.MAX_CARS)         # um jogo mais antigo não publica esta lista
        ids = [ids[i:i + 16] for i in range(0, len(ids), 16)]
        me, nobody = graphics.raw(24, 16), bytes(16)
        in_pits = any(graphics.get("2?", 3119))
        if in_pits or me == nobody or me not in ids:
            return self.spotter.look(0, (0, 0, 0), (0, 1), ())
        places = graphics.get(f"{3 * self.MAX_CARS}f", self.PLACES)
        place = lambda i: places[3 * i:3 * i + 3]
        heading = physics.get("f", 208)[0]
        return self.spotter.look(speed, place(ids.index(me)), (math.sin(heading), -math.cos(heading)),
                                 (place(i) for i, car in enumerate(ids) if car not in (me, nobody)))


class AssettoCorsa(Reader):
    """Memória compartilhada do Assetto Corsa. O ACC usa os mesmos nomes: quem separa os dois é o programa aberto.
    Dos outros carros, ela não diz nada."""

    MAPS = "Local\\acpmf_physics", "Local\\acpmf_graphics", "Local\\acpmf_static"
    FLAGS = {1: BLUE, 2: YELLOW, 3: BLACK, 4: WHITE, 5: CHECKERED, 6: WARNING}

    def read(self):
        physics, graphics, static = self.maps
        gear, rpm, _, speed = physics.get("iiff", 16)
        return Telemetry(driving=graphics.get("i", 4)[0] == 2, rpm=rpm, max_rpm=static.get("i", 412)[0], gear=gear - 1, speed=speed,
                         flag=self.FLAGS.get(graphics.get("i", 268)[0], ""), car=_wide(static.raw(68, 66)),
                         track=_place(_wide(static.raw(134, 66)), _wide(static.raw(524, 30))))


class LeMansUltimate(Reader):
    """Posições tiradas do SharedMemoryInterface.hpp, que vem com o jogo em Support\\SharedMemoryInterface."""

    MAPS = "LMU_Data",
    SESSION, CARS, CAR_SIZE, MAX_CARS = 1632, 2192, 584, 104       # a sessão, e nela cada carro
    PLAYER, TELEMETRY, TELEMETRY_SIZE = 128464, 128468, 1888       # quem é o jogador, e a telemetria de cada carro

    def read(self):
        m = self.maps[0]
        _, index, has_car = m.get("BB?", self.PLAYER)
        cars = min(m.get("i", self.SESSION + 104)[0], self.MAX_CARS)
        phase, _, *sectors, in_car = m.get("Bb3b2x?", self.SESSION + 108)
        if not has_car or index >= self.MAX_CARS:
            return Telemetry(track=_text(m.raw(self.SESSION, 64)))
        car = self.TELEMETRY + self.TELEMETRY_SIZE * index
        gear, rpm = m.get("id", car + 352)
        side, up, along = m.get("3d", car + 184)
        speed = (side * side + up * up + along * along) ** 0.5 * 3.6
        finished = blue = False
        control = -1
        in_pits = {}
        for i in range(cars):
            place = self.CARS + self.CAR_SIZE * i
            number, mine, who, in_pits[number] = m.get("i192x?b?", place)
            if mine:
                finished, control = m.get("b", place + 103)[0] == 1, who
                blue = m.get("B", place + 504)[0] == 6
        left, right = self._beside(speed, index, in_pits)
        wheel = m.get("f", car + 692)[0]
        # O jogo só entrega a azul pronta. Fase 6: safety car; 7: sessão parada; 8: acabou. Setor em 1: amarela nele
        flag = (CHECKERED if finished or phase == 8 else RED if phase == 7 else YELLOW if phase == 6 or 1 in sectors else
                BLUE if blue else "")
        return Telemetry(driving=in_car and control == 0 and phase != 9, rpm=round(rpm), max_rpm=round(m.get("d", car + 532)[0]),
                         gear=gear, speed=speed, flag=flag, car=_text(m.raw(car + 796, 30)) or _text(m.raw(car + 32, 64)),
                         track=_text(m.raw(car + 96, 64)), left=left, right=right, wheel_range=round(wheel) if 0 < wheel < 10000 else 0)

    def _beside(self, speed: float, index: int, in_pits: dict[int, bool]) -> tuple[bool, bool]:
        """`in_pits`: se cada carro, pelo número dele, está nos boxes."""
        m = self.maps[0]
        at = lambda i: self.TELEMETRY + self.TELEMETRY_SIZE * i
        out = lambda i: not in_pits.get(m.get("i", at(i))[0], True)
        if not out(index):
            speed = 0
        # A frente do carro é o contrário da terceira coluna da orientação
        forward = -m.get("d", at(index) + 248)[0], -m.get("d", at(index) + 296)[0]
        cars = min(m.get("B", self.PLAYER)[0], self.MAX_CARS)
        return self.spotter.look(speed, m.get("3d", at(index) + 160), forward,
                                 (m.get("3d", at(i) + 160) for i in range(cars) if i != index and out(i)))


class Automobilista2(Reader):
    """SharedMemory.h do Project CARS 2, que o AMS2 continua usando. Estas posições são iguais da versão 6 à 14."""

    MAPS = "$pcars2$",
    FLAGS = {1: GREEN, 2: BLUE, 3: WHITE, 4: WHITE, 5: RED, 6: YELLOW, 7: YELLOW, 8: WARNING, 9: REPAIR, 10: BLACK, 11: CHECKERED}

    def read(self):
        m = self.maps[0]
        if m.get("I", 0)[0] < 6:
            return None
        speed, rpm, max_rpm = m.get("3f", 6848)
        left, right = self._beside(speed * 3.6)
        return Telemetry(driving=m.get("I", 8)[0] == 2, rpm=round(rpm), max_rpm=round(max_rpm), gear=m.get("i", 6876)[0], speed=speed * 3.6,
                         flag=self.FLAGS.get(m.get("I", 6800)[0], ""), car=_text(m.raw(6444, 64)),
                         track=_place(_text(m.raw(6576, 64)), _text(m.raw(6640, 64))), left=left, right=right)

    def _beside(self, speed: float) -> tuple[bool, bool]:
        m = self.maps[0]
        index, count = m.get("2i", 20)
        place = lambda i: m.get("?67x3f", 28 + 100 * i)          # se ele está na pista, e onde
        if not 0 <= index < 64 or m.get("I", 6808)[0]:           # nos boxes
            return self.spotter.look(0, (0, 0, 0), (0, 1), ())
        turn = m.get("f", 6912)[0]
        others = (place(i) for i in range(min(count, 64)) if i != index)
        return self.spotter.look(speed, place(index)[1:], (-math.sin(turn), -math.cos(turn)), (o[1:] for o in others if o[0]))


class EuroTruck2(Reader):
    """O jogo não publica nada sozinho: quem publica é o plugin scs-sdk-plugin, de RenCloud (scs-telemetry-common.hpp)."""

    MAPS = "Local\\SCSTelemetry",
    REVISION = 12

    def read(self):
        m = self.maps[0]
        if m.get("I", 40)[0] != self.REVISION:
            return None
        speed, rpm = m.get("2f", 948)
        return Telemetry(driving=m.get("?", 0)[0] and not m.get("?", 4)[0], rpm=round(rpm), max_rpm=round(m.get("f", 740)[0]),
                         gear=m.get("i", 508)[0], speed=abs(speed) * 3.6,
                         car=f"{_text(m.raw(2364, 64))} {_text(m.raw(2492, 64))}".strip())


class IRacing(Reader):
    """O SDK do iRacing (irsdk): a própria memória traz a lista dos dados, com o nome e a posição de cada um."""

    MAPS = "Local\\IRSDKMemMapFileName",
    TYPES = "c?iIfd"
    FLAGS = ((0x030000, BLACK), (0x100000, REPAIR), (0x080000, WARNING), (0x0001, CHECKERED), (0x0010, RED),
             (0xC108, YELLOW), (0x0020, BLUE), (0x0002, WHITE), (0x0040, SLIPPERY), (0x0004, GREEN))

    def __init__(self, open_memory=Memory):
        super().__init__(open_memory)
        self._session = None             # a versão do texto da sessão que está em `_vars` e `_info`
        self._vars: dict[str, tuple[str, int]] = {}
        self._info = Telemetry()

    def read(self):
        m = self.maps[0]
        status, _, session, size, at, count, headers, buffers, length = m.get("9i", 4)
        if not status & 1 or buffers < 1:
            self._session = None
            return None
        if session != self._session:
            self._read_session(m, size, at, count, headers)
            self._session = session
        for _ in range(3):               # o jogo escreve em rodízio: se este mudou durante a leitura, tenta de novo
            tick, start, place = max((*m.get("2i", 48 + 16 * i), 48 + 16 * i) for i in range(min(buffers, 4)))
            data = m.raw(start, length)
            if m.get("i", place)[0] == tick:
                break
        value = lambda name: struct.unpack_from("<" + self._vars[name][0], data, self._vars[name][1])[0] if name in self._vars else 0
        flags = value("SessionFlags")
        beside = value("CarLeftRight")   # 2: à esquerda, 3: à direita, 4: dos dois lados; 5 e 6: dois carros de um lado
        return Telemetry(driving=bool(value("IsOnTrack")), rpm=round(value("RPM")), max_rpm=self._info.max_rpm, gear=value("Gear"),
                         speed=value("Speed") * 3.6, flag=next((name for bits, name in self.FLAGS if flags & bits), ""),
                         car=self._info.car, track=self._info.track, left=beside in (2, 4, 5), right=beside in (3, 4, 6))

    def _read_session(self, m, size: int, at: int, count: int, headers: int):
        self._vars = {}
        for i in range(count):
            kind, offset = m.get("2i", headers + 144 * i)
            layout = self.TYPES[kind] if 0 <= kind < len(self.TYPES) else "i"
            self._vars[_text(m.raw(headers + 144 * i + 16, 32))] = layout, offset
        text = _text(m.raw(at, size))
        find = lambda pattern: (re.search(pattern, text, re.M) or ["", ""])[1].strip().strip('"')
        me = find(r"^ *DriverCarIdx: *(\d+)")
        driver = re.search(rf"^ *- CarIdx: *{me}\s*$(.*?)(?=^ *- CarIdx:|\Z)", text, re.M | re.S) if me else None
        car = re.search(r"^ *CarScreenName: *(.+)$", driver[1], re.M) if driver else None
        self._info = Telemetry(max_rpm=round(float(find(r"^ *DriverCarRedLine: *([\d.]+)") or 0)), car=car[1].strip().strip('"') if car else "",
                               track=_place(find(r"^ *TrackDisplayName: *(.+)$"), find(r"^ *TrackConfigName: *(.+)$")))
