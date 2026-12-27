"""A transmissão: as telas que o OBS mostra, com o nome do canal e a corrida de agora, e as cenas dele."""

import json
import time
import zlib

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal

from ..games.counter_strike import Match
from ..games.watcher import GameWatcher
from ..pref_settings import PrefSettings
from ..rotation import Notice
from ..settings import CHOICE, TOGGLE, Param
from . import pages, scenes
from .obs import CONNECTED, ObsError, ObsLink
from .scenes import BELOW, RIGHT, SCREENS, Plan, Screen, Survey

CORNER = Param("transmissao", "canto", "Canto da câmera e do chat", "Escolha um lugar que não cubra o que você precisa mostrar do jogo.", 0, 3, default=BELOW | RIGHT,
               kind=CHOICE, choices=[("Embaixo, à direita", BELOW | RIGHT), ("Embaixo, à esquerda", BELOW), ("Em cima, à direita", RIGHT),
                                     ("Em cima, à esquerda", 0)])
CAMERA = Param("transmissao", "camera", "Câmera", "Você, numa moldura com o nome do canal.", 0, 1, default=1, kind=TOGGLE)
CHAT = Param("transmissao", "chat", "Chat", "As mensagens, junto da câmera.", 0, 1, default=1, kind=TOGGLE)
BAR = Param("transmissao", "rodape", "Rodapé", "O jogo, a pista e o carro de agora, e as horas.", 0, 1, default=1, kind=TOGGLE)
COUNTDOWN = Param("transmissao", "contagem", "Contagem", "Quanto falta quando a tela Começando entra no ar. Recomeça quando a live começa.", 1, 30, default=5,
                  fmt=lambda v, _: f"{v} min", presets=[3, 5, 10, 15])
AUTO = Param("transmissao", "sozinha", "Ir para a pista no zero", "A luz verde aparece, e a tela Na pista entra no ar sozinha. Precisa do OnTrack aberto.",
             0, 1, default=1, kind=TOGGLE)
OTHER, UNKNOWN = -1, -2                  # no lugar da posição de uma tela: outra cena no ar, ou nada montado
SMALL_LETTER, BIG_LETTER = 33, 40        # do chat, em 2560 x 1440
LISTS = {"SceneListChanged", "SceneNameChanged", "InputCreated", "InputRemoved", "InputNameChanged"}          # avisos do OBS


class Broadcast(PrefSettings):
    changed = Signal()                   # o que o OBS tem, ou o que se escolheu dele
    message = Signal(str)
    notice = Signal(object)              # Notice: a troca de tela, por cima do jogo

    RETRY_MS = 500
    COVER_MS = 570                       # o quadriculado cobrindo a tela que sai (telas.js)
    ARRIVE_MS = 4000                     # o OBS avisa que trocou no fim da transição dele
    GREEN_S = 3.0                        # "Pista liberada!", antes de entrar na pista

    def __init__(self, watcher: GameWatcher, prefs: QSettings, folder: str, parent: QObject | None = None, link: ObsLink | None = None):
        super().__init__(prefs, (CORNER, CAMERA, CHAT, BAR, COUNTDOWN, AUTO), parent)
        self.watcher, self.folder = watcher, folder
        self.link = link or ObsLink(self)
        self.found: Survey | None = None         # o que o OBS tem; None sem conexão
        self.busy = False
        self._again = False
        self._wanted = bool(self._text("montado"))       # sem ninguém ter usado, o OnTrack não procura o OBS
        self._race: tuple[str, ...] = ()
        self._written = None
        self._going: Screen | None = None        # a tela pedida, até o OBS dizer que trocou
        self._why = ""
        self._since: float | None = None         # quando a contagem começou; None: não está no ar, ou ninguém viu começar
        self._change = QTimer(self, singleShot=True, timeout=self._switch)
        self._arrive = QTimer(self, singleShot=True, interval=self.ARRIVE_MS, timeout=self._arrived)
        self._green = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer,         # o comum arredonda para segundos
                             timeout=lambda: self.show("pista", "A contagem terminou"))
        self._write_again = QTimer(self, singleShot=True, interval=self.RETRY_MS, timeout=self._write)
        self._install()
        self.value_changed.connect(lambda *_: self._changed())
        watcher.game_changed.connect(lambda _: self._look_at_race())
        watcher.telemetry_changed.connect(lambda _: self._look_at_race())
        watcher.obs_changed.connect(lambda _: self._reach())
        self.link.state_changed.connect(self._on_link)
        self.link.event.connect(self._on_event)
        self._write()
        self._reach()

    def close(self):
        self.link.set_open(False)
        self._race = ()                          # as telas continuam no OBS, sem um jogo que ninguém mais acompanha
        self._write()

    # ---------- o que se escolhe ----------

    def _text(self, name: str) -> str:
        return str(self.prefs.value(f"transmissao/{name}", "") or "")

    def _keep(self, name: str, text: str) -> bool:
        if text == self._text(name):
            return False
        self.prefs.setValue(f"transmissao/{name}", text)
        return True

    @property
    def channel(self) -> str:
        return self._text("canal")

    def set_channel(self, name: str):
        if self._keep("canal", " ".join(name.split())):
            self._write()

    @property
    def live(self) -> str:
        """O código da live de agora no YouTube."""
        return self._text("live")

    def set_live(self, link: str) -> bool:
        """Falso se o link não for de uma live. Vazio tira o chat."""
        code = pages.video_id(link)
        if link.strip() and not code:
            return False
        if self._keep("live", code):
            self._changed()
        return True

    @property
    def cameras(self) -> list[str]:
        """As fontes que servem de câmera. A última é a que o OnTrack cria."""
        return [*(self.found.cameras if self.found else ()), scenes.CAMERA]

    @property
    def games(self) -> list[str]:
        return [scenes.GAME, *(self.found.games if self.found else ())]

    def source(self, name: str) -> str:
        """A escolhida para `camera` ou `jogo`; a primeira, se ninguém escolheu ou se ela não existe mais."""
        options = self.cameras if name == "camera" else self.games
        chosen = self._text(f"fonte_{name}")
        return chosen if chosen in options else options[0]

    def set_source(self, name: str, source: str):
        if self._keep(f"fonte_{name}", source):
            self._follow()

    # ---------- as telas ----------

    def _install(self) -> bool:
        try:
            pages.install(self.folder)
        except OSError:                          # sem espaço ou sem permissão
            return False
        return True

    def _look_at_race(self):
        game, now = self.watcher.game, self.watcher.telemetry
        parts = (game.name, now.map) if isinstance(now, Match) else (game.name, now.track, now.car) if game and now else (game.name,) if game else ()
        race = tuple(filter(None, parts))
        if race != self._race:
            self._race = race
            self._write()

    @property
    def _places(self) -> dict:
        return scenes.places(self.values[CORNER.key], bool(self.values[CAMERA.key]), bool(self.values[BAR.key]))

    def _write(self):
        state = {"canal": self.channel, "corrida": self._race, "contagem": self.values[COUNTDOWN.key], "camera": bool(self.values[CAMERA.key]),
                 "chat": bool(self.values[CHAT.key]), "rodape": bool(self.values[BAR.key]), "live": self.live, "lugares": self._places}
        if state == self._written:
            return
        try:
            pages.write(self.folder, state)
            self._written = state
        except OSError:                          # o OBS estava lendo
            self._write_again.start()

    def _changed(self):
        self._write()
        self._follow()
        self._count()

    # ---------- a troca de tela ----------

    @property
    def screen(self) -> int:
        """A posição no SCREENS da tela que está no ar, ou OTHER ou UNKNOWN."""
        if not self.found or not self.found.any_mounted:
            return UNKNOWN
        scene = self._going.scene if self._going else self.found.on_air
        return next((i for i, s in enumerate(SCREENS) if s.scene == scene), OTHER)

    def _missing(self, screen: Screen) -> str:
        if not self._text("montado") or self.found and screen.scene not in self.found.scenes:
            return "Monte as telas no OnTrack, em Transmissão"
        if not self.watcher.obs:
            return "Abra o OBS"
        return "" if self.found else "O OBS não respondeu: veja em Transmissão, no OnTrack"

    def show(self, key: str, why: str = ""):
        """Põe uma tela no ar. `why`: o que dizer junto, no aviso."""
        screen = next((s for s in SCREENS if s.key == key), None)
        if not screen:
            return
        if missing := self._missing(screen):
            return self.notice.emit(Notice("Transmissão", screen.name, note=missing))
        before = self.screen
        if before >= 0 and SCREENS[before] is screen:
            return self.notice.emit(Notice("Transmissão", screen.name, note="Já está no ar"))
        self._going, self._why = screen, why
        self._arrive.start()
        if not self._change.isActive():          # senão a de antes já está sendo coberta
            if before >= 0:
                self.link.run(scenes.cover(), lambda _: None)        # sem o quadriculado, a troca vale do mesmo jeito
            self._change.start(self.COVER_MS if before >= 0 else 0)
        self.changed.emit()

    def _switch(self):
        screen, why = self._going, self._why
        if not screen:
            return

        def done(error: ObsError | None):
            if error:
                self._arrived()
            self.notice.emit(Notice("Transmissão", screen.name, note="O OBS não trocou de tela" if error else why))
        self.link.run(scenes.show(screen), done)

    def _arrived(self):
        self._going = None
        self._arrive.stop()
        self.changed.emit()

    def _count(self, start: bool | None = None):
        """Acerta a hora de entrar na pista. A tela Começando faz a mesma conta (telas.js). `start`: a contagem começou agora, ou parou."""
        if start is not None:
            self._since = time.monotonic() if start else None
        self._green.stop()
        if self._since is not None and self.values[AUTO.key]:
            left = self.values[COUNTDOWN.key] * 60 - (time.monotonic() - self._since)
            self._green.start(round(1000 * (max(0.0, left) + self.GREEN_S)))

    # ---------- o OBS ----------

    def want(self):
        """Alguém abriu a tela Transmissão: vale procurar o OBS."""
        if not self._wanted:
            self._wanted = True
            self._reach()

    def _reach(self):
        self.link.set_open(self._wanted and self.watcher.obs)

    def _on_link(self, state: str):
        if state == CONNECTED:
            self._survey(follow=True)
        else:
            self.found = None
            self._count(False)
            self._change.stop()
            self._arrived()

    def _on_event(self, name: str, data: dict):
        if name == "CurrentProgramSceneChanged" and self.found:
            self.found = self.found.showing(data.get("sceneName", ""))
            if not self._change.isActive():      # senão foi feita no OBS, e a pedida aqui ainda vem
                self._arrived()
            self._count(self.found.on_air == SCREENS[0].scene)
        elif name == "StreamStateChanged" and data.get("outputState") == "OBS_WEBSOCKET_OUTPUT_STARTED":
            if self.found and self.found.on_air == SCREENS[0].scene:
                self._count(True)
        elif name == "CurrentSceneCollectionChanged":
            self._survey(follow=True)
        elif name in LISTS and not self.busy:
            self._survey()

    def _survey(self, follow: bool = False):
        """Pergunta o que o OBS tem. `follow`: e leva para lá o que mudou enquanto ele estava fechado."""
        found: list[Survey] = []

        def done(error: ObsError | None):
            self.found = found[0] if found else None     # trocando de coleção, ele responde que não está pronto, e avisa depois
            self.changed.emit()
            if follow:
                self._follow()
        self.link.run(scenes.survey(found), done)

    @property
    def plan(self) -> Plan:
        css = {scenes.CHAT: pages.chat_css(SMALL_LETTER), scenes.BIG_CHAT: pages.chat_css(BIG_LETTER)}
        return Plan(self.folder, self._places, self.source("camera"), self.source("jogo"), bool(self.values[CAMERA.key]),
                    bool(self.values[CHAT.key]), {name: f"{text}/* {self.live} */" for name, text in css.items()})

    @staticmethod
    def _layout(plan: Plan) -> str:
        """O que decide o lugar das coisas na pista e na conversa."""
        return json.dumps([plan.places["pista"], plan.camera, plan.game, plan.show_camera, plan.show_chat])

    @staticmethod
    def _look(plan: Plan) -> str:
        return str(zlib.crc32("".join(plan.chat_css.values()).encode()))

    def mount(self):
        """Cria as cenas, ou põe tudo de volta no lugar."""
        if not self.found or self.busy:
            return
        if not self._install():
            return self.message.emit(f"O Windows não deixou gravar as telas em {self.folder}.")
        plan, first = self.plan, not self.found.any_mounted
        self._keep("fonte_camera", plan.camera)              # uma câmera nova no OBS não toma o lugar desta sozinha
        self._keep("fonte_jogo", plan.game)
        new_camera = plan.camera == scenes.CAMERA and plan.camera not in self.found.inputs

        def steps():
            yield from scenes.mount(plan, leaving=self._leaving(plan))
            if new_camera:                       # falta dizer qual é a câmera, e só o OBS sabe a lista
                yield "OpenInputPropertiesDialog", {"inputName": scenes.CAMERA}
        self._run(steps(), plan, plan, ("As cinco cenas estão no OBS." if first else "Tudo de volta no lugar.") +
                  (" Escolha a sua câmera na janela que abriu nele." if new_camera else ""))

    def unmount(self):
        if self.found and not self.busy:
            self._run(scenes.unmount(), None, None, "As cenas do OnTrack saíram do OBS.")

    def _leaving(self, plan: Plan) -> frozenset[str]:
        """A câmera e a captura de antes, que uma nova escolha tira das cenas dele."""
        layout = self._text("montado")
        return frozenset(json.loads(layout)[1:3] if layout else ()) - {plan.camera, plan.game}

    def _follow(self):
        """Leva para o OBS o que mudou depois de montar."""
        if self.busy:
            self._again = True
            return
        if not self.found or not self.found.mounted or not self._text("montado"):
            return
        plan = self.plan
        if self._layout(plan) != self._text("montado"):
            self._run(scenes.mount(plan, ("pista", "conversa"), self._leaving(plan)), plan, plan)
        elif self._look(plan) != self._text("chat_montado"):
            self._run(scenes.refresh_chat(plan), None, plan)

    def _run(self, steps, layout: Plan | None, look: Plan | None, message: str = ""):
        """`layout` e `look`: o que o OBS passa a ter quando der certo."""
        self.busy = True
        self.changed.emit()

        def done(error: ObsError | None):
            self.busy = False
            if error:
                self.message.emit(f"O OBS não completou o pedido ({error}). Tente de novo.")
            else:
                if layout or not look:
                    self._keep("montado", self._layout(layout) if layout else "")
                self._keep("chat_montado", self._look(look) if look else "")
                if message:
                    self.message.emit(message)
            again, self._again = self._again and not error, False
            self._survey(follow=again)
        self.link.run(steps, done)
