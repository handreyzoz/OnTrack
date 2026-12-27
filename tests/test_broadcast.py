import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketProtocol, QWebSocketServer
from PySide6.QtWidgets import QApplication

from ontrack import broadcast
from ontrack.broadcast import AUTO, BAR, CAMERA, CHAT, CORNER, COUNTDOWN, OTHER, UNKNOWN, Broadcast, obs, pages, scenes
from ontrack.broadcast.obs import CLOSED, CONNECTED, DENIED, REFUSED, ObsError, ObsLink
from ontrack.games.counter_strike import Match
from ontrack.games.watcher import GameWatcher
from tests.test_games import Pc, lmu
from tests.test_shortcuts import wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACK, TALK, START = "OnTrack - Na pista", "OnTrack - Conversa", "OnTrack - Começando"


class FakeObs:
    """O que o OBS faz com cada pedido, no pouco que o OnTrack usa."""

    def __init__(self):
        self.scenes = {"Minha cena": [{"id": 1, "source": "Webcam", "place": {}, "on": True}]}
        self.inputs = {"Webcam": ("dshow_input", {}), "Tela": ("monitor_capture", {}), "Microfone": ("wasapi_input_capture", {})}
        self.on_air = "Minha cena"
        self.asked: list[str] = []
        self.pages: list[str] = []       # o que as páginas ouviram
        self.refuse = ""                 # o pedido que ele recusa
        self._id = 100

    def ask(self, kind: str, data: dict) -> dict:
        self.asked.append(kind)
        if kind == self.refuse:
            raise ObsError(kind)
        return getattr(self, kind)(**data) or {}

    def _item(self, scene, number):
        return next(i for i in self.scenes[scene] if i["id"] == number)

    def GetVideoSettings(self):
        return {"baseWidth": 1920, "baseHeight": 1080}

    def GetSceneList(self):
        return {"scenes": [{"sceneName": s} for s in self.scenes], "currentProgramSceneName": self.on_air}

    def GetInputList(self):
        return {"inputs": [{"inputName": n, "unversionedInputKind": kind} for n, (kind, _) in self.inputs.items()]}

    def GetSceneItemList(self, sceneName):
        return {"sceneItems": [{"sourceName": i["source"], "sceneItemId": i["id"]} for i in self.scenes[sceneName]]}

    def CreateScene(self, sceneName):
        assert sceneName not in self.scenes
        self.scenes[sceneName] = []

    def RemoveScene(self, sceneName):
        del self.scenes[sceneName]

    def CreateInput(self, sceneName, inputName, inputKind, inputSettings):
        assert inputName not in self.inputs
        self.inputs[inputName] = inputKind, dict(inputSettings)
        return self.CreateSceneItem(sceneName, inputName)

    def RemoveInput(self, inputName):
        del self.inputs[inputName]
        for items in self.scenes.values():
            items[:] = [i for i in items if i["source"] != inputName]

    def CreateSceneItem(self, sceneName, sourceName):
        self._id += 1
        self.scenes[sceneName].append({"id": self._id, "source": sourceName, "place": {}, "on": True})
        return {"sceneItemId": self._id}

    def RemoveSceneItem(self, sceneName, sceneItemId):
        self.scenes[sceneName].remove(self._item(sceneName, sceneItemId))

    def SetInputSettings(self, inputName, inputSettings):
        self.inputs[inputName][1].update(inputSettings)

    def SetSceneItemTransform(self, sceneName, sceneItemId, sceneItemTransform):
        self._item(sceneName, sceneItemId)["place"] = sceneItemTransform

    def SetSceneItemEnabled(self, sceneName, sceneItemId, sceneItemEnabled):
        self._item(sceneName, sceneItemId)["on"] = sceneItemEnabled

    def SetSceneItemIndex(self, sceneName, sceneItemId, sceneItemIndex):
        item = self._item(sceneName, sceneItemId)
        self.scenes[sceneName].remove(item)
        self.scenes[sceneName].insert(sceneItemIndex, item)

    def OpenInputPropertiesDialog(self, inputName):
        assert inputName in self.inputs

    def CallVendorRequest(self, vendorName, requestType, requestData):
        assert (vendorName, requestType) == ("obs-browser", "emit_event")
        self.pages.append(requestData["event_name"])

    def SetCurrentProgramScene(self, sceneName):
        assert sceneName in self.scenes
        self.on_air = sceneName

    # para os testes
    def sources(self, scene: str) -> list[str]:
        return [i["source"] for i in self.scenes[scene]]

    def item(self, scene: str, source: str) -> dict:
        return next(i for i in self.scenes[scene] if i["source"] == source)

    def box(self, scene: str, source: str) -> tuple:
        place = self.item(scene, source)["place"]
        return tuple(round(place[k]) for k in ("positionX", "positionY", "boundsWidth", "boundsHeight"))


class FakeLink(QObject):
    state_changed = Signal(str)
    event = Signal(str, dict)

    def __init__(self, fake: FakeObs):
        super().__init__()
        self.fake, self.state = fake, CLOSED

    def set_open(self, is_open: bool):
        state = CONNECTED if is_open else CLOSED
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)

    def run(self, steps, done):
        reply = None
        try:
            while True:
                kind, data = steps.throw(reply) if isinstance(reply, ObsError) else steps.send(reply)
                try:
                    reply = self.fake.ask(kind, data)
                except ObsError as error:
                    reply = error
        except StopIteration:
            done(None)
        except ObsError as error:
            done(error)


class PagesTest(unittest.TestCase):
    def test_live_links(self):
        code = "4t4AQ15yj1M"
        for link in (code, f"https://www.youtube.com/watch?v={code}", f"https://www.youtube.com/watch?app=desktop&v={code}&t=3s", f"youtu.be/{code}?si=abc",
                     f"https://www.youtube.com/live/{code}?feature=share", f"https://studio.youtube.com/video/{code}/livestreaming",
                     f"  https://m.youtube.com/watch?v={code} "):
            self.assertEqual(pages.video_id(link), code, link)
        for link in ("", "https://www.youtube.com/@canal/live", "https://www.twitch.tv/canal", "https://exemplo.com/watch?v=4t4AQ15yj1M", "4t4AQ15yj1",
                     f"https://www.youtube.com/watch?v={code}x", "\"</script>\"", "çççççççççç1"):
            self.assertEqual(pages.video_id(link), "", link)

    def test_install_and_write(self):
        with tempfile.TemporaryDirectory() as folder:
            place = os.path.join(folder, "Usuário com espaço")
            pages.install(place)
            files = set(os.listdir(place))
            for screen in scenes.SCREENS:
                self.assertIn(screen.page, files)
            for name in files:                   # tudo o que as páginas pedem está lá
                if name.endswith((".html", ".css", ".js")):
                    with open(os.path.join(place, name), encoding="utf-8") as f:
                        wanted = re.findall(r"""(?:src=|href=|url\()["']([\w.-]+\.\w+)["']""", f.read())
                    self.assertLessEqual(set(wanted), files, name)
            with open(os.path.join(place, "telas.css"), "w") as f:
                f.write("velho")
            pages.install(place)                 # a versão nova do app troca o arquivo antigo
            self.assertGreater(os.path.getsize(os.path.join(place, "telas.css")), 1000)
            pages.write(place, {"canal": "Ação \"1\" </script>"})
            with open(os.path.join(place, pages.STATE), encoding="utf-8") as f:
                self.assertEqual(json.loads(f.read()[len("ajustes("):-len(");\n")]), {"canal": "Ação \"1\" </script>"})

    def test_thumbnails(self):
        for screen in scenes.SCREENS:
            self.assertTrue(os.path.exists(os.path.join(pages.ASSETS, "miniaturas", screen.page.replace(".html", ".jpg"))))


class PlacesTest(unittest.TestCase):
    def test_nothing_overlaps_or_leaves_the_screen(self):
        for corner in range(4):
            for camera in (False, True):
                for bar in (False, True):
                    at = scenes.places(corner, camera, bar)
                    for screen, boxes in at.items():
                        limit = scenes.HEIGHT - (68 if screen == "pista" and bar else 0)
                        for x, y, w, h in boxes.values():
                            self.assertTrue(x >= 0 and y >= 0 and x + w <= scenes.WIDTH and y + h <= limit, (corner, camera, bar, screen))
                    (cx, cy, cw, ch), (x, y, w, h) = at["pista"]["camera"], at["pista"]["chat"]
                    if camera:                   # com o nome do canal, que passa 34 da moldura
                        self.assertTrue(cy + ch + 34 <= y or y + h <= cy, (corner, bar))
                    self.assertEqual((cx, cw), (x, w))


class BroadcastTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = os.path.join(temp.name, "transmissao")
        self.prefs = QSettings(os.path.join(temp.name, "prefs.ini"), QSettings.Format.IniFormat)
        self.pc, self.obs = Pc(), FakeObs()
        self.pc.names = set()
        self.messages: list[str] = []
        self.notices = []
        patch = mock.patch.object(Broadcast, "COVER_MS", 30)
        patch.start()
        self.addCleanup(patch.stop)
        self.start()

    def start(self) -> Broadcast:
        """O OnTrack abre."""
        self.watcher = GameWatcher(running=self.pc.running, open_memory=self.pc.open)
        self.addCleanup(self.watcher.close)
        self.link = FakeLink(self.obs)
        self.live = Broadcast(self.watcher, self.prefs, self.folder, link=self.link)
        self.live.message.connect(self.messages.append)
        self.live.notice.connect(self.notices.append)
        return self.live

    def obs_open(self, is_open: bool = True):
        self.pc.names = {"obs64.exe"} if is_open else set()
        self.watcher.scan()

    def mounted(self):
        self.live.want()
        self.obs_open()
        self.live.mount()

    def state(self) -> dict:
        with open(os.path.join(self.folder, pages.STATE), encoding="utf-8") as f:
            return json.loads(f.read()[len("ajustes("):-len(");\n")])

    def test_looks_for_obs_only_when_wanted(self):
        self.obs_open()
        self.assertEqual(self.link.state, CLOSED)
        self.live.want()
        self.assertEqual(self.link.state, CONNECTED)
        self.live.mount()
        self.start()                             # quem já montou não precisa abrir a tela de novo
        self.obs_open()
        self.assertEqual(self.link.state, CONNECTED)

    def test_mount(self):
        self.live.set_channel("  Meu   canal ")
        self.mounted()
        self.assertEqual(self.obs.on_air, "Minha cena")
        self.assertEqual(self.obs.sources("Minha cena"), ["Webcam"])
        self.assertEqual(self.obs.sources(TRACK), ["OnTrack - Jogo", "Webcam", "OnTrack - Tela Na pista", "OnTrack - Chat"])
        self.assertEqual(self.obs.sources(TALK), ["Webcam", "OnTrack - Tela Conversa", "OnTrack - Chat grande"])
        for name in ("Começando", "Já volto", "Encerramento"):
            self.assertEqual(self.obs.sources(f"OnTrack - {name}"), [f"OnTrack - Tela {name}", "OnTrack - Chat"])
        # A base do OBS é 1920 x 1080: tudo a três quartos
        self.assertEqual(self.obs.box(TRACK, "Webcam"), (1458, 725, 420, 236))
        self.assertEqual(self.obs.box(TRACK, "OnTrack - Tela Na pista"), (0, 0, 1920, 1080))
        page = self.obs.inputs["OnTrack - Tela Na pista"][1]
        self.assertTrue(page["is_local_file"] and os.path.exists(page["local_file"]))
        self.assertEqual((self.live.found.mounted, self.messages), (True, ["As cinco cenas estão no OBS."]))
        self.assertEqual(self.state()["canal"], "Meu canal")
        before = json.dumps(self.obs.scenes)
        self.live.mount()
        self.assertEqual(json.dumps(self.obs.scenes), before)

    def test_your_own_things_stay(self):
        self.mounted()
        self.obs.CreateSceneItem(TRACK, "Tela")          # algo seu, numa cena dele
        self.live.mount()
        self.assertEqual(self.obs.sources(TRACK)[-1], "Tela")
        self.live.unmount()
        self.assertEqual((list(self.obs.scenes), sorted(self.obs.inputs)), (["Minha cena"], ["Microfone", "Tela", "Webcam"]))
        self.assertFalse(self.live.found.any_mounted)

    def test_without_a_camera_creates_one(self):
        del self.obs.inputs["Webcam"]
        self.obs.scenes["Minha cena"] = []
        self.mounted()
        self.assertEqual(self.obs.inputs["OnTrack - Câmera"][0], "dshow_input")
        self.assertEqual(self.obs.asked.count("OpenInputPropertiesDialog"), 1)
        self.assertIn("Escolha a sua câmera", self.messages[0])
        self.live.mount()
        self.assertEqual(self.obs.asked.count("OpenInputPropertiesDialog"), 1)

    def test_a_new_camera_in_obs_does_not_take_over(self):
        self.mounted()
        self.obs.inputs["Antiga"] = "dshow_input", {}
        self.link.event.emit("InputCreated", {})
        self.assertEqual((self.live.cameras, self.live.source("camera")), (["Antiga", "Webcam", "OnTrack - Câmera"], "Webcam"))
        self.live.set_source("camera", "Antiga")
        self.live.set_source("jogo", "Tela")
        self.assertEqual(self.obs.sources(TRACK), ["Tela", "Antiga", "OnTrack - Tela Na pista", "OnTrack - Chat"])
        self.assertEqual(self.obs.sources(TALK)[0], "Antiga")
        self.assertEqual(self.obs.sources("Minha cena"), ["Webcam"])

    def test_choices_reach_obs(self):
        self.mounted()
        self.live.set_value(CORNER.key, 0)
        self.assertEqual(self.obs.box(TRACK, "Webcam")[:2], (42, 42))
        self.assertEqual(self.state()["lugares"]["pista"]["camera"][:2], [56, 56])
        self.live.set_value(CAMERA.key, 0)
        self.live.set_value(CHAT.key, 0)
        self.live.set_value(BAR.key, 0)
        self.assertEqual([self.obs.item(TRACK, s)["on"] for s in self.obs.sources(TRACK)], [True, False, True, False])
        self.assertTrue(self.obs.item(TALK, "OnTrack - Chat grande")["on"] and self.obs.item(TALK, "Webcam")["on"])
        self.assertEqual([self.state()[k] for k in ("camera", "chat", "rodape")], [False, False, False])
        self.obs_open(False)
        self.live.set_value(CORNER.key, 3)
        self.live.set_value(CAMERA.key, 1)
        self.assertEqual(self.obs.box(TRACK, "Webcam")[:2], (42, 42))
        self.obs_open()                          # o que mudou com ele fechado
        self.assertEqual(self.obs.box(TRACK, "Webcam")[:2], (1458, 776))
        self.assertTrue(self.obs.item(TRACK, "Webcam")["on"])

    def test_live_link(self):
        self.mounted()
        self.obs.item(TRACK, "OnTrack - Chat")["place"]["positionX"] = 7         # você mudou de lugar no OBS
        self.assertFalse(self.live.set_live("https://exemplo.com"))
        self.assertTrue(self.live.set_live("https://youtu.be/4t4AQ15yj1M"))
        self.assertEqual(self.state()["live"], "4t4AQ15yj1M")
        for name in ("OnTrack - Chat", "OnTrack - Chat grande"):
            self.assertIn("4t4AQ15yj1M", self.obs.inputs[name][1]["css"])
        self.assertEqual(self.obs.item(TRACK, "OnTrack - Chat")["place"]["positionX"], 7)
        self.assertTrue(self.live.set_live(""))
        self.assertEqual(self.state()["live"], "")

    def test_a_refusal_does_not_repeat_forever(self):
        self.mounted()
        self.messages.clear()
        self.obs.refuse = "SetSceneItemTransform"
        self.live.set_value(CORNER.key, 0)
        self.assertEqual((len(self.messages), self.live.busy), (1, False))
        self.obs.refuse = ""
        self.live.mount()
        self.assertEqual(self.obs.box(TRACK, "Webcam")[:2], (42, 42))

    def test_pages_that_cannot_be_written(self):
        self.live.want()
        self.obs_open()
        self.live.folder = os.path.join(self.folder, "telas.css", "dentro de um arquivo")
        self.live.mount()
        self.assertEqual((len(self.messages), list(self.obs.scenes)), (1, ["Minha cena"]))

    def test_events(self):
        self.mounted()
        self.link.event.emit("CurrentProgramSceneChanged", {"sceneName": TALK})
        self.assertEqual(self.live.found.on_air, TALK)
        del self.obs.scenes[TALK]
        self.link.event.emit("SceneListChanged", {})
        self.assertEqual((self.live.found.any_mounted, self.live.found.mounted), (True, False))

    # ---------- a troca de tela ----------

    def arrive(self, scene: str = ""):
        """O OBS terminou a transição."""
        self.obs.on_air = scene or self.obs.on_air
        self.link.event.emit("CurrentProgramSceneChanged", {"sceneName": self.obs.on_air})

    def told(self) -> tuple[str, str]:
        return self.notices[-1].value, self.notices[-1].note

    def show(self, key: str):
        """Troca, e espera o aviso."""
        count = len(self.notices)
        self.live.show(key)
        self.assertTrue(wait_for(lambda: len(self.notices) > count))

    def test_show_says_what_is_missing(self):
        self.show("pista")
        self.assertEqual(self.told(), ("Na pista", "Monte as telas no OnTrack, em Transmissão"))
        self.assertEqual((self.link.state, self.live.screen), (CLOSED, UNKNOWN))
        self.mounted()
        self.assertEqual(self.live.screen, OTHER)
        self.obs_open(False)
        self.show("pista")
        self.assertEqual((self.told(), self.live.screen), (("Na pista", "Abra o OBS"), UNKNOWN))
        with mock.patch.object(self.link, "set_open"):           # aberto, com o servidor desligado
            self.obs_open()
        self.show("pista")
        self.assertIn("não respondeu", self.told()[1])
        self.obs_open(False)
        self.obs_open()
        self.obs.RemoveScene(TRACK)
        self.link.event.emit("SceneListChanged", {})
        self.show("pista")
        self.assertIn("Monte as telas", self.told()[1])
        self.live.show("nada disso")
        self.assertEqual(self.obs.on_air, "Minha cena")

    def test_show(self):
        self.mounted()
        changes = []
        self.live.changed.connect(lambda: changes.append(self.live.screen))
        self.show("pista")                       # de uma cena sua: não há o que cobrir
        self.assertEqual((self.obs.on_air, self.obs.pages, self.told()), (TRACK, [], ("Na pista", "")))
        self.assertEqual(changes, [1])           # a tecla acende já, sem esperar a transição
        self.arrive()
        self.live.show("conversa")
        self.assertEqual((self.obs.pages, self.obs.on_air, self.live.screen), (["ontrackSair"], TRACK, 3))
        self.assertTrue(wait_for(lambda: self.obs.on_air == TALK))
        self.show("conversa")
        self.assertEqual(self.told(), ("Conversa", "Já está no ar"))
        self.arrive("Minha cena")                # trocada no OBS
        self.assertEqual(self.live.screen, OTHER)

    def test_the_last_one_asked_wins(self):
        self.mounted()
        self.arrive(TRACK)
        self.live.show("volto")
        self.live.show("conversa")
        self.assertTrue(wait_for(lambda: self.notices))
        self.assertEqual((self.obs.on_air, self.obs.pages, len(self.notices)), (TALK, ["ontrackSair"], 1))

    def test_a_refused_change(self):
        self.mounted()
        self.arrive(TRACK)
        self.obs.refuse = "CallVendorRequest"    # um OBS sem o navegador: troca sem cobrir
        self.show("volto")
        self.assertEqual(self.obs.on_air, "OnTrack - Já volto")
        self.arrive()
        self.obs.refuse = "SetCurrentProgramScene"
        self.show("pista")
        self.assertEqual((self.told(), self.live.screen), (("Na pista", "O OBS não trocou de tela"), 2))
        self.obs.refuse = ""
        self.live._arrive.setInterval(200)       # o OBS não avisou que trocou
        self.show("pista")
        self.assertEqual(self.live.screen, 1)
        self.assertTrue(wait_for(lambda: self.live.screen == 2))
        self.live.show("conversa")               # e um que fecha no meio da troca
        self.obs_open(False)
        self.assertFalse(self.live._change.isActive() or self.live._arrive.isActive())
        self.assertEqual(self.live.screen, UNKNOWN)

    # ---------- a contagem ----------

    def left(self) -> int | None:
        """Quantos segundos faltam para entrar na pista."""
        return round(self.live._green.remainingTime() / 1000) if self.live._green.isActive() else None

    def test_the_countdown_goes_to_the_track(self):
        with mock.patch.object(broadcast.time, "monotonic", lambda: self.now):
            self.now = 1000.0
            self.mounted()
            self.arrive(START)
            self.assertEqual(self.left(), 303)           # 5 min, e a luz verde
            self.now += 100
            self.live.set_value(COUNTDOWN.key, 10)       # precisou de mais tempo
            self.assertEqual(self.left(), 503)
            self.live.set_value(AUTO.key, 0)
            self.assertEqual(self.left(), None)
            self.live.set_value(AUTO.key, 1)
            self.assertEqual(self.left(), 503)
            self.link.event.emit("StreamStateChanged", {"outputActive": False, "outputState": "OBS_WEBSOCKET_OUTPUT_STARTING"})
            self.assertEqual(self.left(), 503)
            self.link.event.emit("StreamStateChanged", {"outputActive": True, "outputState": "OBS_WEBSOCKET_OUTPUT_STARTED"})
            self.assertEqual(self.left(), 603)           # a live começou: a contagem também
            self.now += 700
            self.live.set_value(COUNTDOWN.key, 1)        # já passou: a luz verde aparece antes da troca
            self.assertEqual(self.left(), 3)
            self.arrive(TALK)                            # você já foi para outra
            self.assertEqual(self.left(), None)
            self.link.event.emit("StreamStateChanged", {"outputActive": True, "outputState": "OBS_WEBSOCKET_OUTPUT_STARTED"})
            self.assertEqual(self.left(), None)
            self.arrive(START)
            self.assertEqual(self.left(), 63)
            self.obs_open(False)
            self.assertEqual(self.left(), None)
            self.obs_open()                              # Começando já no ar: ninguém sabe desde quando
            self.assertEqual((self.live.screen, self.left()), (0, None))
        self.arrive(START)
        self.live._green.start(0)
        self.assertTrue(wait_for(lambda: self.obs.on_air == TRACK and self.notices))
        self.assertEqual(self.told(), ("Na pista", "A contagem terminou"))

    def test_race(self):
        self.assertEqual(self.state()["corrida"], [])
        self.pc.names, self.pc.maps = {"le mans ultimate.exe"}, lmu()
        self.watcher.scan()
        self.assertEqual(self.state()["corrida"], ["Le Mans Ultimate"])
        self.watcher.read()
        self.assertEqual(self.state()["corrida"], ["Le Mans Ultimate", "Circuit de la Sarthe", "Ferrari 499P #51"])
        self.watcher.telemetry = Match(playing=True, map="de_dust2")
        self.watcher.telemetry_changed.emit(self.watcher.telemetry)
        self.assertEqual(self.state()["corrida"][1:], ["de_dust2"])
        self.pc.names, self.pc.maps = set(), {}
        self.watcher.scan()
        self.assertEqual(self.state()["corrida"], [])
        self.pc.names, self.pc.maps = {"le mans ultimate.exe"}, lmu()
        self.watcher.scan()
        self.live.close()
        self.assertEqual(self.state()["corrida"], [])

    def test_write_retries(self):
        real, failures = pages.write, [OSError(), OSError()]

        def write(*args):
            if failures:
                raise failures.pop()
            real(*args)
        pages.write = write
        self.addCleanup(setattr, pages, "write", real)
        self.live._write_again.setInterval(1)
        self.live.set_channel("Outro")
        self.assertTrue(wait_for(lambda: self.state()["canal"] == "Outro"))


class ObsServer:
    """O lado do OBS no protocolo: o cumprimento com senha, e uma resposta para cada pedido."""

    def __init__(self, password: str):
        self.password, self.identified = password, 0
        self.server = QWebSocketServer("OBS", QWebSocketServer.SslMode.NonSecureMode)
        assert self.server.listen(QHostAddress("127.0.0.1"))
        self.server.newConnection.connect(self._new)

    def _new(self):
        self.socket = self.server.nextPendingConnection()
        self.socket.textMessageReceived.connect(self._heard)
        self.send(0, {"rpcVersion": 1, "authentication": {"salt": "sal", "challenge": "desafio"}})

    def send(self, op: int, data: dict):
        self.socket.sendTextMessage(json.dumps({"op": op, "d": data}))

    def _heard(self, text: str):
        message = json.loads(text)
        data = message["d"]
        if message["op"] == 1:
            if data["authentication"] != obs.answer(self.password, "sal", "desafio"):
                return self.socket.close(QWebSocketProtocol.CloseCode(4009), "Authentication failed.")
            self.identified += 1
            self.send(2, {"negotiatedRpcVersion": 1})
        elif data["requestType"] == "Cair":
            self.socket.abort()
        else:
            good = data["requestType"] == "Eco"
            self.send(7, {"requestType": data["requestType"], "requestId": data["requestId"], "responseData": data["requestData"] if good else None,
                          "requestStatus": {"result": good, "code": 100 if good else 600, **({} if good else {"comment": "não achei"})}})


class ObsLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.server = ObsServer("senha")
        self.addCleanup(self.server.server.close)
        self.config = os.path.join(tempfile.mkdtemp(), "config.json")
        self.save("senha")
        self.link = ObsLink(config=self.config)
        self.link._retry.setInterval(20)
        self.addCleanup(self.link.set_open, False)

    def save(self, password: str):
        with open(self.config, "w", encoding="utf-8") as f:
            json.dump({"server_password": password, "server_port": self.server.server.serverPort()}, f)

    def ask(self, *kinds: str) -> tuple[list, list]:
        replies, ended = [], []

        def steps():
            for kind in kinds:
                replies.append((yield kind, {"valor": kind}))
        self.link.run(steps(), ended.append)
        self.assertTrue(wait_for(lambda: ended))
        return replies, ended

    def test_answer(self):
        # O exemplo da documentação do obs-websocket
        self.assertEqual(obs.answer("supersecretpassword", "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=", "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY="),
                         "1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4=")

    def test_requests(self):
        self.link.set_open(True)
        self.assertTrue(wait_for(lambda: self.link.state == CONNECTED))
        self.assertEqual(self.ask("Eco", "Eco"), ([{"valor": "Eco"}] * 2, [None]))
        replies, ended = self.ask("Eco", "Outro", "Eco")
        self.assertEqual((len(replies), str(ended[0])), (1, "Outro: não achei"))
        heard = []
        self.link.event.connect(lambda *e: heard.append(e))
        self.server.send(5, {"eventType": "SceneListChanged", "eventData": {"scenes": []}})
        self.assertTrue(wait_for(lambda: heard == [("SceneListChanged", {"scenes": []})]))

    def test_comes_back_after_a_drop(self):
        self.link.set_open(True)
        self.assertTrue(wait_for(lambda: self.link.state == CONNECTED))
        self.assertIsInstance(self.ask("Cair")[1][0], ObsError)
        self.assertTrue(wait_for(lambda: self.server.identified == 2 and self.link.state == CONNECTED))
        self.link.set_open(False)
        self.assertEqual(self.link.state, CLOSED)
        self.assertIsInstance(self.ask("Eco")[1][0], ObsError)

    def test_wrong_password_then_right(self):
        self.save("outra")
        self.link.set_open(True)
        self.assertTrue(wait_for(lambda: self.link.state == DENIED))
        self.save("senha")
        self.assertTrue(wait_for(lambda: self.link.state == CONNECTED))

    def test_no_config(self):
        os.remove(self.config)
        self.link.set_open(True)
        self.assertEqual(self.link.state, REFUSED)
        self.save("senha")
        self.assertTrue(wait_for(lambda: self.link.state == CONNECTED))


WINDOW = textwrap.dedent("""
    import json, os, tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack import broadcast
    from ontrack.devices import hid_link, openffboard, usb
    from ontrack.games import watcher
    from ontrack.ui import window
    from tests import test_broadcast, test_games
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC, nem no OBS dele
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    fake = test_broadcast.FakeObs()
    broadcast.ObsLink = lambda parent: test_broadcast.FakeLink(fake)
    folder = tempfile.mkdtemp()
    window.data_dir = lambda: folder
    pc = test_games.Pc()
    pc.names = set()
    class Watcher(watcher.GameWatcher):
        def __init__(self, parent):
            super().__init__(parent, pc.running, pc.open)
    window.GameWatcher = Watcher
    win = window.MainWindow()
    win.show()
    win.nav_buttons["transmissao"].click()
    page = win.broadcast_page
    now = lambda: [page.obs.title.text(), page.obs.mount.text() if page.obs.mount.isVisible() else None, page.obs.on_air.text()]
    out = {"title": win.title_lbl.text(), "closed": now()}
    pc.names = {"obs64.exe"}
    win.games.scan()
    out["ready"] = now()
    out["cameras"] = [page.obs.combos["camera"].itemText(i) for i in range(page.obs.combos["camera"].count())]
    page.obs.mount.click()
    fake.on_air = "OnTrack - Na pista"
    win.broadcast.link.event.emit("CurrentProgramSceneChanged", {"sceneName": fake.on_air})
    out["mounted"] = [now(), win.toast.text()]
    page.channel.field.setText("Meu canal")
    page.channel.field.editingFinished.emit()
    page.link.field.setText("https://exemplo.com")
    page.link.field.editingFinished.emit()
    out["bad"] = [page.link.note.text(), win.broadcast.live]
    page.link.field.setText("https://youtu.be/4t4AQ15yj1M")
    page.link.field.editingFinished.emit()
    out["good"] = [win.broadcast.live in page.link.note.text(), win.broadcast.live, win.broadcast.channel]
    out["on_air"] = win.box_screen.on_air                # a tecla da button box
    win.box_control.scene_asked.emit("conversa")
    out["asked"] = [win.box_screen.on_air, fake.pages]
    win.close()
    out["left"] = win.broadcast.link.state
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_broadcast_screen(self):
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "title": "Transmissão",
            "closed": ["OBS fechado", None, ""],
            "ready": ["Pronto para montar", "Montar no OBS", ""],
            "cameras": ["Webcam", "Uma nova câmera"],
            "mounted": [["Montado no OBS", "Montar de novo", "Na cena: Na pista"], "As cinco cenas estão no OBS."],
            "bad": ["Este não parece ser o link de uma live do YouTube.", ""],
            "good": [True, "4t4AQ15yj1M", "Meu canal"],
            "on_air": 1,
            "asked": [3, ["ontrackSair"]],
            "left": "fechado",
        })
        self.assertEqual(r.stderr.strip(), "")


if __name__ == "__main__":
    unittest.main()
