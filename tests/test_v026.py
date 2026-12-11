"""v0.2.6: hardening (HTML local files, RTF nesting, ffconcat), stability (timeouts, cancel, close) and lazy imports."""
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from convert_win import converter, doc_conv, ffmpeg_conv, process, quick
from convert_win.formats import DEFAULTS, OUTPUTS

ROOT = Path(__file__).resolve().parent.parent


def setUpModule():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)


class Documents(Tmp):
    def test_no_local_file_is_read_through_a_background(self):
        blue = QImage(32, 32, QImage.Format_RGB32)
        blue.fill(QColor(0, 0, 255))
        png = self.dir / "secret.png"
        blue.save(str(png))
        url = png.as_uri()
        for body in (f'<body background="{url}"><p>hi</p></body>',
                     f'<p style="background-image:url({url})">hi</p>',
                     f'<table><tr><td background="{url}">hi</td></tr></table>',
                     f'<p><img src="{url}">hi</p>'):
            src = self.dir / "a.html"
            src.write_text(body, "utf-8")
            doc = doc_conv.load(src)
            img = QImage(200, 100, QImage.Format_RGB32)
            img.fill(Qt.white)
            from PySide6.QtGui import QPainter
            p = QPainter(img)
            doc.drawContents(p)
            p.end()
            blue_pixels = sum(img.pixelColor(x, y) == QColor(0, 0, 255) for x in range(200) for y in range(100))
            self.assertEqual(blue_pixels, 0, body)

    def test_inline_data_images_still_load(self):
        from PySide6.QtCore import QUrl
        src = self.dir / "a.html"
        src.write_text("<p>x</p>", "utf-8")
        doc = doc_conv.load(src)
        png = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYPj/HwADAgH/"
               "p0CZVQAAAABJRU5ErkJggg==")
        self.assertIsNotNone(doc.resource(doc_conv.QTextDocument.ImageResource, QUrl(png)))

    def test_deeply_nested_rtf_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "nesting"):
            doc_conv._rtf_html("{\\rtf1 " + "{" * 5000)


class Media(Tmp):
    def test_ffconcat_playlist_is_refused_before_ffmpeg_runs(self):
        src = self.dir / "song.mp3"
        src.write_bytes(b"ffconcat version 1.0\nfile secret.wav\n")
        with mock.patch.object(ffmpeg_conv, "find_tool", return_value="ffmpeg"), \
                mock.patch.object(ffmpeg_conv, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "playlist"):
                ffmpeg_conv.convert(src, self.dir / "o.wav", "audio", OUTPUTS["audio"]["wav"], DEFAULTS["audio"])
        run.assert_not_called()

    def test_a_silent_ffmpeg_is_killed(self):
        with self.assertRaisesRegex(RuntimeError, "did not answer"):
            process.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)

    def test_cancel_stays_a_cancel_when_the_output_is_locked(self):
        src = self.dir / "a.wav"
        src.write_bytes(b"RIFF")
        with mock.patch.object(ffmpeg_conv, "convert", side_effect=process.Cancelled()), \
                mock.patch.object(Path, "unlink", side_effect=PermissionError("in use")):
            with self.assertRaises(process.Cancelled):
                converter.convert_file(src, "mp3", DEFAULTS)


class Quick(Tmp):
    def test_the_toast_names_what_was_lost(self):
        def fake(src, fmt, options, trash, notes=None):
            notes.append("a.mkv: 2 audio tracks, only the first was kept")

        with mock.patch.object(converter, "convert_file", fake), mock.patch.object(quick, "notify") as toast, \
                mock.patch.object(quick.settings, "load", return_value={"options": DEFAULTS, "trash_originals": False}):
            self.assertEqual(quick.run(["mp3", "a.mkv"]), 0)
        self.assertIn("only the first was kept", toast.call_args.args[1])


class Close(Tmp):
    def test_closing_during_a_batch_does_not_block_and_quits_afterwards(self):
        from convert_win import ui
        env = {"APPDATA": str(self.dir), "LOCALAPPDATA": str(self.dir)}
        gate = threading.Event()
        src = self.dir / "a.txt"
        src.write_text("x", "utf-8")
        with mock.patch.dict(os.environ, env), mock.patch.object(ui, "convert_file", lambda *a: gate.wait(10) and []):
            win = ui.Window()
            win.show()
            win.add_files([str(src)])
            win._start()
            w = win.worker
            self.assertFalse(win.close())  # ignored for now: the thread is still running
            self.assertTrue(win.isHidden())
            self.assertTrue(w.cancel.is_set())
            win.add_files([])  # a second launch while closing brings the window back
            self.assertTrue(win.isVisible())
            self.assertFalse(win.close())
            with mock.patch.object(QApplication, "quit") as quit_:
                gate.set()
                w.wait(10000)
                QApplication.processEvents()
            quit_.assert_called_once()


class Startup(unittest.TestCase):
    def test_heavy_modules_are_not_imported_before_they_are_needed(self):
        code = ("import sys, convert_win.ui, convert_win.quick; "
                "print([m for m in ('pymupdf', 'send2trash', 'urllib.request') if m in sys.modules])")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "[]", out.stderr)


class Scripts(unittest.TestCase):
    def test_installer_scripts_only_load_system_modules(self):
        for name in ("register.ps1", "unregister.ps1"):
            text = (ROOT / "win11" / name).read_text("utf-8-sig")
            self.assertIn('$env:PSModulePath = "$PSHOME\\Modules"', text, name)


if __name__ == "__main__":
    unittest.main()
