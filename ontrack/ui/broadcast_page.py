"""Transmissão: monta as cenas no OBS, e escolhe o que aparece nelas."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .. import broadcast
from ..broadcast import Broadcast, obs, scenes
from ..devices.device import BUSY, OFF, ON
from . import theme
from .brand import ASSETS
from .games_page import ProfileCombo
from .home import StatusDot
from .pages import Page, grid_of
from .theme import qc
from .widgets import SettingCard, label, section


class ObsCard(QFrame):
    """Como está a conversa com o OBS, e o que dá para fazer agora."""

    def __init__(self, live: Broadcast):
        super().__init__()
        self.setObjectName("card")
        self.live = live
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.dot = StatusDot()
        top.addWidget(self.dot)
        self.title = label("", "deviceTitle")
        top.addWidget(self.title)
        top.addStretch()
        self.on_air = label("", "chip")
        top.addWidget(self.on_air)
        lay.addLayout(top)
        self.text = label("", "muted", wrap=True)
        lay.addWidget(self.text)

        self.tools = QWidget()
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.combos: dict[str, ProfileCombo] = {}
        for name, text in (("camera", "Câmera"), ("jogo", "Jogo")):
            combo = ProfileCombo()
            combo.setMaximumWidth(230)
            combo.setAccessibleName(f"{text} no OBS")
            combo.activated.connect(lambda i, name=name, combo=combo: live.set_source(name, combo.itemData(i)))
            self.combos[name] = combo
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(text, "cardHelp"))
            col.addWidget(combo)
            row.addLayout(col, 1)
        row.addStretch()
        self.remove = QPushButton("Tirar do OBS")
        self.remove.setObjectName("ghost")
        self.remove.clicked.connect(self._remove)
        self.mount = QPushButton()
        self.mount.clicked.connect(live.mount)
        for button in (self.remove, self.mount):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addWidget(self.tools)
        live.changed.connect(self.refresh)
        live.watcher.obs_changed.connect(lambda _: self.refresh())
        self.refresh()

    def _now(self) -> tuple[str, str, str]:
        """A bolinha, o título e o texto."""
        found, state = self.live.found, self.live.link.state
        if not self.live.watcher.obs:
            return OFF, "OBS fechado", "Abra o OBS: o OnTrack se liga nele sozinho."
        if state == obs.REFUSED:
            return BUSY, "Falta ligar o OBS ao OnTrack", (
                "É uma vez só. No OBS, abra o menu <b>Ferramentas</b> e clique em <b>Configurações do servidor WebSocket</b>. "
                "Marque <b>Ativar servidor WebSocket</b> e confirme. A conversa fica dentro deste PC.")
        if state == obs.DENIED:
            return BUSY, "O OBS não aceitou a senha", (
                "Ele guarda essa senha neste PC, e a que está guardada não serviu. No OBS, em <b>Ferramentas</b>, <b>Configurações do servidor "
                "WebSocket</b>, clique em <b>Gerar senha</b> e confirme.")
        if not found:
            return BUSY, "Falando com o OBS", ""
        if not found.any_mounted:
            return ON, "Pronto para montar", (
                "O OnTrack cria cinco cenas novas no OBS, com o nome dele na frente. As suas cenas ficam como estão, e a que está no ar "
                "não muda.")
        if not found.mounted:
            return BUSY, "Faltam cenas no OBS", "Alguma das cinco cenas foi apagada. Monte de novo para ela voltar."
        return ON, "Montado no OBS", (
            "Troque de tela pelas cenas do OBS ou pela button box. A câmera e o jogo de baixo valem só para as cenas do OnTrack.")

    def refresh(self):
        level, title, text = self._now()
        self.dot.set(level)
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        found = self.live.found
        self.tools.setVisible(bool(found))
        screen = next((s for s in scenes.SCREENS if found and s.scene == found.on_air), None)
        self.on_air.setText(f"Na cena: {screen.name}" if screen else "")
        self.on_air.setVisible(bool(screen))
        if not found:
            return
        for name, combo in self.combos.items():
            combo.clear()
            for source in self.live.cameras if name == "camera" else self.live.games:
                new = "Uma nova câmera" if source == scenes.CAMERA else "Captura automática" if source == scenes.GAME else source
                combo.addItem(new, source)
            combo.setCurrentIndex(combo.findData(self.live.source(name)))
        self.mount.setText("Montar de novo" if found.any_mounted else "Montar no OBS")
        self.mount.setObjectName("" if found.mounted else "primary")
        self.mount.style().polish(self.mount)
        self.remove.setVisible(found.any_mounted)
        for button in (self.mount, self.remove):
            button.setEnabled(not self.live.busy)

    def _remove(self):
        answer = QMessageBox.question(self, "Tirar do OBS", "Tirar do OBS as cenas e as fontes do OnTrack? As suas ficam como estão.",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.live.unmount()


class TextCard(QFrame):
    """Um ajuste de escrever."""

    def __init__(self, title: str, help: str, hint: str, text: str):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(6)
        lay.addWidget(label(title, "cardTitle"))
        lay.addWidget(label(help, "cardHelp", wrap=True))
        lay.addStretch()
        self.field = QLineEdit(text)
        self.field.setPlaceholderText(hint)
        self.field.setAccessibleName(title)
        lay.addWidget(self.field)
        self.note = label("", "cardHelp", wrap=True)
        self.note.hide()
        lay.addWidget(self.note)

    def say(self, text: str, color: str = theme.MUTED):
        self.note.setText(text)
        self.note.setStyleSheet(f"color: {color};")
        self.note.setVisible(bool(text))


class PlacesPicture(QWidget):
    """A tela Na pista em miniatura, com cada coisa no lugar dela."""

    def __init__(self, live: Broadcast):
        super().__init__()
        self.live = live
        self.setFixedSize(384, 216)
        live.value_changed.connect(lambda *_: self.update())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(shape)
        p.scale(self.width() / scenes.WIDTH, self.height() / scenes.HEIGHT)
        p.setPen(Qt.PenStyle.NoPen)
        ground = lambda color, *points: (p.setBrush(QColor(color)), p.drawPolygon(QPolygonF([QPointF(*at) for at in points])))
        ground("#31404E", (0, 0), (2560, 0), (2560, 700), (0, 700))
        ground("#26352A", (0, 640), (2560, 640), (2560, 1440), (0, 1440))
        ground("#2D3138", (1180, 640), (1380, 640), (2350, 1440), (210, 1440))
        on = {name: bool(self.live.values[param.key]) for name, param in
              (("camera", broadcast.CAMERA), ("chat", broadcast.CHAT), ("bar", broadcast.BAR))}
        places = scenes.places(self.live.values[broadcast.CORNER.key], on["camera"], on["bar"])["pista"]
        if on["bar"]:
            p.setBrush(qc(theme.BG, 235))
            p.drawRect(QRectF(0, 1372, 2560, 68))
            p.setBrush(qc(theme.MUTED))
            for x, w in ((56, 260), (380, 190), (630, 220), (2410, 94)):
                p.drawRect(QRectF(x, 1398, w, 18))
        if on["chat"]:
            x, y, w, h = places["chat"]
            for i, length in enumerate((.72, .9, .5, .8, .62)):
                p.setBrush(qc(theme.BG, 235))
                p.drawRoundedRect(QRectF(x, y + h - 84 * (5 - i), w, 70), 12, 12)
                p.setBrush(qc(theme.CYAN))
                p.drawRect(QRectF(x + 24, y + h - 84 * (5 - i) + 26, 90, 18))
                p.setBrush(qc(theme.TEXT))
                p.drawRect(QRectF(x + 132, y + h - 84 * (5 - i) + 26, (w - 170) * length, 18))
        if on["camera"]:
            x, y, w, h = places["camera"]
            p.setPen(QPen(Qt.GlobalColor.white, 12))
            p.setBrush(QColor("#4A5466"))
            p.drawRect(QRectF(x, y, w, h))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc(theme.MUTED))
            p.drawEllipse(QPointF(x + w / 2, y + h * .42), 52, 62)
            p.drawChord(QRectF(x + w / 2 - 130, y + h * .7, 260, h * .6), 0, 180 * 16)
            p.setBrush(qc(theme.ACCENT))
            p.drawPolygon(QPolygonF([QPointF(x - 14, y + h - 40), QPointF(x + 300, y + h - 40), QPointF(x + 284, y + h + 34), QPointF(x - 30, y + h + 34)]))


class ScreenCard(QFrame):
    """Uma das telas, com o botão que a abre no navegador."""

    def __init__(self, screen: scenes.Screen, folder: str):
        super().__init__()
        self.setObjectName("card")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 14, 18, 14)
        row.setSpacing(16)
        picture = QLabel()
        photo = QPixmap(os.path.join(ASSETS, "miniaturas", screen.page.replace(".html", ".jpg")))
        photo.setDevicePixelRatio(photo.width() / 192)
        picture.setPixmap(photo)
        picture.setFixedSize(192, 108)
        row.addWidget(picture)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(screen.name, "cardTitle"))
        col.addWidget(label(screen.help, "cardHelp", wrap=True))
        col.addStretch()
        look = QPushButton("Ver")
        look.setCursor(Qt.CursorShape.PointingHandCursor)
        look.setToolTip("Abre no navegador, com uma câmera e um chat de exemplo")
        look.setAccessibleName(f"Ver a tela {screen.name}")
        look.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.join(folder, screen.page))))
        col.addWidget(look, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(col, 1)


class BroadcastPage(Page):
    title = "Transmissão"
    subtitle = "As telas da sua live, prontas no OBS, com o jogo, a pista e o carro de agora."

    def __init__(self, live: Broadcast):
        super().__init__()
        self.live = live
        self.body.addWidget(section("OBS"))
        self.obs = ObsCard(live)
        self.body.addWidget(self.obs)
        self.body.addSpacing(6)

        self.body.addWidget(section("A live"))
        self.link = TextCard("Link da live no YouTube", "Cole aqui a cada live nova, e o chat dela aparece nas telas. Vale o link do vídeo ou o da página "
                             "da live no YouTube Studio.", "https://www.youtube.com/watch?v=…",
                             f"https://www.youtube.com/watch?v={live.live}" if live.live else "")
        self.link.field.editingFinished.connect(self._set_live)
        self.channel = TextCard("Nome do canal", "Aparece em todas as telas.", "O nome do seu canal", live.channel)
        self.channel.field.editingFinished.connect(lambda: live.set_channel(self.channel.field.text()))
        self.body.addLayout(grid_of([self.link, self.channel, SettingCard(broadcast.COUNTDOWN, live), SettingCard(broadcast.AUTO, live)]))
        self.body.addSpacing(6)

        self.body.addWidget(section("Na pista"))
        row = QHBoxLayout()
        row.setSpacing(14)
        frame = QFrame()
        frame.setObjectName("card")
        around = QVBoxLayout(frame)
        around.setContentsMargins(14, 14, 14, 14)
        around.addWidget(PlacesPicture(live), 0, Qt.AlignmentFlag.AlignCenter)
        row.addWidget(frame)
        col = QVBoxLayout()
        col.setSpacing(14)
        col.addWidget(SettingCard(broadcast.CORNER, live))
        col.addWidget(SettingCard(broadcast.BAR, live))
        row.addLayout(col, 1)
        self.body.addLayout(row)
        self.body.addLayout(grid_of([SettingCard(broadcast.CAMERA, live), SettingCard(broadcast.CHAT, live)]))
        self.body.addSpacing(6)

        self.body.addWidget(section("As cinco telas"))
        self.body.addWidget(label("Na button box, para trocar sem sair do jogo: aperte MODO e um dos botões 7 a 11, ou ponha as telas nas teclas da "
                                  "tela dela. Os botões e as teclas são escolhidos em Button box OnTrack.", "muted", wrap=True))
        self.body.addLayout(grid_of([ScreenCard(s, live.folder) for s in scenes.SCREENS]))
        self.body.addStretch()
        self._say_live()

    def showEvent(self, e):
        super().showEvent(e)
        self.live.want()

    def _set_live(self):
        if self.live.set_live(self.link.field.text()):
            self._say_live()
        else:
            self.link.say("Este não parece ser o link de uma live do YouTube.", theme.YELLOW)

    def _say_live(self):
        self.link.say(f"Mostrando o chat da live {self.live.live}. Se ele não aparecer, veja se o chat está ligado nela." if self.live.live else "")
