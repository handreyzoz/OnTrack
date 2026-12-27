"""Aba Botões do aro e da button box: o desenho com cada botão acendendo, a lista dos nomes e os ajustes."""

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from ..devices.box import BoxDevice
from ..devices.rim import RimDevice
from ..settings import Param
from .lamps import ButtonGlow, LampList
from .pages import Page, grid_of
from .widgets import SettingCard, card, label, section


class ButtonsPage(Page):
    title = "Botões"

    def __init__(self, device: RimDevice | BoxDevice, subtitle: str, make_picture, params: tuple[Param, ...]):
        """`make_picture(glow)` cria o desenho."""
        super().__init__()
        self.device, self.subtitle = device, subtitle
        self.glow = ButtonGlow(self)
        top = QHBoxLayout()
        top.setSpacing(14)
        photo = card()
        pl = QVBoxLayout(photo)
        pl.setContentsMargins(18, 18, 18, 18)
        pl.addWidget(make_picture(self.glow))
        top.addWidget(photo, 6)
        names = card()
        nl = QVBoxLayout(names)
        nl.setContentsMargins(18, 16, 18, 16)
        nl.setSpacing(10)
        nl.addWidget(label("Botões", "cardTitle"))
        self.list = LampList(self.glow)
        nl.addWidget(self.list)
        nl.addStretch()
        top.addWidget(names, 4)
        self.body.addLayout(top, 1)
        self.body.addWidget(section("Ajustes"))
        self.body.addLayout(grid_of([SettingCard(p, device) for p in params]))

        device.info_changed.connect(self._on_info)
        device.pressed_changed.connect(self.glow.set_pressed)
        self._on_info()

    def _on_info(self):
        names = self.device.buttons
        self.glow.set_count(len(names))
        self.list.set_names(names)
