"""As abas da button box: os botões ao vivo, as teclas da tela dela (screen_page.py), o modo OnTrack e o firmware."""

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..board import CONNECTED
from ..box_control import BoxControl
from ..devices import box
from ..devices.box import BoxDevice, plain_buttons
from . import theme
from .buttons_page import ButtonsPage
from .games_page import ProfileCombo
from .lamps import ButtonGlow, draw_lamp
from .ontrack_view import OnTrackView
from .overlay import Overlay
from .pages import Page, grid_of
from .screen_page import ScreenPage
from .theme import qc
from .widgets import SettingCard, card, label

BUTTONS = plain_buttons(box.DEMO_INFO["buttons"], box.DEMO_INFO["encoders"])      # os da montagem do firmware/button-box/src/config.h
COLUMNS = 4

# Onde fica cada botão no desenho (1000 x 760), na ordem dos números: os 12, o clique de cada encoder e os giros
SIZE = 1000, 760
KNOBS = (205, 610), (795, 610)
SPOTS = (*((200 + 200 * (i % COLUMNS), 110 + 140 * (i // COLUMNS)) for i in range(BUTTONS)), *KNOBS,
         *((x + side, y) for x, y in KNOBS for side in (-115, 115)))
MODE, MODE_R = (500, 610), 58


class BoxPicture(QWidget):
    """Um esquema: a posição de cada botão na caixa de verdade é de quem monta."""

    def __init__(self, device: BoxDevice, glow: ButtonGlow):
        super().__init__()
        self.device, self.glow = device, glow
        self.setMinimumSize(300, 228)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        glow.changed.connect(self.update)
        device.mode_changed.connect(self.update)
        device.changed.connect(self.update)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = min(self.width() / SIZE[0], self.height() / SIZE[1])
        p.translate((self.width() - SIZE[0] * k) / 2, (self.height() - SIZE[1] * k) / 2)
        p.setPen(QPen(qc(theme.BORDER_HI), 2))
        p.setBrush(qc(theme.CARD_HI))
        p.drawRoundedRect(QRectF(1, 1, SIZE[0] * k - 2, SIZE[1] * k - 2), 40 * k, 40 * k)
        p.setBrush(qc(theme.INPUT))
        for x, y in KNOBS:
            p.drawEllipse(QPointF(x * k, y * k), 78 * k, 78 * k)
        on = self.device.commanding
        p.setPen(QPen(qc(theme.ACCENT if on else theme.BORDER_HI), 2))
        p.setBrush(qc(theme.ACCENT_DIM if on else theme.INPUT))
        p.drawEllipse(QPointF(MODE[0] * k, MODE[1] * k), MODE_R * k, MODE_R * k)
        f = QFont(self.font())
        f.setPixelSize(max(1, round(28 * k)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(qc("#FFFFFF" if on else theme.MUTED))
        p.drawText(QRectF((MODE[0] - MODE_R) * k, (MODE[1] - MODE_R) * k, 2 * MODE_R * k, 2 * MODE_R * k), Qt.AlignmentFlag.AlignCenter, "MODO")
        if len(self.glow.levels) == len(SPOTS):     # outra montagem: a lista do lado mostra os botões
            for i, (x, y) in enumerate(SPOTS):
                draw_lamp(p, QPointF(x * k, y * k), (44 if i < BUTTONS else 30) * k, i + 1, self.glow.levels[i])


class ControlPage(Page):
    title = "Modo OnTrack"
    subtitle = "Com o jogo aberto, aperte MODO: os botões passam a mudar os ajustes, e o jogo não vê nada."

    def __init__(self, device: BoxDevice, control: BoxControl, overlay: Overlay):
        super().__init__()
        self.device, self.control = device, control

        box_ = card()
        row = QHBoxLayout(box_)
        row.setContentsMargins(18, 16, 14, 16)
        row.setSpacing(14)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label("Como usar", "cardTitle"))
        texts.addWidget(label("O encoder 1 escolhe o ajuste e o encoder 2 muda o valor. Um perfil só entra quando você aperta o encoder 2. "
                              "O que mudou aparece por cima do jogo. Para voltar, aperte MODO de novo.", "cardHelp", wrap=True))
        texts.addWidget(label("A tela dela acompanha, na aba Ajustes, e lá também dá para tocar. Com o carro na pista, o toque só mostra: "
                              "aperte MODO para poder mudar.", "cardHelp", wrap=True))
        texts.addWidget(label("As mudanças valem na hora. Para continuarem depois de desligar a base, use Gravar na placa.", "faint", wrap=True))
        row.addLayout(texts, 1)
        side = QVBoxLayout()
        side.setSpacing(8)
        self.mode_lbl = label("", "chip")
        side.addWidget(self.mode_lbl, 0, Qt.AlignmentFlag.AlignRight)
        self.preview_btn = QPushButton("Ver o aviso")
        self.preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_btn.clicked.connect(lambda: overlay.show_notice(control.menu()))
        side.addWidget(self.preview_btn)
        side.addStretch()
        row.addLayout(side)
        self.body.addWidget(box_)

        box_ = card()
        lay = QVBoxLayout(box_)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(4)
        lay.addWidget(label("O que cada botão faz", "cardTitle"))
        lay.addWidget(label("Ajustar deixa aquele ajuste pronto no encoder 2, sem precisar procurar com o 1. Luzes apagadas voltam quando o "
                            "jogo fecha. As telas da transmissão são as que você montou no OBS, em Transmissão.", "cardHelp", wrap=True))
        lay.addSpacing(8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.combos: list[ProfileCombo] = []
        half = -(-BUTTONS // 2)
        for i in range(BUTTONS):
            combo = ProfileCombo()
            combo.setMaximumWidth(16777215)          # a lista de funções tem nomes compridos
            combo.setAccessibleName(f"Função do botão {i + 1}")
            combo.activated.connect(lambda _, i=i: self._choose(i))
            grid.addWidget(label(f"Botão {i + 1}", "muted"), i % half, 3 * (i // half))
            grid.addWidget(combo, i % half, 3 * (i // half) + 1)
            self.combos.append(combo)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(2, 16)
        grid.setColumnStretch(4, 1)
        lay.addLayout(grid)
        self.body.addWidget(box_)
        self.body.addLayout(grid_of([SettingCard(p, device) for p in (box.BACK,)]))
        self.body.addStretch()
        device.mode_changed.connect(self._show_mode)
        device.changed.connect(self._show_mode)
        self._show_mode()
        self.refresh()

    def _show_mode(self, _=None):
        self.mode_lbl.setText("Com o OnTrack" if self.device.commanding else "Com o jogo")
        self.mode_lbl.setVisible(self.device.state == CONNECTED)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()                               # os perfis podem ter mudado em outra tela

    def refresh(self):
        choices = self.control.choices()
        for i, combo in enumerate(self.combos):
            combo.clear()
            for action, text in choices:
                combo.addItem(text, action)
            combo.setCurrentIndex(max(0, combo.findData(self.control.action(i + 1))))

    def _choose(self, i: int):
        self.control.store.set_button(i + 1, self.combos[i].currentData())


class BoxView(OnTrackView):
    def __init__(self, device: BoxDevice, control: BoxControl, overlay: Overlay, prefs: QSettings):
        buttons = ButtonsPage(device, "Aperte um botão na button box: ele acende aqui. Os números são os mesmos do jogo.",
                              lambda glow: BoxPicture(device, glow), (box.ENCMS, box.DEBOUNCE))
        super().__init__(device, prefs, "box_page", "Ligue a sua button box", "Ligue o cabo USB dela. Ela é encontrada sozinha.",
                         [("Botões", "buttons", buttons), ("Tela", "screen", ScreenPage(device, control)),
                          ("Modo OnTrack", "wheel", ControlPage(device, control, overlay))])
