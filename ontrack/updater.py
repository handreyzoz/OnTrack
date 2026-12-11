"""Atualização do app pelos Releases do GitHub.

Procura a última versão publicada, baixa o OnTrack-Setup.exe dela e abre o
instalador em modo silencioso. O app fecha em seguida e o instalador o abre
de novo, já atualizado, quando termina.

A rede usa o urllib do Python numa thread à parte (com os certificados e o proxy
do Windows); os resultados voltam para a thread da janela por sinais. O
QNetworkReply do Qt foi evitado de propósito: no PySide 6.8 ele às vezes chega
ao "finished" já marcado como apagado, e a consulta trava.
"""

from dataclasses import dataclass
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal, Slot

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

    # Da thread de rede para a thread da janela
    _check_done = Signal(object)
    _download_step = Signal(int, int)
    _download_done = Signal(object)

    TIMEOUT_S = 20                  # sem receber nada por esse tempo, desiste
    CHUNK = 64 * 1024

    def __init__(self, current: str = __version__, api_url: str = LATEST_URL, parent=None):
        super().__init__(parent)
        self.current = current
        self.api_url = api_url
        self._busy = False
        self._cancel = threading.Event()
        self._check_done.connect(self._on_checked)
        self._download_step.connect(self._on_step)
        self._download_done.connect(self._on_downloaded)

    @property
    def busy(self) -> bool:
        return self._busy

    def cancel(self):
        if self._busy:
            self._cancel.set()

    def _start(self, target, *args):
        self._busy = True
        self._cancel.clear()
        threading.Thread(target=target, args=args, daemon=True).start()

    def _open(self, url: str, accept: str):
        req = urllib.request.Request(url, headers={"User-Agent": f"OnTrack/{self.current}", "Accept": accept})
        return urllib.request.urlopen(req, timeout=self.TIMEOUT_S)

    def _emit(self, signal, *args):
        try:
            signal.emit(*args)
        except RuntimeError:  # o app fechou enquanto a thread trabalhava
            pass

    # ---------- procurar ----------

    def check(self):
        if not self._busy:
            self._start(self._fetch_latest)

    def _fetch_latest(self):
        """Roda na thread de rede."""
        try:
            with self._open(self.api_url, "application/vnd.github+json") as r:
                result = (r.status, r.read(2_000_000))
        except urllib.error.HTTPError as e:
            result = (e.code, b"")
        except (OSError, ValueError):  # sem rede, DNS, tempo esgotado, TLS
            result = (None, b"")
        self._emit(self._check_done, result)

    @Slot(object)
    def _on_checked(self, result):
        self._busy = False
        if self._cancel.is_set():
            return
        status, body = result
        if status == 404:
            self.failed.emit("Ainda não há nenhuma versão publicada para baixar.")
            return
        if status != 200:
            self.failed.emit(_error_text(status))
            return
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            self.failed.emit("O GitHub mandou uma resposta inesperada. Tente de novo mais tarde.")
            return
        version = str(data.get("tag_name") or "").lstrip("vV")
        if not parse_version(version):
            # Sem isso, uma tag como "OnTrack-0.2.0" passaria por "já está na última versão"
            self.failed.emit("O último release não tem um número de versão na tag (use, por exemplo, v1.2.3).")
            return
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
        if self._busy:
            return
        safe = re.sub(r"[^\w.-]", "_", release.version) or "nova"
        path = os.path.join(folder or tempfile.gettempdir(), f"OnTrack-Setup-{safe}.exe")
        self._start(self._fetch_installer, release, path)

    def _fetch_installer(self, release: Release, path: str):
        """Roda na thread de rede. Termina com _download_done((caminho, erro)); erro None = ok, "" = cancelado."""
        part = path + ".part"
        try:
            f = open(part, "wb")
        except OSError as e:
            self._emit(self._download_done, (path, f"Não foi possível salvar o instalador: {e.strerror or e}"))
            return
        error = None
        got = 0
        digest = hashlib.sha256()
        try:
            with f, self._open(release.url, "application/octet-stream") as r:
                total = int(r.headers.get("Content-Length") or 0) or release.size
                while True:
                    if self._cancel.is_set():
                        error = ""
                        break
                    chunk = r.read(self.CHUNK)
                    if not chunk:
                        break
                    f.write(chunk)
                    digest.update(chunk)
                    got += len(chunk)
                    self._emit(self._download_step, got, total)
        except urllib.error.HTTPError as e:
            error = _error_text(e.code)
        except (OSError, ValueError):
            error = "" if self._cancel.is_set() else _error_text(None)
        if error is None:
            if release.size and got != release.size:
                error = "O download veio incompleto. Tente de novo."
            elif release.sha256 and digest.hexdigest() != release.sha256:
                error = "O instalador baixado não confere com o publicado. Tente de novo."
            else:
                try:
                    os.replace(part, path)
                except OSError as e:
                    error = f"Não foi possível salvar o instalador: {e.strerror or e}"
        if error is not None:
            try:
                os.remove(part)
            except OSError:
                pass
        self._emit(self._download_done, (path, error))

    @Slot(int, int)
    def _on_step(self, received: int, total: int):
        if not self._cancel.is_set():
            self.progress.emit(received, total)

    @Slot(object)
    def _on_downloaded(self, result):
        self._busy = False
        path, error = result
        if error is None:
            self.downloaded.emit(path)
        elif error:
            self.failed.emit(error)
