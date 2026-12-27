"""Os ícones das teclas da tela da button box, em traço, num quadro de 24 x 24.

O firmware/button-box/tools/gerar_artes.py faz deles as imagens da placa. A ordem é a posição de cada um na memória dela:
ícone novo entra no fim, e um que já saiu numa versão não muda de lugar nem de nome.
"""

_LAMP = '<path d="M13 5c5 0 8 3 8 7s-3 7-8 7c-1.6-4-1.6-10 0-14z"/>'
_SPEAKER = '<path d="M3 9.5v5h3.5L11 18.5v-13L6.5 9.5z"/>'
_DOT = 'fill="currentColor" stroke="none"'

ICONS = {
    # carro
    "key": '<circle cx="8" cy="15.5" r="4.5"/><path d="M11.3 12.2L20 3.5M16 7.5l3 3M13 10.5l2 2"/>',
    "power": '<path d="M12 3v9"/><path d="M6.6 6.4a8 8 0 1 0 10.8 0"/>',
    "limit": '<path d="M4.8 18a9 9 0 1 1 14.4 0"/><path d="M12 13.5l4-5"/><path d="M8.5 18.5h7"/>',
    "low": _LAMP + '<path d="M9 6.5L3 8.5M8.4 11L3 12.8M8.6 15.6L3 17.4"/>',
    "high": _LAMP + '<path d="M9 7H3M8.4 12H3M9 17H3"/>',
    "wiper": '<path d="M2.5 9.5c5.5-5 13.5-5 19 0L18 18c-3.5-2.5-8.5-2.5-12 0z"/><path d="M12 20l3.5-10.5"/>',
    # menu
    "left": '<path d="M15 5l-7 7 7 7"/>',
    "right": '<path d="M9 5l7 7-7 7"/>',
    "up": '<path d="M5 15l7-7 7 7"/>',
    "down": '<path d="M5 9l7 7 7-7"/>',
    "minus": '<path d="M5 12h14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    # PC
    "rec": f'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4" {_DOT}/>',
    "photo": '<path d="M3.5 8h4L9 5.5h6L16.5 8h4v11h-17z"/><circle cx="12" cy="13" r="3.5"/>',
    "micoff": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M4 4l16 16"/>',
    "play": '<path d="M4 5l9 7-9 7z"/><path d="M16.5 5v14M20.5 5v14"/>',
    "voldown": _SPEAKER + '<path d="M15 12h6"/>',
    "volup": _SPEAKER + '<path d="M15 12h6M18 9v6"/>',
    # os outros, para escolher
    "mute": _SPEAKER + '<path d="M15.5 9.5l5 5M20.5 9.5l-5 5"/>',
    "prev": '<path d="M19 5l-10 7 10 7z"/><path d="M5 5v14"/>',
    "next": '<path d="M5 5l10 7-10 7z"/><path d="M19 5v14"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
    "headset": ('<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="4" height="6" rx="1.5"/>'
                '<rect x="17" y="14" width="4" height="6" rx="1.5"/>'),
    "chat": '<path d="M4 5h16v11H11l-4.5 4V16H4z"/><path d="M8 10.5h8"/>',
    "blinkl": '<path d="M11 5l-8 7 8 7v-4h9V9h-9z"/>',
    "blinkr": '<path d="M13 5l8 7-8 7v-4H4V9h9z"/>',
    "hazard": '<path d="M12 3.5L21.5 20h-19z"/><path d="M12 9.5L16 16.5H8z"/>',
    "fog": _LAMP + '<path d="M9 7H3M8.4 12H3M9 17H3M6 4.5v15"/>',
    "horn": '<path d="M3.5 10v4h4l9 5V5l-9 5z"/><path d="M19.5 9.5a4 4 0 0 1 0 5"/><path d="M7.5 14v5h3"/>',
    "fuel": '<path d="M4 20.5V4.5h9v16M3 20.5h11M4 11h9"/><path d="M13 13h2.5v4a1.75 1.75 0 0 0 3.5 0V9L16 6"/>',
    "tyre": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><path d="M12 3v4.5M12 16.5V21M3 12h4.5M16.5 12H21"/>',
    "brake": ('<circle cx="12" cy="12" r="6"/><path d="M5 5.5a9.5 9.5 0 0 0 0 13M19 5.5a9.5 9.5 0 0 1 0 13M12 8.5v4"/>'
              f'<circle cx="12" cy="15.3" r="1" {_DOT}/>'),
    "park": ('<circle cx="12" cy="12" r="6.5"/><path d="M4.5 5.5a10 10 0 0 0 0 13M19.5 5.5a10 10 0 0 1 0 13'
             'M10.5 15.5v-7h2a2.2 2.2 0 0 1 0 4.4h-2"/>'),
    "wing": '<path d="M3 8c6-3 12-3 18 0v3c-6-3-12-3-18 0z"/><path d="M8 9.5V19M16 9.5V19M6 19h12"/>',
    "bolt": '<path d="M13 2.5L4.5 13.5H11l-1 8 8.5-11H12z"/>',
    "battery": '<rect x="2.5" y="7" width="16" height="10" rx="2"/><path d="M21.5 10.5v3M6 10.5v3M9.5 10.5v3M13 10.5v3"/>',
    "fan": ('<circle cx="12" cy="12" r="2"/><path d="M12 10c-1-4 0-7 3-7 2.5 0 2.5 4-1.5 7.5'
            'M14 12c4-1 7 0 7 3 0 2.5-4 2.5-7.5-1.5M12 14c1 4 0 7-3 7-2.5 0-2.5-4 1.5-7.5M10 12c-4 1-7 0-7-3 0-2.5 4-2.5 7.5 1.5"/>'),
    "engine": ('<path d="M7 9h2l1.5-2h5L18 9.5V12h2.5v-1.5M20.5 12v4M18 16.5h2.5M18 12v5l-2 2.5H9.5L7 17zM12.5 7V4.5M10 4.5h5'
               'M7 13H3.5M3.5 10.5v5"/>'),
    "turbo": '<path d="M12 4H21v5h-3.5"/><circle cx="11" cy="13" r="7.5"/><circle cx="11" cy="13" r="2.5"/><path d="M11 5.5V4"/>',
    "map": '<path d="M9 4L3 6.5v13.5L9 17.5l6 2.5 6-2.5V4l-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>',
    "eye": '<path d="M2.5 12C5 7.5 8.5 5.5 12 5.5s7 2 9.5 6.5c-2.5 4.5-6 6.5-9.5 6.5S5 16.5 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "seat": '<path d="M7 3.5c2 0 3 1 3.5 3L12 13h5c1.5 0 2.5 1 2.5 2.5V20H8.5C7 20 6.5 19 6 17.5L4 7c-.5-2 1-3.5 3-3.5z"/>',
    "wheel": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M3.5 10.5h6M14.5 10.5h6M12 14.5V21"/>',
    "tool": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3'
            'l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    "flag": '<path d="M5 21V4"/><path d="M5 5h14l-3 4.5 3 4.5H5"/>',
    "timer": '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 2M9.5 2.5h5M12 2.5V6"/>',
    "reset": '<path d="M4 12a8 8 0 1 0 2.5-5.8"/><path d="M4 4v4h4"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "stop": '<rect x="5.5" y="5.5" width="13" height="13" rx="1.5"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "home": '<path d="M4 11l8-7 8 7"/><path d="M6 9.5V20h12V9.5"/><path d="M10 20v-6h4v6"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "screen": '<rect x="3" y="4.5" width="18" height="12" rx="1.5"/><path d="M8.5 20h7M12 16.5V20"/>',
    "full": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "tune": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/>',
    "star": '<path d="M12 3l2.7 5.7 6.3.8-4.6 4.3 1.2 6.2-5.6-3-5.6 3 1.2-6.2L3 9.5l6.3-.8z"/>',
}

STROKE = 1.9


def svg(name: str, color: str) -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" color="{color}" stroke-width="{STROKE}" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name].replace("currentColor", color)}</svg>').encode()
