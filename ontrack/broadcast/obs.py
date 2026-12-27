"""A conversa com o OBS, pelo servidor WebSocket que já vem nele (obs-websocket, protocolo 5). Tudo dentro deste PC."""

import base64
import hashlib
import json
import os
from collections.abc import Callable, Generator

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtWebSockets import QWebSocket

# A porta e a senha ficam no arquivo do próprio OBS: ninguém precisa copiar a senha de um programa para o outro
CONFIG = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "plugin_config", "obs-websocket", "config.json")

CLOSED, REFUSED, DENIED, CONNECTED = "fechado", "sem resposta", "senha", "ligado"

_HELLO, _IDENTIFY, _IDENTIFIED, _EVENT, _REQUEST, _RESPONSE = 0, 1, 2, 5, 6, 7
_WRONG_PASSWORD = 4009                   # o código com que o OBS fecha a conexão
_EVENTS = 1 << 1 | 1 << 2 | 1 << 3 | 1 << 6      # só o que muda na coleção de cenas, nas cenas, nas fontes e na live

Steps = Generator[tuple[str, dict], dict, None]        # cada yield é um pedido, e recebe a resposta dele


class ObsError(Exception):
    """O OBS recusou um pedido, ou a conexão caiu no meio."""


def answer(password: str, salt: str, challenge: str) -> str:
    """O que prova que a senha é conhecida, sem mandar a senha."""
    digest = lambda text: base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
    return digest(digest(password + salt) + challenge)


class ObsLink(QObject):
    state_changed = Signal(str)
    event = Signal(str, dict)            # o nome e os dados, como no protocolo

    RETRY_MS = 2000

    def __init__(self, parent: QObject | None = None, config: str = CONFIG):
        super().__init__(parent)
        self.state = CLOSED
        self._open = False
        self._config = config
        self._password = ""
        self._number = 0
        self._waiting: dict[str, Callable[[dict], None]] = {}
        self._socket = QWebSocket(parent=self)
        self._socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._socket.textMessageReceived.connect(self._received)
        self._socket.disconnected.connect(self._lost)
        self._socket.errorOccurred.connect(lambda _: self._lost())
        self._retry = QTimer(self, singleShot=True, interval=self.RETRY_MS, timeout=self._connect)

    def set_open(self, is_open: bool):
        """Se vale tentar: o OBS está aberto, e alguém quer falar com ele."""
        if is_open == self._open:
            return
        self._open = is_open
        if is_open:
            self._connect()
        else:
            self._retry.stop()
            self._socket.abort()
            self._set(CLOSED)
            self._drop()

    def run(self, steps: Steps, done: Callable[[ObsError | None], None]):
        """Faz os pedidos um por um. Um que o OBS recusa vira ObsError dentro de `steps`."""
        def go(reply: dict | ObsError | None):
            try:
                kind, data = steps.throw(reply) if isinstance(reply, ObsError) else steps.send(reply)
            except StopIteration:
                return done(None)
            except ObsError as error:
                return done(error)
            self._ask(kind, data, go)
        go(None)

    # ---------- a conexão ----------

    def _connect(self):
        try:
            with open(self._config, encoding="utf-8-sig") as f:
                config = json.load(f)
            port, self._password = int(config["server_port"]), str(config["server_password"])
        except (OSError, ValueError, KeyError, TypeError):
            return self._failed(REFUSED)                 # o OBS cria o arquivo na primeira vez que abre
        self._socket.open(QUrl(f"ws://127.0.0.1:{port}"))

    def _lost(self):
        if self._open:
            self._failed(DENIED if self._socket.closeCode().value == _WRONG_PASSWORD else REFUSED)

    def _failed(self, state: str):
        self._set(state)
        self._drop()
        self._retry.start()

    def _drop(self):
        """Quem esperava uma resposta fica sabendo que ela não vem."""
        waiting, self._waiting = self._waiting, {}
        for reply in waiting.values():
            reply(ObsError("a conexão caiu"))

    def _set(self, state: str):
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)

    # ---------- as mensagens ----------

    def _send(self, op: int, data: dict):
        self._socket.sendTextMessage(json.dumps({"op": op, "d": data}))

    def _ask(self, kind: str, data: dict, reply: Callable):
        if self.state != CONNECTED:
            return reply(ObsError("sem conexão"))
        self._number += 1
        self._waiting[str(self._number)] = reply
        self._send(_REQUEST, {"requestType": kind, "requestId": str(self._number), "requestData": data})

    def _received(self, text: str):
        message = json.loads(text)
        op, data = message.get("op"), message.get("d") or {}
        if op == _HELLO:
            me = {"rpcVersion": 1, "eventSubscriptions": _EVENTS}
            if lock := data.get("authentication"):
                me["authentication"] = answer(self._password, lock["salt"], lock["challenge"])
            self._send(_IDENTIFY, me)
        elif op == _IDENTIFIED:
            self._set(CONNECTED)
        elif op == _EVENT:
            self.event.emit(data.get("eventType", ""), data.get("eventData") or {})
        elif op == _RESPONSE:
            reply = self._waiting.pop(data.get("requestId", ""), None)
            status = data.get("requestStatus") or {}
            if reply:
                reply(data.get("responseData") or {} if status.get("result") else
                      ObsError(f"{data.get('requestType')}: {status.get('comment') or status.get('code')}"))
