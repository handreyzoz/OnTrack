"""Cores, fonte e folha de estilo."""

from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#0D0F13"
SIDEBAR = "#111419"
CARD = "#171B22"
CARD_HI = "#1C212A"
INPUT = "#222833"
BORDER = "#242A35"
BORDER_HI = "#323A48"
TEXT = "#E9ECF2"
MUTED = "#8C95A8"
FAINT = "#586074"
# Vermelho da marca só em botão, slider, borda e ícone de seleção. Texto vermelho fica reservado
# para erro e alerta (RED): números dos ajustes e itens selecionados têm texto branco (vermelho
# em cima do fundo vermelho escuro da seleção fica difícil de ler).
ACCENT = "#E10600"      # vermelho da marca (marca/README.md)
ACCENT_HI = "#FF2D20"   # hover e ícone do item selecionado
ACCENT_DIM = "#3A100D"  # fundo de item selecionado
CYAN = "#3CCFEF"
GREEN = "#3DD68C"
YELLOW = "#FFC24B"
RED = "#FF4D5E"
RED_DIM = "#3A1A20"


def qc(hex_: str, alpha: int = 255) -> QColor:
    c = QColor(hex_)
    c.setAlpha(alpha)
    return c


def app_font() -> QFont:
    families = set(QFontDatabase.families())
    for name in ("Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Noto Sans"):
        if name in families:
            f = QFont(name, 10)
            break
    else:
        f = QFont()
        f.setPointSize(10)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


STYLE = f"""
* {{ outline: none; }}
QWidget {{ color: {TEXT}; background: transparent; }}
QMainWindow, #root {{ background: {BG}; }}
QToolTip {{ background: {CARD_HI}; color: {TEXT}; border: 1px solid {BORDER_HI}; padding: 6px 8px; border-radius: 6px; }}

#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#line {{ background: {BORDER}; }}

QPushButton#nav {{
    text-align: left; padding: 10px 14px; border: none; border-radius: 10px; background: transparent;
    color: {MUTED}; font-size: 13px; font-weight: 600;
}}
QPushButton#nav:hover {{ background: {CARD}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {ACCENT_DIM}; color: #FFFFFF; }}

QPushButton#device {{ text-align: left; border: none; border-radius: 10px; background: transparent; }}
QPushButton#device:hover {{ background: {CARD}; }}
QPushButton#device:checked {{ background: {ACCENT_DIM}; }}
#deviceName {{ font-size: 13px; font-weight: 600; }}
#deviceStatus {{ color: {MUTED}; font-size: 11px; }}

QPushButton#tab {{
    padding: 9px 14px; border: none; border-bottom: 2px solid transparent; border-radius: 0;
    background: transparent; color: {MUTED}; font-size: 13px; font-weight: 600;
}}
QPushButton#tab:hover {{ color: {TEXT}; }}
QPushButton#tab:checked {{ color: #FFFFFF; border-bottom: 2px solid {ACCENT}; }}

#deviceCard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
#deviceCard:hover {{ border-color: {BORDER_HI}; }}
#deviceTitle {{ font-size: 18px; font-weight: 700; }}

#pageTitle {{ font-size: 24px; font-weight: 700; }}
#pageSub {{ color: {MUTED}; font-size: 13px; }}
#section {{ color: {MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1.2px; }}
#muted {{ color: {MUTED}; }}
#faint {{ color: {FAINT}; font-size: 11px; }}

#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
#card[active="true"] {{ border: 1px solid {ACCENT}; }}
#cardTitle {{ font-size: 14px; font-weight: 600; }}
#cardHelp {{ color: {MUTED}; font-size: 12px; }}
#value {{ color: {TEXT}; font-size: 15px; font-weight: 700; border: none; padding: 2px 6px; border-radius: 6px; }}
#value:hover {{ background: {INPUT}; }}
#value:disabled {{ color: {FAINT}; }}
#bigValue {{ font-size: 26px; font-weight: 700; }}
#unit {{ color: {MUTED}; font-size: 12px; }}
#badge {{ background: {ACCENT_DIM}; color: #FFFFFF; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 700; }}
#chip {{ background: {INPUT}; color: {MUTED}; border-radius: 9px; padding: 3px 9px; font-size: 11px; }}

QPushButton {{
    background: {INPUT}; border: 1px solid {BORDER_HI}; border-radius: 9px;
    padding: 8px 14px; font-weight: 600; color: {TEXT};
}}
QPushButton:hover {{ background: {BORDER_HI}; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: {FAINT}; background: {CARD}; border-color: {BORDER}; }}
QPushButton#primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: #FFFFFF; }}
QPushButton#primary:hover {{ background: {ACCENT_HI}; border-color: {ACCENT_HI}; }}
QPushButton#primary:disabled {{ background: {ACCENT_DIM}; border-color: {ACCENT_DIM}; color: {FAINT}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {MUTED}; }}
QPushButton#ghost:hover {{ background: {INPUT}; color: {TEXT}; }}
QPushButton#update {{ background: transparent; border: 1px solid transparent; color: {MUTED}; padding: 3px 8px; font-size: 11px; }}
QPushButton#update:hover {{ background: {INPUT}; color: {TEXT}; }}
QPushButton#update:disabled {{ background: transparent; border-color: transparent; color: {FAINT}; }}
QPushButton#estop {{ background: transparent; border: 1.5px solid {RED}; color: {RED}; }}
QPushButton#estop:hover {{ background: {RED_DIM}; }}
QPushButton#estop:checked {{ background: {RED}; color: white; }}
QPushButton#estop:disabled {{ border-color: {BORDER}; color: {FAINT}; background: transparent; }}
QPushButton#preset {{ padding: 4px 10px; border-radius: 8px; font-size: 12px; color: {MUTED}; background: {INPUT}; border: 1px solid {BORDER}; }}
QPushButton#preset:hover {{ color: {TEXT}; border-color: {BORDER_HI}; }}
QPushButton#preset:checked {{ color: #FFFFFF; border-color: {ACCENT}; background: {ACCENT_DIM}; }}
QPushButton#seg {{ padding: 7px 14px; border-radius: 8px; background: {INPUT}; border: 1px solid {BORDER}; color: {MUTED}; }}
QPushButton#seg:checked {{ background: {ACCENT_DIM}; border-color: {ACCENT}; color: #FFFFFF; }}
QPushButton#icon {{ padding: 0 8px; border-radius: 8px; background: {INPUT}; border: 1px solid {BORDER}; color: {MUTED}; }}
QPushButton#icon:hover {{ border-color: {FAINT}; }}
QPushButton#icon:checked {{ background: {ACCENT_DIM}; border-color: {ACCENT}; color: #FFFFFF; }}
#carChip {{ background: {INPUT}; border-radius: 10px; }}
QToolButton#reset {{ border: none; border-radius: 6px; padding: 3px; }}
QToolButton#reset:hover {{ background: {INPUT}; }}
QToolButton#more {{ border: none; border-radius: 8px; padding: 6px; }}
QToolButton#more:hover {{ background: {INPUT}; }}
QToolButton#more::menu-indicator {{ image: none; }}

QSlider {{ min-height: 26px; }}
QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: {INPUT}; }}
QSlider::sub-page:horizontal {{ height: 6px; border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT_HI}); }}
QSlider::handle:horizontal {{
    width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
    background: {TEXT}; border: 3px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{ background: white; border-color: {ACCENT_HI}; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER_HI}; }}
QSlider::handle:horizontal:disabled {{ background: {FAINT}; border-color: {BORDER_HI}; }}

QScrollArea {{ border: none; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_HI}; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {FAINT}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}

QComboBox, QLineEdit, QSpinBox {{
    background: {INPUT}; border: 1px solid {BORDER_HI}; border-radius: 8px; padding: 6px 10px;
    selection-background-color: {ACCENT}; selection-color: #FFFFFF;
}}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {CARD_HI}; border: 1px solid {BORDER_HI}; selection-background-color: {ACCENT_DIM}; selection-color: #FFFFFF; padding: 4px; }}

QMenu {{ background: {CARD_HI}; border: 1px solid {BORDER_HI}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {INPUT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}

QDialog, QMessageBox, QInputDialog {{ background: {CARD}; }}
QMessageBox QLabel {{ color: {TEXT}; }}

#bar {{ background: {INPUT}; border: none; border-radius: 4px; }}
#bar::chunk {{ background: {GREEN}; border-radius: 4px; }}

#toast {{ background: {CARD_HI}; border: 1px solid {BORDER_HI}; border-radius: 10px; padding: 10px 16px; font-weight: 600; }}
#portCard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
#portCard:hover {{ border-color: {BORDER_HI}; }}
"""
