"""Identidade visual do app: os arquivos da marca que ele usa e como desenhá-los.

A fonte da marca e a referência de design ficam em marca/ na raiz do repositório
(ver marca/README.md); em ontrack/ui/assets ficam só as cópias que o app carrega.
"""

from dataclasses import dataclass
import math
import os
import xml.etree.ElementTree as ET

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .. import __version__
from ..updater import parse_version

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
LOGO_SVG = os.path.join(ASSETS, "ontrack-logo-fundo-escuro.svg")
ICON_SVG = os.path.join(ASSETS, "ontrack-icone.svg")
ART_DIR = os.path.join(ASSETS, "splash", "artes")
PHRASES = os.path.join(ASSETS, "frases-carregamento.txt")
DEFAULT_PHRASE = "Iniciando aplicativo…"

# Arte da tela de início de cada versão (o arquivo fica em ART_DIR).
# Uma versão sem arte própria usa a da versão anterior mais próxima.
SPLASH_ART = {
    "0.2.1": "0.2.1.jpg",
}

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
_SVG_NS = "{http://www.w3.org/2000/svg}"


def splash_art(version: str = __version__) -> str:
    """Caminho da arte da tela de início para esta versão."""
    current = parse_version(version)
    known = sorted((parse_version(v), name) for v, name in SPLASH_ART.items())
    chosen = known[0][1]
    for v, name in known:
        if v <= current:
            chosen = name
    return os.path.join(ART_DIR, chosen)


def load_phrases(path: str = PHRASES) -> tuple[list[str], list[str]]:
    """Frases da tela de início: (normais, de fim). Uma por linha, em UTF-8; linhas vazias e
    as que começam com # ficam de fora, e as que vêm depois da linha "# [fim]" são as de fim.
    Sem o arquivo, ou sem nenhuma frase normal nele, fica só DEFAULT_PHRASE."""
    normal: list[str] = []
    end: list[str] = []
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    target = normal
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            if line[1:].lstrip().lower().startswith("[fim]"):
                target = end
        elif line:
            target.append(line)
    # dict.fromkeys tira repetidas do arquivo mantendo a ordem
    return list(dict.fromkeys(normal)) or [DEFAULT_PHRASE], list(dict.fromkeys(end))


def render_svg(renderer: QSvgRenderer, width: float, dpr: float) -> QPixmap:
    """O SVG inteiro numa imagem com `width` px lógicos de largura, nítida em telas de alta resolução."""
    vb = renderer.viewBoxF()
    height = width * vb.height() / vb.width()
    pm = QPixmap(math.ceil(width * dpr), math.ceil(height * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, width, height))
    p.end()
    return pm


def app_icon() -> QIcon:
    """Ícone da janela, desenhado do ontrack-icone.svg em cada tamanho que o Windows pede."""
    r = QSvgRenderer(ICON_SVG)
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(render_svg(r, size, 1.0))
    return icon


class SvgLogo(QWidget):
    """Um SVG com largura fixa (o logo da barra lateral). Guarda a imagem para o devicePixelRatio
    da tela em que está e redesenha se a janela for para uma tela com outra densidade."""

    def __init__(self, path: str, width: int, parent: QWidget | None = None):
        super().__init__(parent)
        self._renderer = QSvgRenderer(path)
        vb = self._renderer.viewBoxF()
        self.setFixedSize(width, round(width * vb.height() / vb.width()))
        self._cache: tuple[float, QPixmap] | None = None

    def paintEvent(self, e):
        dpr = self.devicePixelRatioF()
        if self._cache is None or self._cache[0] != dpr:
            self._cache = (dpr, render_svg(self._renderer, self.width(), dpr))
        QPainter(self).drawPixmap(0, 0, self._cache[1])


@dataclass
class LogoParts:
    """O logo separado para a animação: o nome e o quadriculado, coluna a coluna."""
    view: QRectF                                   # viewBox do SVG
    word: QSvgRenderer                             # só o nome, no mesmo viewBox
    columns: list[list[tuple[QPolygonF, QColor]]]  # da esquerda (vermelha) para a direita


def logo_parts(path: str = LOGO_SVG) -> LogoParts:
    """Lê o SVG do logo: os <path> formam o nome e os <polygon>, o quadriculado.
    Quadrados com a mesma cor e opacidade são uma coluna."""
    root = ET.parse(path).getroot()
    x, y, w, h = (float(v) for v in root.get("viewBox").split())

    paths = "".join(f'<path d="{el.get("d")}" fill="{el.get("fill", "#FFFFFF")}"/>'
                    for el in root.iter(f"{_SVG_NS}path"))
    word = QSvgRenderer(QByteArray(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}">{paths}</svg>'.encode()))

    groups: dict[tuple[str, float], list[tuple[QPolygonF, QColor]]] = {}
    for el in root.iter(f"{_SVG_NS}polygon"):
        pts = [tuple(float(n) for n in pair.split(",")) for pair in el.get("points").split()]
        opacity = float(el.get("fill-opacity", "1"))
        color = QColor(el.get("fill", "#FFFFFF"))
        color.setAlphaF(opacity)
        key = (el.get("fill", "#FFFFFF").upper(), opacity)
        groups.setdefault(key, []).append((QPolygonF([QPointF(px, py) for px, py in pts]), color))
    columns = sorted(groups.values(), key=lambda col: min(poly.boundingRect().left() for poly, _ in col))
    return LogoParts(QRectF(x, y, w, h), word, columns)
