"""v0.2.13, the window: files forwarded to a busy window arrive, the choice survives new files, a kept original is not red."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image
from PySide6.QtWidgets import QApplication

from convert_win import ui

ROOT = Path(__file__).resolve().parent.parent
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # a child's log may still be held
app = None

# The first instance: the real run(), its pipe already listening, then busy for 3 s before it serves anyone.
_SERVER = """
import json, time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from convert_win import ui

class Busy(ui.Window):
    def __init__(self):
        super().__init__()
        print("ready", flush=True)
        time.sleep(3)
        QTimer.singleShot(3000, lambda: (print(json.dumps(self.files), flush=True), QApplication.instance().quit()))

ui.Window = Busy
ui.run([])
"""
_CLIENT = "import sys\nfrom convert_win import ui\nsys.exit(ui.run(sys.argv[1:]))"


def setUpModule():
    global app
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = _tmp.name
    app = QApplication.instance() or QApplication([])


class Case(unittest.TestCase):
    def setUp(self):
        fresh = tempfile.mkdtemp(dir=_tmp.name)
        env = mock.patch.dict(os.environ, {"APPDATA": fresh, "LOCALAPPDATA": fresh})
        env.start()
        self.addCleanup(env.stop)
        self.settings_home = Path(fresh)
        self.dir = Path(tempfile.mkdtemp(dir=_tmp.name))

    def png(self, name):
        p = self.dir / name
        Image.new("RGB", (8, 8), "blue").save(p)
        return str(p)


class HandOver(Case):
    def test_three_launches_reach_a_busy_window(self):
        (self.settings_home / "Convert").mkdir()
        (self.settings_home / "Convert" / "settings.json").write_text('{"update_check": false}', "utf-8")  # no network
        # getpass.getuser() reads LOGNAME first: a pipe and a mutex of our own, never those of a Convert open on this PC
        env = {**os.environ, "LOGNAME": f"convert-test-{os.getpid()}", "PYTHONPATH": str(ROOT)}
        procs = []
        self.addCleanup(_stop, procs)  # by Popen handle: only what this test started

        def start(code, *args):
            procs.append(subprocess.Popen([sys.executable, "-c", code, *args], cwd=ROOT, env=env, text=True,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE))
            return procs[-1]

        server = start(_SERVER)
        self.assertEqual(server.stdout.readline().strip(), "ready")
        files = [self.png(f"{i}.png") for i in range(3)]
        for client in [start(_CLIENT, f) for f in files]:
            client.communicate(timeout=30)
            self.assertEqual(client.returncode, 0)
        got = server.communicate(timeout=30)[0]
        self.assertEqual(sorted(json.loads(got)), sorted(files))


def _stop(procs):
    for p in procs:
        if p.poll() is None:
            p.kill()
        p.communicate(timeout=10)


class Choice(Case):
    def setUp(self):
        super().setUp()
        self.win = ui.Window()
        self.win.add_files([self.png("a.png")])
        self.pick("webp", 55)

    def pick(self, fid, quality):
        self.win.fmt.setCurrentIndex(self.win.fmt.findData(fid))
        self.win.opt_widgets["quality"].setValue(quality)

    def chosen(self):
        return self.win.fmt.currentData(), self.win.opt_widgets["quality"].value()

    def test_format_and_options_survive_another_file_but_are_not_saved(self):
        self.win.add_files([self.png("b.png")])
        self.assertEqual(self.chosen(), ("webp", 55))
        self.assertNotEqual(self.win.st["options"]["image"]["quality"], 55)

    def test_format_and_options_survive_a_removal(self):
        self.win.add_files([self.png("b.png")])
        self.win._remove(1)
        self.assertEqual(self.chosen(), ("webp", 55))

    def test_change_made_during_a_run_survives_its_end(self):
        self.win.worker = mock.Mock(trash=False, cancelled=False)
        self.win.pending = [self.png("b.png")]
        self.win._done([], [])
        self.assertEqual(self.chosen(), ("webp", 55))

    def test_clear_then_add_uses_the_saved_format(self):
        self.win.st["last_format"]["image"] = "jpg"
        self.win._clear()
        self.win.add_files([self.png("b.png")])
        self.assertEqual(self.win.fmt.currentData(), "jpg")

    def test_another_kind_does_not_keep_the_choice(self):
        wav = self.dir / "a.wav"
        wav.touch()
        self.win.add_files([wav])
        self.assertEqual(self.win.fmt.count(), 0)  # image and audio together: nothing offered, as before


class NoteColour(Case):
    def test_only_a_kept_original_is_not_an_error(self):
        kept = f"clip.mp4{ui.KEPT}only the sound was converted)"
        other = "b.png: converted, but the original could not be moved to the Recycle Bin"
        for errs, notes, save_error, kind in (([], [kept], "", "ok"), ([], [kept, other], "", "error"),
                                              ([], [kept], "Settings could not be saved.", "error"),
                                              ([("c.png", "bad")], [kept], "", "error")):
            win = ui.Window()
            win.worker = mock.Mock(trash=False, cancelled=False)
            win.save_error = save_error
            win._done([], errs, notes)
            self.assertEqual(win.msg.objectName(), kind, (errs, notes, save_error))


if __name__ == "__main__":
    unittest.main()
