"""Click on the update line: download, signature check, installer start. No network; a throw-away key in a temp folder."""
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication

from convert_win import ui, update_check as uc

ROOT = Path(__file__).resolve().parent.parent
TAG = "v9.9.9"
SETUP = b"MZ pretend installer" * 100


def sign(folder, setup_bytes, password="correct horse battery"):
    """Signature made by the real release script, as at publishing time."""
    key, setup = folder / "k.key", folder / f"Convert-Setup-{TAG}.exe"
    setup.write_bytes(setup_bytes)
    ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command"]
    script = ROOT / "tools" / "release_sign.ps1"
    pw = f"(ConvertTo-SecureString '{password}' -AsPlainText -Force)"
    # CI runs the tests from PowerShell 7: its module path breaks ConvertTo-SecureString in Windows PowerShell
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    if not key.exists():
        subprocess.run(ps + [f"& '{script}' -NewKey -KeyFile '{key}' -Password {pw}"], check=True, capture_output=True, env=env)
    subprocess.run(ps + [f"& '{script}' -Setup '{setup}' -KeyFile '{key}' -Password {pw}"], check=True, capture_output=True, env=env)
    return int(Path(f"{key}.pub").read_text(), 16), Path(f"{setup}.sig").read_bytes()


def setUpModule():
    global KEY, SIG, _TMP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])
    _TMP = tempfile.TemporaryDirectory()
    KEY, SIG = sign(Path(_TMP.name), SETUP)


def tearDownModule():
    _TMP.cleanup()


class Verify(unittest.TestCase):
    def good(self):
        return uc.message(TAG, hashlib.sha256(SETUP).hexdigest())

    def test_the_release_script_and_the_app_agree(self):
        self.assertTrue(uc.verify(self.good(), SIG, KEY))

    def test_anything_else_is_refused(self):
        flipped = bytes([SIG[0] ^ 1]) + SIG[1:]
        other_version = uc.message("v9.9.10", hashlib.sha256(SETUP).hexdigest())
        for data, sig, key in ((other_version, SIG, KEY), (self.good() + b"x", SIG, KEY), (self.good(), flipped, KEY),
                               (self.good(), SIG[:-1], KEY), (self.good(), b"", KEY), (self.good(), b"\xff" * len(SIG), KEY),
                               (self.good(), SIG, 0)):
            self.assertFalse(uc.verify(data, sig, key))


class EmbeddedKey(unittest.TestCase):
    def test_the_release_key_is_in_the_app(self):  # a lost or mistyped key would leave every installed copy on the link
        self.assertEqual(uc.PUBLIC_KEY.bit_length(), 3072)
        self.assertTrue(uc.PUBLIC_KEY % 2)


class Download(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def download(self, setup=SETUP, sig="the good one", tag=TAG):
        sig = SIG if sig == "the good one" else sig
        urls = []

        def get(url):
            urls.append(url)
            if sig is None and url.endswith(".sig"):
                raise OSError("404")
            return io.BytesIO(sig if url.endswith(".sig") else setup)

        with mock.patch.object(uc, "_get", get), mock.patch.object(uc, "PUBLIC_KEY", KEY):
            return uc.download(tag, self.dir), urls

    def test_a_signed_installer_is_kept(self):
        (self.dir / "Convert-Setup-v0.0.1.exe").write_bytes(b"old")
        path, urls = self.download()
        self.assertEqual(path.read_bytes(), SETUP)
        self.assertEqual([p.name for p in self.dir.iterdir()], [f"Convert-Setup-{TAG}.exe"])
        self.assertTrue(all(u.startswith(uc.DOWNLOAD + TAG + "/Convert-Setup-v9.9.9.exe") for u in urls))

    def test_a_bad_one_leaves_nothing(self):
        for setup, sig, tag in ((SETUP + b"evil", SIG, TAG), (SETUP, None, TAG), (SETUP, SIG, "v9.9.10"),
                                (SETUP, SIG, "../../evil")):  # tampered, unsigned, other version, odd tag
            self.assertIsNone(self.download(setup, sig, tag)[0], tag)
            self.assertEqual(list(self.dir.iterdir()), [])
        with mock.patch.object(uc, "MAX_SETUP", 10):
            self.assertIsNone(self.download()[0])
        self.assertEqual(list(self.dir.iterdir()), [])


class Window(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        env = mock.patch.dict(os.environ, {"APPDATA": t.name, "LOCALAPPDATA": t.name})
        frozen = mock.patch.object(sys, "frozen", True, create=True)
        for p in (env, frozen):
            p.start()
            self.addCleanup(p.stop)
        self.win = ui.Window()
        self.notice = self.win.update_notice
        self.notice.show_for(uc.PAGE_PREFIX + "tag/" + TAG)

    def test_the_line_offers_the_install(self):
        self.assertEqual(self.notice.text(), "Update ready: click to install v9.9.9")

    def test_click_downloads_then_starts_the_installer_and_quits(self):
        with mock.patch.object(ui.UpdateDownload, "start") as start:
            self.notice._open()
            self.notice._open()  # a second click while downloading does nothing
        start.assert_called_once_with(TAG)
        with mock.patch.object(os, "startfile") as run, mock.patch.object(QApplication, "quit") as quit_:
            self.win._update_downloaded(r"C:\x\Convert-Setup-v9.9.9.exe")
        run.assert_called_once_with(r"C:\x\Convert-Setup-v9.9.9.exe")
        quit_.assert_called_once()

    def test_a_refused_download_runs_nothing_and_opens_the_page(self):
        with mock.patch.object(os, "startfile") as run, mock.patch.object(ui.webbrowser, "open") as page, \
                mock.patch.object(QApplication, "quit") as quit_:
            self.win._update_downloaded("")
        run.assert_not_called()
        quit_.assert_not_called()
        page.assert_called_once_with(uc.PAGE_PREFIX + "tag/" + TAG)

    def test_nothing_is_installed_during_a_conversion(self):
        self.win.worker = object()
        with mock.patch.object(ui.UpdateDownload, "start") as start:
            self.notice._open()
        start.assert_not_called()
        with mock.patch.object(os, "startfile") as run:
            self.win._update_downloaded(r"C:\x\a.exe")
        run.assert_not_called()
        self.win.worker = None


if __name__ == "__main__":
    unittest.main()
