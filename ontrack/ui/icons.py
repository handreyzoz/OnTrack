"""Ícones vetoriais simples (traço), coloridos na hora."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "home": '<path d="M4 11l8-7 8 7"/><path d="M6 9.5V20h12V9.5"/><path d="M10 20v-6h4v6"/>',
    "flag": '<path d="M5 21V4"/><path d="M5 5h14l-3 4.5 3 4.5H5"/>',
    "live": '<circle cx="12" cy="12" r="2"/><path d="M8 16a5.7 5.7 0 0 1 0-8M16 8a5.7 5.7 0 0 1 0 8M5 19a9.9 9.9 0 0 1 0-14M19 5a9.9 9.9 0 0 1 0 14"/>',
    "dashboard": '<path d="M4 15a8 8 0 1 1 16 0"/><path d="M12 15l4-5"/><circle cx="12" cy="15" r="1.4"/><path d="M4 19h16"/>',
    "screen": '<rect x="3" y="4.5" width="18" height="12" rx="1.5"/><path d="M8.5 20h7M12 16.5V20"/>',
    "wheel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M3.5 10.5h6M14.5 10.5h6M12 14.5V21"/>',
    "effects": '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
    "filter": '<path d="M3 12c2.5 0 2.5-6 5-6s2.5 12 5 12 2.5-9 5-9 1.5 3 3 3"/>',
    "profiles": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    "save": '<path d="M12 4v10M7.5 9.5L12 14l4.5-4.5"/><path d="M5 18h14"/>',
    "stop": '<path d="M8.5 3h7L21 8.5v7L15.5 21h-7L3 15.5v-7z"/><path d="M8 12h8"/>',
    "center": '<circle cx="12" cy="12" r="7"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "import": '<path d="M12 3v12M7.5 10.5L12 15l4.5-4.5"/><path d="M4 15v4h16v-4"/>',
    "export": '<path d="M12 15V3M7.5 7.5L12 3l4.5 4.5"/><path d="M4 15v4h16v-4"/>',
    "down": '<path d="M7 10l5 5 5-5"/>',
    "more": '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
    "reset": '<path d="M4 12a8 8 0 1 0 2.5-5.8"/><path d="M4 4v4h4"/>',
    "usb": '<path d="M12 3v14"/><path d="M9 6l3-3 3 3"/><path d="M12 13l-4-2V8M12 15l4-2v-2"/><circle cx="12" cy="19" r="2"/>',
    "play": '<path d="M7 5l12 7-12 7z"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "plug": '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    "chip": '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M10 3.5V7M14 3.5V7M10 17v3.5M14 17v3.5M3.5 10H7M3.5 14H7M17 10h3.5M17 14h3.5"/>',
    "motor": '<rect x="3.5" y="3.5" width="17" height="17" rx="2.5"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/><circle cx="6" cy="6" r="0.6"/><circle cx="18" cy="6" r="0.6"/><circle cx="6" cy="18" r="0.6"/><circle cx="18" cy="18" r="0.6"/><path d="M12 6v1.4M12 16.6V18M6 12h1.4M16.6 12H18"/>',
    "buttons": '<rect x="3" y="7" width="18" height="10" rx="5"/><path d="M7 12h3M8.5 10.5v3"/><circle cx="14.5" cy="13" r="1"/><circle cx="17.5" cy="11" r="1"/>',
    "keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6.5 10h.01M10 10h.01M14 10h.01M17.5 10h.01M8 14h8"/>',
    "leds": '<circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/><path d="M5 6.5V5M12 6.5V5M19 6.5V5M5 19v-1.5M12 19v-1.5M19 19v-1.5"/>',
    "panel": '<rect x="3.5" y="3.5" width="17" height="17" rx="2.5"/><path d="M10 17V7.5h5M10 12h4"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4h-4"/>',
}


def svg(name: str, color: str, stroke: float = 1.8) -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{_PATHS[name]}</svg>').encode()


def pixmap(name: str, color: str, size: int = 18, stroke: float = 1.8, ratio: float = 2.0) -> QPixmap:
    return render(svg(name, color, stroke), size, ratio)


def render(drawing: bytes, size: int, ratio: float = 2.0) -> QPixmap:
    pm = QPixmap(int(size * ratio), int(size * ratio))
    pm.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(drawing))
    p = QPainter(pm)
    r.render(p, QRectF(0, 0, pm.width(), pm.height()))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str, size: int = 18, active: str | None = None) -> QIcon:
    ic = QIcon(pixmap(name, color, size))
    if active:
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(pixmap(name, active, size), QIcon.Mode.Active, QIcon.State.On)
    return ic
