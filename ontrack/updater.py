"""Atualização do app pelos Releases do GitHub.

Procura a última versão publicada, baixa o OnTrack-Setup.exe dela e abre o
instalador em modo silencioso. O app fecha em seguida e o instalador o abre
de novo, já atualizado, quando termina.
"""

from dataclasses import dataclass
import hashlib
import json
import os
import re
import sys
import tempfile

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import __version__

REPO = "handreyzoz/OnTrack"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_NAME = "OnTrack-Setup.exe"
# /RELAUNCH=1 faz o instalador abrir o app de novo no fim (ver installer.iss)
INSTALLER_ARGS = "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RELAUNCH=1"


@dataclass(frozen=True)
class Release:
    version: str
    url: str        # download do instalador
    size: int
    sha256: str     # vazio se o GitHub não informou
    notes: str


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3). O que não for número no fim de uma parte é ignorado."""
    nums = []
    for part in text.strip().lstrip("vV").split("."):
        m = re.match(r"\d+", part)
        if not m:
            break
        nums.append(int(m.group()))
    return tuple(nums)


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def release_from_json(data: dict, require_https: bool = True) -> Release | None:
    """Lê a resposta de /releases/latest. None se ela não tiver o instalador."""
    version = str(data.get("tag_name") or "").lstrip("vV")
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict) or asset.get("name") != ASSET_NAME:
            continue
        url = str(asset.get("browser_download_url") or "")
        if not url.startswith("https://" if require_https else ("https://", "http://")):
            continue
        digest = str(asset.get("digest") or "")
        return Release(version, url, int(asset.get("size") or 0),
                       digest[7:].lower() if digest.startswith("sha256:") else "",
                       str(data.get("body") or "").strip())
    return None


def can_install() -> bool:
    """Só o app instalado se atualiza sozinho. Rodando do código, use git pull."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def launch_installer(path: str):
    """Abre o instalador (o Windows pede permissão). OSError se não abrir ou se o usuário negar."""
    os.startfile(path, "open", INSTALLER_ARGS)


def _error_text(status) -> str:
    if status in (403, 429):
        return "O GitHub limitou as consultas por agora. Tente de novo mais tarde."
    if status:
        return f"O GitHub respondeu com erro {status}. Tente de novo mais tarde."
    return "Sem conexão com o GitHub. Confira a internet e tente de novo."


class Updater(QObject):
    checked = Signal(object)        # Release mais nova, ou None se já está na última
    progress = Signal(int, int)     # bytes recebidos, total
    downloaded = Signal(str)        # caminho do instalador baixado
    failed = Signal(str)            # mensagem para o usuário

    TIMEOUT_MS = 20000              # sem receber nada por esse tempo, desiste

    def __init__(self, current: str = __version__, api_url: str = LATEST_URL, parent=None):
        super().__init__(parent)
        self.current = current
        self.api_url = api_url
        self._net = QNetworkAccessManager(self)
        self._reply: QNetworkReply | None = None
        self._canceled = False
        self._file = None
        self._hash = None
        self._release: Release | None = None
        self._path = ""

    @property
    def busy(self) -> bool:
        return self._reply is not None

    def _get(self, url: str, accept: str) -> QNetworkReply:
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", f"OnTrack/{self.current}".encode())
        req.setRawHeader(b"Accept", accept.encode())
        req.setTransferTimeout(self.TIMEOUT_MS)
        self._canceled = False
        return self._net.get(req)

    def cancel(self):
        if self._reply:
            self._canceled = True
            self._reply.abort()

    # ---------- procurar ----------

    def check(self):
        if self.busy:
            return
        self._reply = self._get(self.api_url, "application/vnd.github+json")
        self._reply.finished.connect(self._on_checked)

    def _on_checked(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        if self._canceled:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status == 404:
            self.failed.emit("Ainda não há nenhuma versão publicada para baixar.")
            return
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.failed.emit(_error_text(status))
            return
        try:
            data = json.loads(reply.readAll().data())
        except ValueError:
            data = None
        if not isinstance(data, dict):
            self.failed.emit("O GitHub mandou uma resposta inesperada. Tente de novo mais tarde.")
            return
        version = str(data.get("tag_name") or "").lstrip("vV")
        if not is_newer(version, self.current):
            self.checked.emit(None)
            return
        # Consultando o GitHub (https), o instalador também tem de vir por https
        release = release_from_json(data, require_https=self.api_url.startswith("https://"))
        if not release:
            self.failed.emit(f"A versão {version} foi publicada sem o instalador.")
            return
        self.checked.emit(release)

    # ---------- baixar ----------

    def download(self, release: Release, folder: str | None = None):
        if self.busy:
            return
        safe = re.sub(r"[^\w.-]", "_", release.version) or "nova"
        self._release = release
        self._path = os.path.join(folder or tempfile.gettempdir(), f"OnTrack-Setup-{safe}.exe")
        try:
            self._file = open(self._path + ".part", "wb")
        except OSError as e:
            self.failed.emit(f"Não foi possível salvar o instalador: {e.strerror or e}")
            return
        self._hash = hashlib.sha256()
        self._reply = self._get(release.url, "application/octet-stream")
        self._reply.readyRead.connect(self._on_chunk)
        self._reply.downloadProgress.connect(self._on_progress)
        self._reply.finished.connect(self._on_downloaded)

    def _write(self, reply: QNetworkReply):
        data = reply.readAll().data()
        if data and self._file:
            self._file.write(data)
            self._hash.update(data)

    def _on_chunk(self):
        if self._reply:
            self._write(self._reply)

    def _on_progress(self, received: int, total: int):
        self.progress.emit(received, total if total > 0 else self._release.size)

    def _on_downloaded(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        self._write(reply)
        self._file.close()
        self._file = None
        part = self._path + ".part"
        release = self._release
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if self._canceled:
            error = ""
        elif reply.error() != QNetworkReply.NetworkError.NoError:
            error = _error_text(status)
        elif release.size and os.path.getsize(part) != release.size:
            error = "O download veio incompleto. Tente de novo."
        elif release.sha256 and self._hash.hexdigest() != release.sha256:
            error = "O instalador baixado não confere com o publicado. Tente de novo."
        else:
            error = None
        if error is None:
            try:
                os.replace(part, self._path)
            except OSError as e:
                error = f"Não foi possível salvar o instalador: {e.strerror or e}"
        if error is not None:
            try:
                os.remove(part)
            except OSError:
                pass
            if error:
                self.failed.emit(error)
            return
        self.downloaded.emit(self._path)
