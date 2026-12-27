"""As cenas que o OnTrack monta no OBS: o que entra em cada uma, em que lugar, e os pedidos para chegar lá.

Só mexe nas cenas e fontes que têm o nome dele. As suas ficam como estão: a câmera e a captura que você já tem
entram também nas cenas novas, sem mudar nada nelas.
"""

from dataclasses import dataclass, field, replace

from .obs import Steps

WIDTH, HEIGHT = 2560, 1440               # o tamanho em que as telas foram desenhadas
PREFIX = "OnTrack - "
CAMERA, GAME = f"{PREFIX}Câmera", f"{PREFIX}Jogo"          # as que ele cria, para quem não escolher uma das suas
CHAT, BIG_CHAT = f"{PREFIX}Chat", f"{PREFIX}Chat grande"
CAMERA_KINDS = "dshow_input", "ndi_source", "droidcam_obs"
GAME_KINDS = "game_capture", "monitor_capture", "window_capture"
RIGHT, BELOW = 1, 2                      # o canto da câmera e do chat na pista: a soma dos lados

Box = tuple[int, int, int, int]          # x, y, largura e altura


@dataclass(frozen=True)
class Screen:
    key: str                             # o mesmo data-tela da página
    name: str
    page: str
    help: str

    @property
    def scene(self) -> str:
        return PREFIX + self.name


SCREENS = (
    Screen("inicio", "Começando", "comecando.html", "A contagem, com as luzes de largada no aro."),
    Screen("pista", "Na pista", "na-pista.html", "O jogo, com a câmera, o chat e o rodapé."),
    Screen("volto", "Já volto", "ja-volto.html", "Para o café, com há quanto tempo você saiu. O microfone continua ligado: silencie no OBS."),
    Screen("conversa", "Conversa", "conversa.html", "A câmera grande, e o chat do lado."),
    Screen("fim", "Encerramento", "encerramento.html", "A bandeirada."),
)


def places(corner: int, camera: bool, bar: bool) -> dict[str, dict[str, Box]]:
    """Onde ficam a câmera e o chat em cada tela."""
    margin, width, chat, name = 56, 560, 480, 34           # o nome do canal passa da borda da câmera
    height = width * 9 // 16
    x = WIDTH - margin - width if corner & RIGHT else margin
    taken = height + name + 36 if camera else 0
    if corner & BELOW:
        bottom = HEIGHT - (68 if bar else 0) - margin
        camera_y, chat_y = bottom - name - height, bottom - taken - chat
    else:
        camera_y, chat_y = margin, margin + taken
    poster = {"chat": (140, HEIGHT - 84 - chat, width, chat)}
    return {"inicio": poster, "volto": poster, "fim": poster,
            "pista": {"camera": (x, camera_y, width, height), "chat": (x, chat_y, width, chat)},
            "conversa": {"camera": (124, 120, 1660, 934), "chat": (1870, 114, 570, 1200)}}


@dataclass(frozen=True)
class Plan:
    folder: str                          # onde estão as páginas
    places: dict[str, dict[str, Box]]
    camera: str = CAMERA                 # as fontes do OBS; vazio: sem câmera
    game: str = GAME
    show_camera: bool = True             # na pista
    show_chat: bool = True
    chat_css: dict[str, str] = field(default_factory=dict)          # CHAT e BIG_CHAT


@dataclass(frozen=True)
class Item:
    source: str
    box: Box
    kind: str
    settings: dict
    shown: bool = True
    fill: bool = True                    # corta o que sobra, em vez de deixar faixas


def items(plan: Plan, screen: Screen) -> list[Item]:
    """O que vai em cada cena, de baixo para cima."""
    everything, at = (0, 0, WIDTH, HEIGHT), plan.places[screen.key]
    game = lambda box: Item(plan.game, box, "game_capture", {"capture_mode": "any_fullscreen"}, fill=False)
    camera = lambda shown: Item(plan.camera, at["camera"], "dshow_input", {}, shown)
    out = []
    if screen.key == "pista":
        out.append(game(everything))
        if plan.camera:
            out.append(camera(plan.show_camera))
    elif screen.key == "conversa":       # sem câmera, a moldura mostra o jogo
        out.append(camera(True) if plan.camera else game(at["camera"]))
    out.append(Item(f"{PREFIX}Tela {screen.name}", everything, "browser_source", _page(plan, screen.page, everything)))
    chat = BIG_CHAT if screen.key == "conversa" else CHAT
    out.append(Item(chat, at["chat"], "browser_source", _page(plan, "chat.html", at["chat"], plan.chat_css.get(chat, "")),
                    plan.show_chat or screen.key != "pista"))
    return out


def _page(plan: Plan, name: str, box: Box, css: str = "") -> dict:
    return {"is_local_file": True, "local_file": f"{plan.folder}/{name}".replace("\\", "/"), "width": box[2], "height": box[3], "css": css,
            "shutdown": True}


# ---------- os pedidos (veja ObsLink.run) ----------

@dataclass(frozen=True)
class Survey:
    """O que o OBS tem agora."""
    scenes: frozenset[str] = frozenset()
    on_air: str = ""
    cameras: tuple[str, ...] = ()
    games: tuple[str, ...] = ()
    inputs: frozenset[str] = frozenset()         # todas as fontes, pelo nome

    def showing(self, scene: str) -> "Survey":
        return replace(self, on_air=scene)

    @property
    def mounted(self) -> bool:
        return all(s.scene in self.scenes for s in SCREENS)

    @property
    def any_mounted(self) -> bool:
        return any(s.scene in self.scenes for s in SCREENS)


def survey(found: list[Survey]) -> Steps:
    """Põe a resposta em `found`."""
    scenes = yield "GetSceneList", {}
    inputs = (yield "GetInputList", {})["inputs"]
    of = lambda kinds, mine: tuple(sorted(i["inputName"] for i in inputs if i["unversionedInputKind"] in kinds and i["inputName"] != mine))
    found.append(Survey(frozenset(s["sceneName"] for s in scenes["scenes"]), scenes.get("currentProgramSceneName") or "",
                        of(CAMERA_KINDS, CAMERA), of(GAME_KINDS, GAME), frozenset(i["inputName"] for i in inputs)))


def mount(plan: Plan, only: tuple[str, ...] = (), leaving: frozenset[str] = frozenset()) -> Steps:
    """Cria o que falta e põe cada coisa no lugar. `only`: só estas telas; `leaving`: fontes suas que saem das cenas dele."""
    video = yield "GetVideoSettings", {}
    zoom = min(video["baseWidth"] / WIDTH, video["baseHeight"] / HEIGHT)
    left, top = (video["baseWidth"] - WIDTH * zoom) / 2, (video["baseHeight"] - HEIGHT * zoom) / 2
    scenes = {s["sceneName"] for s in (yield "GetSceneList", {})["scenes"]}
    inputs = {i["inputName"] for i in (yield "GetInputList", {})["inputs"]}
    for screen in SCREENS:
        if only and screen.key not in only:
            continue
        here = {"sceneName": screen.scene}
        if screen.scene not in scenes:
            yield "CreateScene", here
        found = {i["sourceName"]: i["sceneItemId"] for i in (yield "GetSceneItemList", here)["sceneItems"]}
        wanted = items(plan, screen)
        for name in leaving & found.keys() - {i.source for i in wanted}:
            yield "RemoveSceneItem", {**here, "sceneItemId": found[name]}
        for index, item in enumerate(wanted):
            if item.source not in inputs:
                made = yield "CreateInput", {**here, "inputName": item.source, "inputKind": item.kind, "inputSettings": item.settings}
                inputs.add(item.source)
            else:
                if item.kind == "browser_source":
                    yield "SetInputSettings", {"inputName": item.source, "inputSettings": item.settings}
                made = ({"sceneItemId": found[item.source]} if item.source in found else
                        (yield "CreateSceneItem", {**here, "sourceName": item.source}))
            it = {**here, "sceneItemId": made["sceneItemId"]}
            x, y, width, height = item.box
            yield "SetSceneItemTransform", {**it, "sceneItemTransform": {
                "positionX": left + x * zoom, "positionY": top + y * zoom, "rotation": 0, "alignment": 5, "boundsAlignment": 0,
                "boundsType": "OBS_BOUNDS_SCALE_OUTER" if item.fill else "OBS_BOUNDS_SCALE_INNER", "cropToBounds": item.fill,
                "boundsWidth": width * zoom, "boundsHeight": height * zoom, "cropLeft": 0, "cropTop": 0, "cropRight": 0, "cropBottom": 0}}
            yield "SetSceneItemEnabled", {**it, "sceneItemEnabled": item.shown}
            yield "SetSceneItemIndex", {**it, "sceneItemIndex": index}


def cover() -> Steps:
    """Avisa a tela que está no ar que ela vai sair: o quadriculado dela cobre tudo, e o da outra descobre (telas.js)."""
    yield "CallVendorRequest", {"vendorName": "obs-browser", "requestType": "emit_event",
                                "requestData": {"event_name": "ontrackSair", "event_data": {}}}


def show(screen: Screen) -> Steps:
    yield "SetCurrentProgramScene", {"sceneName": screen.scene}


def refresh_chat(plan: Plan) -> Steps:
    """O texto do visual leva o código da live: quando ele muda, o OBS abre a página de novo."""
    for name, css in plan.chat_css.items():
        yield "SetInputSettings", {"inputName": name, "inputSettings": {"css": css}}


def unmount() -> Steps:
    """Tira as cenas e as fontes dele. A câmera e a captura que já eram suas ficam."""
    scenes = {s["sceneName"] for s in (yield "GetSceneList", {})["scenes"]}
    for screen in SCREENS:
        if screen.scene in scenes:
            yield "RemoveScene", {"sceneName": screen.scene}
    mine = {CAMERA, GAME, CHAT, BIG_CHAT, *(f"{PREFIX}Tela {s.name}" for s in SCREENS)}
    for name in sorted(mine & {i["inputName"] for i in (yield "GetInputList", {})["inputs"]}):
        yield "RemoveInput", {"inputName": name}
