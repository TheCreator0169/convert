"""v0.2.15: old install leftovers, update file clean-up, one window with an administrator one, certificate on untick."""
import ctypes
import os
import subprocess
import sys
import tempfile
import unittest
from ctypes import wintypes
from pathlib import Path

from convert_win import theme, ui, update_check
from tests import test_installer_admin as admin

ROOT = Path(__file__).resolve().parent.parent
FOCUS = """
from PySide6.QtCore import Qt
from PySide6.QtWidgets import *
from convert_win import theme
app = QApplication([])
for pal in (theme.DARK, theme.LIGHT):
    app.setStyleSheet(theme.stylesheet(pal))
    window = QWidget()
    box = QVBoxLayout(window)
    drop, primary, group, other = QListWidget(), QPushButton("Convert"), QGroupBox("Advanced"), QLineEdit()
    drop.setObjectName("drop")
    primary.setObjectName("primary")
    group.setCheckable(True)
    controls = [drop, QComboBox(), QSpinBox(), QCheckBox("Bin"), QPushButton("Clear"), primary, group]
    for c in controls + [other]:
        box.addWidget(c)
    window.show()
    window.activateWindow()
    for c in controls:
        other.setFocus()
        app.processEvents()
        before = c.grab().toImage()
        c.setFocus(Qt.TabFocusReason)
        app.processEvents()
        assert c.hasFocus() and c.grab().toImage() != before, (type(c).__name__, c.objectName())
print("ok")
"""


class LockedOldInstall(admin.Migrate):
    """Runs the parent's tests too: the normal removal must not change."""

    def test_a_file_in_use_is_removed_by_the_next_setup(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "old" / "win11").mkdir(parents=True)
            for name in ("old/unins000.exe", "old/a.txt", "old/win11/ConvertMenu.dll"):
                (tmp / name).write_text("x")
            with open(tmp / "old" / "win11" / "ConvertMenu.dll"):  # Python's open refuses deletion by others
                self.assertEqual(self.migrate(tmp).returncode, 0)
                left = sorted(p.name for p in (tmp / "old").rglob("*") if p.is_file())
                self.assertEqual(left, ["ConvertMenu.dll", "unins000.exe"])
            self.assertEqual(self.migrate(tmp).returncode, 0)
            self.assertFalse((tmp / "old").exists())


class UpdateFiles(unittest.TestCase):
    def test_clean_deletes_installers_only_and_survives_one_in_use(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("Convert-Setup-v0.2.14.exe", "Convert-Setup-v0.2.15.exe", "mine.txt"):
                (Path(d) / name).write_text("x")
            with open(Path(d) / "Convert-Setup-v0.2.14.exe"):
                update_check.clean(d)
            self.assertEqual(sorted(os.listdir(d)), ["Convert-Setup-v0.2.14.exe", "mine.txt"])
            update_check.clean(d)
            self.assertEqual(os.listdir(d), ["mine.txt"])

    def test_clean_without_the_folder(self):
        update_check.clean(Path(tempfile.gettempdir()) / "convert-no-such-folder")


@unittest.skipUnless(os.name == "nt", "Windows only")
class AdministratorWindow(unittest.TestCase):
    def test_a_mutex_we_may_not_open_means_another_window_exists(self):
        class Attributes(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("sd", ctypes.c_void_p), ("inherit", wintypes.BOOL)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = wintypes.HANDLE
        k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        sd = ctypes.c_void_p()
        convert = ctypes.WinDLL("advapi32").ConvertStringSecurityDescriptorToSecurityDescriptorW
        self.assertTrue(convert("D:", 1, ctypes.byref(sd), None))  # an empty list: nobody may open it
        name = f"Convert-test-admin-{os.getpid()}"
        handle = k.CreateMutexW(ctypes.byref(Attributes(ctypes.sizeof(Attributes), sd, False)), False, f"Local\\{name}")
        self.assertTrue(handle)
        self.addCleanup(k.CloseHandle, handle)
        self.assertFalse(ui.claim_first(name))


class KeyboardFocus(unittest.TestCase):
    def test_white_text_is_readable_on_the_blue(self):
        def light(colour):
            parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in parts]
            return 0.2126 * r + 0.7152 * g + 0.0722 * b

        for pal in (theme.DARK, theme.LIGHT):
            self.assertGreaterEqual((light(pal["accent_text"]) + 0.05) / (light(pal["fill"]) + 0.05), 4.5)

    def test_every_control_looks_different_with_the_focus(self):
        """In its own process: only the offscreen platform gives a window the focus for sure."""
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        done = subprocess.run([sys.executable, "-c", FOCUS], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "ok"), done.stdout + done.stderr)


class UntickedMenu(unittest.TestCase):
    def test_setup_removes_the_certificate_elevated(self):
        step = admin.ISS.split("procedure CurStepChanged", 1)[1].split("ssPostInstall", 1)[0]
        after = step.split("not WizardIsTaskSelected('win11menu') then", 1)[1]
        self.assertTrue(after.split("(", 1)[0].strip() == "Exec")  # not ExecAsOriginalUser: the store is machine-wide
        self.assertIn("-CertOnly", after)


if __name__ == "__main__":
    unittest.main()
