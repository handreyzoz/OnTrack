"""A imagem de cada equipamento. Quem ainda não tem foto usa um ícone."""

import os

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap

from . import formula_wheel, icons, theme

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
PHOTOS = {                                # Known.key -> arquivo
    "base": formula_wheel.BASE_PATH,
    "aro": formula_wheel.RIM_PATH,
    "f499": formula_wheel.F499.path,
    "hypr": formula_wheel.HYPR.path,
    "iflag": os.path.join(ASSETS, "iflag.png"),
}
ICONS = {"base": "motor", "box": "buttons"}


def device_pixmap(key: str, size: QSize, dpr: float) -> QPixmap:
    """A imagem no maior tamanho que cabe em `size`, sem deformar."""
    path = PHOTOS.get(key)
    photo = QPixmap(path) if path and os.path.exists(path) else QPixmap()
    if not photo.isNull():
        pm = photo.scaled(size * dpr, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        return pm
    side = min(size.width(), size.height())
    pm = QPixmap(size * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    art = round(side * 0.72)
    p = QPainter(pm)
    p.drawPixmap(QRectF((size.width() - art) / 2, (size.height() - art) / 2, art, art),
                 icons.pixmap(ICONS.get(key, "wheel"), theme.FAINT, art, 0.9, dpr), QRectF(0, 0, art * dpr, art * dpr))
    p.end()
    return pm
