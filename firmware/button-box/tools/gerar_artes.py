"""Gera o src/art.cpp: as letras, os ícones e o logo da tela. Só precisa rodar de novo se eles mudarem.

  python tools/gerar_artes.py      precisa do PySide6

A letra é a Saira, a mesma do logo, e os ícones são os do ontrack/ui/box_icons.py: o app mostra os mesmos. Cada imagem é uma
sequência de bytes: os 4 bits de cima são a intensidade (nas letras e nos ícones) ou o número da cor (no logo), e os de baixo,
quantos pontos seguidos ela tem, menos 1.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QRawFont
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(REPO))
from ontrack.ui.box_icons import ICONS, svg

FOLDER = REPO / "ontrack" / "ui" / "assets" / "fontes"
LOGO = REPO / "marca" / "logo" / "ontrack-logo-fundo-escuro.svg"
LOGO_W, BACK = 264, "#0D0F13"      # o mesmo fundo do src/draw.h
KEY_ICON, TAB_ICON = 38, 24        # o lado, em pontos
TABS = ("wheel", "tool", "bolt", "tune")
LATIN = [*range(0x20, 0x7F), 0xAA, 0xB0, 0xBA, *range(0xC0, 0x100), 0x2013, 0x2014, 0x2026]      # em ordem: a busca é binária
NUMBERS = sorted(map(ord, " 0123456789%°-"))
FONTS = {"SMALL": ("SairaCondensed-SemiBold", 17, LATIN), "MEDIUM": ("SairaCondensed-Bold", 21, LATIN), "ITALIC": ("Saira-BlackItalic", 17, LATIN),
         "VALUE": ("Saira-BlackItalic", 29, NUMBERS), "BIG": ("Saira-BlackItalic", 52, NUMBERS)}


def runs(values):
    out = bytearray()
    i = 0
    while i < len(values):
        n = 1
        while n < 16 and i + n < len(values) and values[i + n] == values[i]:
            n += 1
        out.append(values[i] << 4 | n - 1)
        i += n
    return out


def glyph(font, code):
    """Largura, altura, posição e pontos da letra, sem as bordas vazias."""
    index = font.glyphIndexesForString(chr(code))[0]
    advance = round(font.advancesForGlyphIndexes([index])[0].x())
    path = font.pathForGlyph(index)
    r = path.boundingRect()
    if r.isEmpty():
        return 0, 0, 0, 0, advance, b""
    left, top = int(r.left() // 1), int(r.top() // 1)
    w, h = int(-(-r.right() // 1)) - left, int(-(-r.bottom() // 1)) - top
    img = QImage(w, h, QImage.Format.Format_Grayscale8)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(QPointF(-left, -top))
    p.fillPath(path, QColor("white"))
    p.end()
    values = [min(15, (img.pixelColor(x, y).red() + 8) // 17) for y in range(h) for x in range(w)]
    return w, h, left, top, advance, runs(values)


def icon(name, size):
    img = QImage(size, size, QImage.Format.Format_RGB32)
    img.fill(QColor("black"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg(name, "#FFFFFF"))).render(p, QRectF(0, 0, size, size))
    p.end()
    return runs([min(15, (img.pixelColor(x, y).red() + 8) // 17) for y in range(size) for x in range(size)])


def logo():
    svg = QSvgRenderer(str(LOGO))
    box = svg.viewBoxF()
    h = round(LOGO_W * box.height() / box.width())
    img = QImage(LOGO_W, h, QImage.Format.Format_RGB32)
    img.fill(QColor(BACK))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    svg.render(p, QRectF(0, 0, LOGO_W, h))
    p.end()
    # 16 cores: do fundo até o branco e do fundo até o vermelho da marca
    back = QColor(BACK)
    mix = lambda to, k: tuple(round(a + (b - a) * k) for a, b in zip(back.getRgb()[:3], to))
    colors = [mix((255, 255, 255), i / 8) for i in range(9)] + [mix((225, 6, 0), i / 7) for i in range(1, 8)]
    near = {}
    values = []
    for y in range(h):
        for x in range(LOGO_W):
            c = img.pixelColor(x, y).getRgb()[:3]
            if c not in near:
                near[c] = min(range(16), key=lambda i: sum((a - b) ** 2 for a, b in zip(c, colors[i])))
            values.append(near[c])
    return h, colors, runs(values)


def main():
    app = QGuiApplication([])  # noqa: F841 - as letras precisam dele
    art, lines = bytearray(), []

    def put(data):
        art.extend(data)
        return len(art) - len(data)

    for name, (file, size, codes) in FONTS.items():
        font = QRawFont(str(FOLDER / f"{file}.ttf"), size)
        assert font.isValid(), file
        glyphs = [(code, *glyph(font, code)) for code in codes]
        # O alto da linha é o alto dos números: assim o texto fica centralizado pelo que se vê
        cap = -min(top for code, w, h, left, top, *_ in glyphs if code == ord("0"))
        rows = [f"    {{0x{code:04X}, {w}, {h}, {left}, {cap + top}, {advance}, {put(data)}}},"
                for code, w, h, left, top, advance, data in glyphs]
        lines.append(f"static const Glyph {name}_GLYPHS[] = {{\n" + "\n".join(rows) + "\n};\n"
                     f"const Font {name} = {{{name}_GLYPHS, {len(codes)}, {cap}}};\n")
    rows = [f'    {{"{name}", {put(icon(name, KEY_ICON))}}},' for name in ICONS]
    lines.append("const Icon ICONS[] = {\n" + "\n".join(rows) + f"\n}};\nconst uint8_t ICON_COUNT = {len(ICONS)};\n")
    lines.append(f"const uint32_t TAB_ICONS[] = {{{', '.join(str(put(icon(name, TAB_ICON))) for name in TABS)}}};\n"
                 f"const uint32_t BACK_ICON = {put(icon('left', TAB_ICON))};\n")
    h, colors, data = logo()
    lines.append(f"const Picture LOGO = {{{LOGO_W}, {h}, {put(data)}, {{\n    "
                 + ", ".join(f"0x{(r >> 3) << 11 | (g >> 2) << 5 | b >> 3:04X}" for r, g, b in colors) + "}};\n")
    text = ["// Feito pelo tools/gerar_artes.py: não mude à mão. Letras: Saira (OFL).", '#include "art.h"', "", *lines,
            f"const uint8_t ART[{len(art)}] = {{"]
    text += ["    " + ",".join(map(str, art[i:i + 40])) + "," for i in range(0, len(art), 40)]
    text.append("};")
    (ROOT / "src" / "art.cpp").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(art)} bytes de imagens")


main()
