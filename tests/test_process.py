import sys
import os
import tempfile
from pathlib import Path
from unittest import mock
from convert_win.process import find_tool
import threading
import unittest

from convert_win import process


class Process(unittest.TestCase):
    def test_run_captures_output(self):
        # bytes, not print(): the child's console encoding differs between machines (cp1252 on a CI runner)
        rc, out, _ = process.run([sys.executable, "-c", "import sys;sys.stdout.buffer.write('h\\u00e9llo'.encode('utf-8'))"])
        self.assertEqual((rc, out.strip()), (0, "héllo"))

    def test_nonzero_exit_and_stderr(self):
        rc, _, err = process.run([sys.executable, "-c", "import sys;sys.stderr.write('boom');sys.exit(3)"])
        self.assertEqual((rc, err), (3, "boom"))

    def test_cancel_stops_a_long_process(self):
        ev = threading.Event()
        threading.Timer(0.5, ev.set).start()
        with self.assertRaises(process.Cancelled):
            process.run([sys.executable, "-c", "import time;time.sleep(30)"], ev)

    def test_no_window_flag(self):
        self.assertEqual(process.NO_WINDOW, 0x08000000)


if __name__ == "__main__":
    unittest.main()


class WingetLinks(unittest.TestCase):
    def test_a_tool_winget_just_installed_is_found_without_a_new_path(self):
        with tempfile.TemporaryDirectory() as t:
            links = Path(t) / "Microsoft" / "WinGet" / "Links"
            links.mkdir(parents=True)
            (links / "ffmpeg.exe").write_bytes(b"MZ")
            with mock.patch.dict(os.environ, {"PATH": "", "LOCALAPPDATA": t}):
                self.assertEqual(find_tool("ffmpeg"), str(links / "ffmpeg.exe"))
                self.assertIsNone(find_tool("ffprobe"))
