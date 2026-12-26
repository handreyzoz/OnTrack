"""Tela de um equipamento: as abas em cima e, enquanto ele não está ligado, um aviso no lugar delas."""

from PySide6.QtCore import QSettings, QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..devices.device import Device
from . import icons, theme
from .pages import Page, scroll
from .widgets import label


class Offline(QWidget):
    """Aparece enquanto o equipamento não está ligado, ou ainda não respondeu."""

    def __init__(self, device: Device, title: str, text: str):
        super().__init__()
        self.device, self._title, self._text = device, title, text
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 32, 32, 32)
        lay.setSpacing(10)
        lay.addStretch(1)
        art = label()
        art.setPixmap(icons.pixmap("usb", theme.ACCENT, 64, 1.4))
        self.title_lbl = label("", "pageTitle")
        self.text_lbl = label("", "pageSub", wrap=True)
        for w in (art, self.title_lbl, self.text_lbl):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(w)
        lay.addStretch(2)
        device.changed.connect(self._refresh)
        self._refresh()

    def texts(self) -> tuple[str, str]:
        if self.device.present:
            return "Conectando…", "Ele está no USB. Se demorar, tire e ponha o cabo."
        return self._title, self._text

    def _refresh(self):
        title, text = self.texts()
        self.title_lbl.setText(title)
        self.text_lbl.setText(text)


class DeviceView(QWidget):
    page_changed = Signal()

    def __init__(self, prefs: QSettings, pref: str, offline: QWidget, tabs: list[tuple[str, str, Page]],
                 always: tuple[int, ...] = ()):
        """`tabs`: (nome, ícone, página). `pref` guarda a última aba. `always`: as que abrem sem o equipamento."""
        super().__init__()
        self._prefs, self._pref, self._always = prefs, pref, always
        self._ready = False
        self.page_list = [page for _, _, page in tabs]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        bar = QWidget()
        self.bar = QHBoxLayout(bar)          # cada equipamento põe o que quiser à direita das abas
        self.bar.setContentsMargins(20, 0, 32, 0)
        self.bar.setSpacing(0)
        self.tabs = QButtonGroup(self)
        for i, (text, ic, _) in enumerate(tabs):
            b = QPushButton(" " + text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIcon(icons.icon(ic, theme.MUTED, 16, active=theme.ACCENT_HI))
            b.setIconSize(QSize(16, 16))
            self.tabs.addButton(b, i)
            self.bar.addWidget(b)
        self.tabs.idClicked.connect(self.go)
        self.bar.addStretch()
        lay.addWidget(bar)

        self.outer = QStackedWidget()
        lay.addWidget(self.outer, 1)
        self.offline = offline
        self.outer.addWidget(offline)
        self.pages = QStackedWidget()
        for page in self.page_list:
            self.pages.addWidget(scroll(page))
        self.outer.addWidget(self.pages)
        self.go(int(prefs.value(pref, 0)))

    @property
    def subtitle(self) -> str:
        return self.page_list[self.pages.currentIndex()].subtitle

    def set_ready(self, ready: bool):
        self._ready = ready
        self.go(self.pages.currentIndex())

    def go(self, i: int):
        i = max(0, min(i, len(self.page_list) - 1))
        self.tabs.button(i).setChecked(True)
        self.pages.setCurrentIndex(i)
        self._prefs.setValue(self._pref, i)
        self.outer.setCurrentWidget(self.pages if self._ready or i in self._always else self.offline)
        self.page_changed.emit()
