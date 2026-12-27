"""Telas da base OpenFFBoard: as abas, a tela de conexão e os botões do topo."""

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from .. import settings
from ..board import CONNECTED, DISCONNECTED, Board
from ..devices.openffboard import BaseDevice
from ..devices.rim import RimDevice
from ..profiles import ProfileStore
from ..rotation import Rotation
from ..shortcuts import Shortcuts
from . import icons, theme
from .device_view import DeviceView
from .overlay import Overlay
from .pages import ConnectPage, DashboardPage, ProfilesPage, SettingsPage
from .shortcuts_page import ShortcutsPage
from .widgets import label

PROFILES, SHORTCUTS = 4, 5        # as abas que abrem sem a base conectada


class BaseView(DeviceView):
    disconnect_clicked = Signal()
    profile_applied = Signal(str)

    def __init__(self, device: BaseDevice, rim: RimDevice, store: ProfileStore, shortcuts: Shortcuts, rotation: Rotation,
                 overlay: Overlay, prefs: QSettings):
        board = device.board
        self.connect_page = ConnectPage()
        self.dashboard = DashboardPage(board)
        self.profiles = profiles = ProfilesPage(board, rim, store)
        super().__init__(prefs, "page", self.connect_page, [
            ("Painel", "dashboard", self.dashboard),
            ("Força e rotação", "wheel", SettingsPage(
                board, "Força e rotação", "Quanto o volante empurra e até onde ele gira.", [
                    ("Força", "", [settings.POWER, settings.FXRATIO, settings.EXPO, settings.MAXSPEED]),
                    ("Rotação e batente", "", [settings.DEGREES, settings.ESGAIN, settings.INVERT]),
                ])),
            ("Efeitos", "effects", SettingsPage(
                board, "Efeitos", "Sensação do volante: peso, atrito e o quanto cada efeito do jogo chega até você.", [
                    ("Efeitos do volante", "Sempre ativos, mesmo sem jogo. Somam com o que o jogo manda.", settings.WHEEL_FX),
                    ("Efeitos do jogo", "Ganho de cada tipo de efeito que o jogo envia.", settings.GAME_FX),
                ])),
            ("Filtros", "filter", SettingsPage(
                board, "Filtros", "Suavizam a força para tirar ruído e vibração.", [
                    ("Força constante", "A força principal dos jogos de corrida (o \"peso\" do carro).", settings.CF_FILTER),
                    ("Efeitos condicionais", "Filtros do amortecimento, atrito e inércia.", settings.COND_FILTER),
                    ("Driver do motor", "", settings.TMC_FILTER),
                ])),
            ("Perfis", "profiles", profiles),
            ("Atalhos", "keyboard", ShortcutsPage(shortcuts, rotation, overlay)),
        ], always=(PROFILES, SHORTCUTS))
        self.device = device

        self.disconnect_btn = QPushButton("Desconectar")
        self.disconnect_btn.setObjectName("ghost")
        self.disconnect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.disconnect_btn.clicked.connect(self.disconnect_clicked)
        self.bar.addWidget(self.disconnect_btn)

        self.connect_page.connect_port.connect(device.connect_port)
        self.connect_page.start_demo.connect(device.start_demo)
        device.ports_changed.connect(self.connect_page.set_ports)
        profiles.profile_applied.connect(self.profile_applied)
        board.state_changed.connect(self._on_state)
        self._on_state(board.state)

    def _on_state(self, state: str):
        self.disconnect_btn.setVisible(state != DISCONNECTED)
        self.set_ready(state == CONNECTED)


class BaseActions(QWidget):
    """Perfil em uso, "Gravar na placa" e "Parar motor". Ficam no topo do app inteiro, e só
    aparecem com a base conectada."""

    save_clicked = Signal()
    profile_clicked = Signal()

    def __init__(self, board: Board):
        super().__init__()
        self.board = board
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.profile_lbl = label("", "chip")
        self.profile_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.profile_lbl.mousePressEvent = lambda e: self.profile_clicked.emit()
        lay.addWidget(self.profile_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.save_btn = QPushButton("  Gravar na placa")
        self.save_btn.setIcon(icons.icon("save", theme.TEXT, 16))
        self.save_btn.setToolTip("Grava os ajustes na memória da placa para valerem depois de desligar (Ctrl+S)")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_clicked)
        lay.addWidget(self.save_btn)

        self.estop_btn = QPushButton("  Parar motor")
        self.estop_btn.setObjectName("estop")
        self.estop_btn.setCheckable(True)
        self.estop_btn.setIcon(icons.icon("stop", theme.RED, 16, active="#FFFFFF"))
        self.estop_btn.setToolTip("Parada de emergência: corta a força do motor na hora")
        self.estop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.estop_btn.clicked.connect(self._estop)
        lay.addWidget(self.estop_btn)

        board.state_changed.connect(self._on_state)
        board.dirty_changed.connect(self._on_dirty)
        board.telemetry.connect(lambda t: self._show_stopped(t.get("estop") == 1))

    def set_profile(self, name: str):
        self.profile_lbl.setText(f"Perfil: {name}" if name else "Sem perfil")

    def _on_state(self, state: str):
        self.setVisible(state == CONNECTED)
        if state != CONNECTED:
            self._show_stopped(False)
            self._on_dirty(False)

    def _show_stopped(self, stopped: bool):
        self.estop_btn.setChecked(stopped)
        self.estop_btn.setText("  Motor parado · liberar" if stopped else "  Parar motor")

    def _estop(self):
        on = self.estop_btn.isChecked()
        self.board.set_estop(on)
        self._show_stopped(on)

    def _on_dirty(self, dirty: bool):
        self.save_btn.setObjectName("primary" if dirty else "")
        self.save_btn.setIcon(icons.icon("save", "#FFFFFF" if dirty else theme.TEXT, 16))
        self.save_btn.setText("  Gravar na placa •" if dirty else "  Gravar na placa")
        self.save_btn.style().unpolish(self.save_btn)
        self.save_btn.style().polish(self.save_btn)
