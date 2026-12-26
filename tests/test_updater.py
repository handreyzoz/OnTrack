import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import tempfile
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEventLoop
from PySide6.QtWidgets import QApplication

from ontrack import updater
from ontrack.updater import Release, Updater

app = QCoreApplication.instance() or QApplication([])

INSTALLER = os.urandom(300_000)  # um "instalador" de mentira


def wait_for(cond, seconds: float = 5.0):
    end = time.monotonic() + seconds
    while not cond() and time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        time.sleep(0.005)


class FakeGitHub(BaseHTTPRequestHandler):
    routes: dict[str, tuple[int, bytes]] = {}
    agents: list[str] = []
    delay = 0.0  # demora antes de responder

    def do_GET(self):
        self.agents.append(self.headers.get("User-Agent", ""))
        time.sleep(self.delay)
        status, body = self.routes.get(self.path, (404, b'{"message": "Not Found"}'))
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def release_json(tag: str, base: str, digest: str | None = None, with_asset: bool = True) -> bytes:
    asset = {"name": updater.ASSET_NAME, "size": len(INSTALLER),
             "browser_download_url": f"{base}/download/{tag}/{updater.ASSET_NAME}"}
    if digest:
        asset["digest"] = digest
    return json.dumps({"tag_name": tag, "body": "Novidades\n- botão de atualizar",
                       "assets": [asset] if with_asset else []}).encode()


class VersionTest(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(updater.parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(updater.parse_version("0.2.0-beta"), (0, 2, 0))
        self.assertTrue(updater.is_newer("v0.2.0", "0.1.0"))
        self.assertTrue(updater.is_newer("0.10.0", "0.9.9"))
        self.assertFalse(updater.is_newer("v0.1.0", "0.1.0"))
        self.assertFalse(updater.is_newer("0.1", "0.1.0"))
        self.assertFalse(updater.is_newer("0.0.9", "0.1.0"))
        self.assertFalse(updater.is_newer("lixo", "0.1.0"))

    def test_release_from_json(self):
        data = json.loads(release_json("v0.2.0", "https://github.com", digest="sha256:ABC"))
        r = updater.release_from_json(data)
        self.assertEqual((r.version, r.size, r.sha256), ("0.2.0", len(INSTALLER), "abc"))
        self.assertIsNone(updater.release_from_json(json.loads(release_json("v0.2.0", "https://x", with_asset=False))))
        self.assertIsNone(updater.release_from_json(json.loads(release_json("v0.2.0", "http://inseguro"))))

    def test_source_checkout_does_not_self_install(self):
        self.assertFalse(updater.can_install())


class UpdaterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeGitHub.routes = {f"/download/v0.2.0/{updater.ASSET_NAME}": (200, INSTALLER)}
        FakeGitHub.agents = []
        FakeGitHub.delay = 0.0
        self.dir = tempfile.mkdtemp()
        self.up = Updater(current="0.1.0", api_url=f"{self.base}/latest")
        self.events = []
        for name in ("checked", "downloaded", "failed"):
            getattr(self.up, name).connect(lambda v, n=name: self.events.append((n, v)))

    def check(self):
        self.up.check()
        wait_for(lambda: self.events)
        return self.events.pop()

    def test_finds_newer_version_and_downloads_it(self):
        digest = "sha256:" + hashlib.sha256(INSTALLER).hexdigest()
        FakeGitHub.routes["/latest"] = (200, release_json("v0.2.0", self.base, digest))
        kind, release = self.check()
        self.assertEqual(kind, "checked")
        self.assertEqual(release.version, "0.2.0")
        self.assertTrue(FakeGitHub.agents[0].startswith("OnTrack/"))

        progress = []
        self.up.progress.connect(lambda got, total: progress.append((got, total)))
        self.up.download(release, self.dir)
        wait_for(lambda: self.events)
        kind, path = self.events.pop()
        self.assertEqual(kind, "downloaded")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), INSTALLER)
        self.assertEqual(progress[-1], (len(INSTALLER), len(INSTALLER)))
        self.assertFalse(os.path.exists(path + ".part"))

    def test_up_to_date(self):
        FakeGitHub.routes["/latest"] = (200, release_json("v0.1.0", self.base))
        self.assertEqual(self.check(), ("checked", None))

    def test_no_release_yet(self):
        kind, message = self.check()
        self.assertEqual(kind, "failed")
        self.assertIn("nenhuma versão publicada", message)

    def test_tag_without_version_is_reported(self):
        FakeGitHub.routes["/latest"] = (200, release_json("OnTrack-release", self.base))
        kind, message = self.check()
        self.assertEqual(kind, "failed")
        self.assertIn("número de versão", message)

    def test_results_arrive_on_the_gui_thread(self):
        FakeGitHub.routes["/latest"] = (200, release_json("v0.1.0", self.base))
        threads = []
        self.up.checked.connect(lambda _: threads.append(threading.current_thread()))
        self.check()
        self.assertEqual(threads, [threading.main_thread()])

    def test_busy_ignores_second_request(self):
        FakeGitHub.delay = 0.3
        FakeGitHub.routes["/latest"] = (200, release_json("v0.1.0", self.base))
        self.up.check()
        self.up.check()  # ainda procurando: ignora
        wait_for(lambda: not self.up.busy)
        wait_for(lambda: len(self.events) > 1, 0.5)
        self.assertEqual(self.events, [("checked", None)])
        self.assertEqual(len(FakeGitHub.agents), 1)

    def test_release_without_installer(self):
        FakeGitHub.routes["/latest"] = (200, release_json("v0.2.0", self.base, with_asset=False))
        kind, message = self.check()
        self.assertEqual(kind, "failed")
        self.assertIn("sem o instalador", message)

    def test_corrupted_download_is_discarded(self):
        release = Release("0.2.0", f"{self.base}/download/v0.2.0/{updater.ASSET_NAME}",
                          len(INSTALLER), "0" * 64, "")
        self.up.download(release, self.dir)
        wait_for(lambda: self.events)
        kind, message = self.events.pop()
        self.assertEqual(kind, "failed")
        self.assertIn("não confere", message)
        self.assertEqual(os.listdir(self.dir), [])

    def test_cancel_is_silent_and_cleans_up(self):
        FakeGitHub.delay = 0.3  # o cancelamento chega antes dos dados
        release = Release("0.2.0", f"{self.base}/download/v0.2.0/{updater.ASSET_NAME}", len(INSTALLER), "", "")
        self.up.download(release, self.dir)
        self.up.cancel()
        wait_for(lambda: not self.up.busy)
        wait_for(lambda: self.events, 0.3)
        self.assertEqual(self.events, [])
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == "__main__":
    unittest.main()
