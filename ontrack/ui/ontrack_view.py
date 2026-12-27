"""O que as telas do aro, do iFlag e da button box têm em comum: a aba do firmware e o que aparece durante a atualização."""

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QProgressBar, QPushButton, QVBoxLayout

from ..board import CONNECTED
from ..devices import firmware
from ..devices.firmware_update import IDLE, RETURNING, WRITING
from ..devices.ontrack_device import OnTrackDevice
from . import theme
from .device_view import DeviceView, Offline
from .pages import Page
from .widgets import StatTile, card, label


class FirmwarePage(Page):
    title = "Firmware"

    def __init__(self, device: OnTrackDevice):
        super().__init__()
        self.noun, self.name = device.known.noun, device.known.title      # o nome no meio e no começo da frase
        self.subtitle = f"O programa que roda dentro do {self.noun}. Atualizar não mexe nos seus ajustes."
        self.device, self.update_ = device, device.update
        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        self.now_tile, self.new_tile = StatTile(f"No {self.noun}"), StatTile("Neste OnTrack")
        tiles.addWidget(self.now_tile, 1)
        tiles.addWidget(self.new_tile, 1)
        self.body.addLayout(tiles)

        box = card()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self.title_lbl = label("", "cardTitle")
        self.text_lbl = label("", "cardHelp", wrap=True)
        self.bar = QProgressBar()
        self.bar.setObjectName("bar")
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        lay.addWidget(self.title_lbl)
        lay.addWidget(self.text_lbl)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.update_btn = QPushButton()
        self.update_btn.setObjectName("primary")
        self.update_btn.clicked.connect(lambda: self.update_.start(self.update_.bundled))
        self.file_btn = QPushButton("Usar outro arquivo…")
        self.file_btn.setToolTip("Grava um firmware.bin compilado por você")
        self.file_btn.clicked.connect(self._pick)
        for b in (self.update_btn, self.file_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.result_lbl = label("", wrap=True)
        lay.addWidget(self.result_lbl)
        self.body.addWidget(box)
        self.body.addWidget(label(f"Leva de 5 a 10 segundos, e nesse tempo o {self.noun} some do jogo: atualize com o jogo fechado. Se o cabo "
                                  "soltar no meio, ligue de novo e repita.", "faint", wrap=True))
        self.body.addStretch()
        device.changed.connect(self._refresh)
        device.info_changed.connect(self._refresh)
        self._refresh()

    def _texts(self) -> tuple[str, str]:
        u, d = self.update_, self.device
        if u.phase == WRITING:
            return f"Atualizando: {u.percent}%", f"Não tire o cabo do {self.noun}. {d.known.writing}"
        if u.phase == RETURNING:
            return f"Reiniciando o {self.noun}…", f"Já está gravado. Falta o {self.noun} voltar."
        if u.waiting:
            return f"O {self.noun} está esperando um firmware", "Clique em Atualizar para gravar. Se o que ele tem estiver inteiro, ele volta sozinho em 1 minuto."
        if d.state != CONNECTED:
            return f"{self.name} desligado", f"Ligue o cabo USB do {self.noun} para ver a versão dele."
        if d.demo:
            return f"{self.name} simulado", "Na demonstração não há o que atualizar."
        if not d.info.get("boot"):
            return f"Este {self.noun} não atualiza pelo USB", "O firmware dele é antigo. Grave uma vez com o ST-Link; depois disso, só pelo USB."
        if u.newer:
            return "Há uma versão mais nova", f"O {self.noun} está com a {d.info.get('fw')}, e este OnTrack tem a {u.bundled.version}."
        return f"O {self.noun} está em dia", "Este OnTrack não tem nada mais novo para ele."

    def _refresh(self):
        u, d = self.update_, self.device
        title, text = self._texts()
        self.title_lbl.setText(title)
        self.text_lbl.setText(text)
        self.now_tile.set(d.info.get("fw") or "–", theme.YELLOW if u.newer else None)
        self.new_tile.set(u.bundled.version if u.bundled else "–")
        self.bar.setVisible(u.phase != IDLE)
        self.bar.setRange(0, 0 if u.phase == RETURNING else 100)
        self.bar.setValue(u.percent)
        self.update_btn.setVisible(u.offered)
        self.update_btn.setText(f"Atualizar para a {u.bundled.version}" if u.bundled else "")
        self.file_btn.setVisible(u.allowed)
        self.result_lbl.setText(u.result)
        self.result_lbl.setVisible(bool(u.result))
        self.result_lbl.setStyleSheet(f"color: {theme.YELLOW if u.failed else theme.GREEN};")

    def _pick(self):
        title = f"Firmware do {self.noun}"
        path, _ = QFileDialog.getOpenFileName(self, title, "", "Firmware (*.bin)")
        if not path:
            return
        found = firmware.read(path, self.device.known.magic)
        if found is None:
            QMessageBox.warning(self, title, f"Este arquivo não é um firmware inteiro do {self.noun} OnTrack. Nada mudou.")
        elif QMessageBox.question(self, title, f"Gravar a versão {found.version} no {self.noun}?") == QMessageBox.StandardButton.Yes:
            self.update_.start(found)


class UpdatingOffline(Offline):
    def texts(self) -> tuple[str, str]:
        update = self.device.update
        if update.waiting or update.phase != IDLE:
            return f"O {self.device.known.noun} está em atualização", "Veja a aba Firmware."
        return super().texts()


class OnTrackView(DeviceView):
    def __init__(self, device: OnTrackDevice, prefs: QSettings, pref: str, title: str, text: str, tabs: list[tuple[str, str, Page]]):
        """`title` e `text`: o que aparece com ele desligado. A aba do firmware entra depois das `tabs`."""
        self._busy = False
        self._firmware = len(tabs)       # abre mesmo sem ele conectado: ele pode estar esperando um firmware
        super().__init__(prefs, pref, UpdatingOffline(device, title, text),
                         [*tabs, ("Firmware", "chip", FirmwarePage(device))], always=(self._firmware,))
        self.device = device
        self.firmware_lbl = label("", "faint")
        self.bar.addWidget(self.firmware_lbl)
        device.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        on = self.device.state == CONNECTED
        self.firmware_lbl.setText(self.device.detail if on else "")
        if on != self._ready:
            self.set_ready(on)
        busy = self.device.update.waiting or self.device.update.phase != IDLE
        if busy and not self._busy:
            self.go(self._firmware)
        self._busy = busy
