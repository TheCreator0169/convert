"""v0.2.14, the window and the CLI: a short status, retry of what is not done, merge remembered, quiet re-adds."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image
from PySide6.QtWidgets import QApplication

from convert_win import main, settings, ui

_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
app = None


def setUpModule():
    global app
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = _tmp.name
    app = QApplication.instance() or QApplication([])
    ui.apply_theme(app, "dark")  # the real stylesheet: heights are measured with it


class Case(unittest.TestCase):
    def setUp(self):
        fresh = tempfile.mkdtemp(dir=_tmp.name)
        for p in (mock.patch.dict(os.environ, {"APPDATA": fresh, "LOCALAPPDATA": fresh}),
                  mock.patch.object(ui, "PIPE", f"convert-test-{os.getpid()}"),
                  mock.patch("convert_win.converter.send2trash")):
            p.start()
            self.addCleanup(p.stop)
        self.home = Path(fresh)
        self.dir = Path(tempfile.mkdtemp(dir=_tmp.name))

    def png(self, name):
        p = self.dir / name
        Image.new("RGB", (8, 8), "blue").save(p)
        return str(p)


class Status(Case):
    def test_sixty_long_failures_and_notes_stay_short_on_screen(self):
        win = ui.Window()
        win.add_files([self.png(f"{i}.png") for i in range(60)])
        win.show()  # as in the app: the window is on screen when the batch ends
        app.processEvents()
        win.worker = mock.Mock(trash=False, cancelled=False)
        long = "cannot identify this image file " * 40
        win._done([], [(f"{i}.png", long) for i in range(60)], [f"{i}.png: {long}" for i in range(60)])
        self.assertEqual(win.msg.text().count("... and 57 more"), 2)
        self.assertEqual(win.msg.objectName(), "error")
        app.processEvents()
        self.assertLess(win.height(), 700)
        solid = "x" * 200  # no space to wrap at
        win.worker = mock.Mock(trash=False, cancelled=False)
        win._done([], [(solid, solid)] * 5)
        app.processEvents()
        self.assertLessEqual(win.msg.width(), win.list.width())
        self.assertLess(win.height(), 700)
        win.close()


class Retry(Case):
    def setUp(self):
        super().setUp()
        self.win = ui.Window()
        self.calls = []
        self.bad = {"b.png"}
        p = mock.patch.object(ui, "convert_file", side_effect=self.convert)
        p.start()
        self.addCleanup(p.stop)
        self.files = [self.png(n) for n in ("a.png", "b.png", "c.png")]
        self.win.add_files(self.files)
        self.pick("webp")

    def convert(self, f, *args):
        self.calls.append(Path(f).name)
        if Path(f).name in self.bad:
            raise ValueError("broken")
        return [Path(f).with_suffix(".webp")]

    def pick(self, fid):
        self.win.fmt.setCurrentIndex(self.win.fmt.findData(fid))

    def run_batch(self):
        self.calls.clear()
        self.win._start()
        self.win.worker.wait()
        while self.win.worker:
            app.processEvents()
        return self.calls

    def states(self):
        return [self.win.list.item(i).data(ui.STATE_ROLE) for i in range(self.win.list.count())]

    def test_only_the_failed_file_is_converted_again(self):
        self.run_batch()
        self.assertEqual(self.states(), ["done", "failed", "done"])
        self.bad.clear()
        self.assertEqual(self.run_batch(), ["b.png"])
        self.assertEqual(self.states(), ["done", "done", "done"])
        self.assertIn("Done: 1 file(s)", self.win.msg.text())

    def test_tiles_during_the_retry_and_the_index_of_a_new_failure(self):
        self.run_batch()
        with mock.patch.object(ui, "Worker") as worker:
            self.win._start()
            self.assertEqual(worker.call_args.args[0], [self.files[1]])
            self.assertEqual(self.states(), ["done", "waiting", "done"])
            self.win._progress(0, "b.png")
            self.assertEqual(self.states(), ["done", "working", "done"])
            self.assertIn("(1/1)", self.win.msg.text())
        self.win.worker = None

    def test_a_cancelled_file_is_converted_again(self):
        def cancel(f, *args):
            if Path(f).name == "b.png":
                self.win.worker.cancel.set()
                raise ui.Cancelled()
            return self.convert(f, *args)

        with mock.patch.object(ui, "convert_file", side_effect=cancel):
            self.run_batch()
        self.bad.clear()
        self.assertEqual(self.run_batch(), ["b.png", "c.png"])

    def test_all_done_converts_all_again(self):
        self.bad.clear()
        self.run_batch()
        self.assertEqual(self.run_batch(), ["a.png", "b.png", "c.png"])

    def test_a_changed_option_format_or_switch_converts_all(self):
        self.run_batch()
        self.win.opt_widgets["quality"].setValue(33)
        self.assertEqual(len(self.run_batch()), 3)
        self.pick("jpg")
        self.assertEqual(len(self.run_batch()), 3)
        self.win.trash.setChecked(True)
        self.assertEqual(len(self.run_batch()), 3)

    def test_an_added_and_a_modified_file_count_as_not_done(self):
        self.run_batch()
        self.win.add_files([self.png("d.png")])
        Path(self.files[0]).write_bytes(b"changed on disk")
        self.assertEqual(self.run_batch(), ["a.png", "b.png", "d.png"])

    def test_adding_nothing_keeps_the_result_and_its_button(self):
        self.run_batch()
        text = self.win.msg.text()
        self.win.add_files([])
        self.win.add_files([self.files[0]])
        self.assertEqual(self.win.msg.text(), text)
        self.assertFalse(self.win.open_btn.isHidden())
        self.win.add_files([self.dir / "x.exe"])
        self.assertIn("Skipped", self.win.msg.text())
        self.assertFalse(self.win.open_btn.isHidden())


class MergeRemembered(Case):
    def test_merge_survives_a_reload_and_one_file_does_not_overwrite_it(self):
        st = settings.load()
        st["last_format"] = {"image": "merge", "pdf": "merge", "doc": "merge"}
        settings.save(st)
        self.assertEqual(settings.load()["last_format"], {"image": "merge", "pdf": "merge"})
        win = ui.Window()
        win.add_files([self.png("a.png")])
        self.assertNotEqual(win.fmt.currentData(), "merge")
        self.assertEqual(win.st["last_format"]["image"], "merge")
        win.add_files([self.png("b.png")])  # Explorer hands the files over one by one
        self.assertEqual(win.fmt.currentData(), "merge")


class Cli(Case):
    def test_format_without_a_file_is_a_usage_error(self):
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(main.main(["--cli", "mp3"]), 2)
        self.assertEqual(err.getvalue().count("\n"), 1)
        self.assertIn("usage", err.getvalue())
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main.main(["--cli"]), 0)

    def test_a_name_the_console_cannot_write_and_a_neutral_note(self):
        def convert(f, *args, notes):
            notes.append(f"x{ui.KEPT}sound only)")
            return ["\u4f60.mp3"]

        out, err = (io.TextIOWrapper(io.BytesIO(), encoding="cp1252") for _ in range(2))
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err), \
                mock.patch("convert_win.converter.convert_file", side_effect=convert):
            self.assertEqual(main.main(["--cli", "mp3", "\u4f60.wav"]), 0)
            err.flush()
        self.assertTrue(err.buffer.getvalue().startswith(b"note: "), err.buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
