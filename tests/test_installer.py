"""installer\\runtime.iss compiled with a fake payload and run into a temp folder (no registry, no shortcut):
a setup killed at any file leaves an app that still has its exe and the matching runtime. Skipped without Inno Setup."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ISCC = next((p for p in (shutil.which("iscc"),
                         os.path.expandvars(r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"),
                         str(Path.home() / r"AppData\Local\Programs\Inno Setup 6\ISCC.exe"))  # tests move LOCALAPPDATA
             if p and os.path.isfile(p)), None)

ISS = r"""
#define AppVersion "2.0.0"
#define Payload "{work}\payload"
#define Hook "; BeforeInstall: Die"
[Setup]
AppName=ConvertRuntimeTest
AppVersion={{#AppVersion}}
DefaultDirName={work}\app
Uninstallable=no
CreateUninstallRegKey=no
PrivilegesRequired=lowest
OutputDir={work}
OutputBaseFilename=setup
#include "{root}\installer\runtime.iss"
[Code]
procedure ExitProcess(Code: Integer); external 'ExitProcess@kernel32.dll stdcall';
var Count: Integer;
{{ /die=N ends the process before the Nth file, as a crash or "end task" would: no rollback, no cleanup }}
procedure Die();
begin
  Count := Count + 1;
  if Count = StrToInt(ExpandConstant('{{param:die|0}}')) then ExitProcess(9);
end;
"""


def tree(folder):
    return {p.relative_to(folder).as_posix(): p.read_text() for p in folder.rglob("*") if p.is_file()}


OLD = {"Convert.exe": "old", "_internal/python.dll": "old", "_internal/lib/a.pyd": "old"}
NEW = {"Convert.exe": "new", "_internal-2.0.0/python.dll": "new", "_internal-2.0.0/lib/a.pyd": "new"}


@unittest.skipUnless(os.name == "nt" and ISCC, "Inno Setup not found")
class InterruptedSetup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="convert-iss-")
        cls.work = Path(cls.tmp.name)
        cls.fill(cls.work / "payload", NEW)
        (cls.work / "t.iss").write_text(ISS.format(work=cls.work, root=ROOT), "utf-8")
        subprocess.run([ISCC, "/Q", str(cls.work / "t.iss")], check=True, capture_output=True, timeout=120)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def fill(folder, files):
        shutil.rmtree(folder, ignore_errors=True)
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)

    def setup_run(self, die=0):
        env = {**os.environ, "TEMP": str(self.work), "TMP": str(self.work)}  # a killed setup leaves its is-*.tmp here
        return subprocess.run([str(self.work / "setup.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", f"/die={die}"],
                              env=env, timeout=120).returncode

    def test_upgrade_replaces_the_runtime_and_removes_the_old_one(self):
        app = self.work / "app"
        self.fill(app, OLD)
        self.assertEqual(self.setup_run(), 0)
        self.assertEqual(tree(app), NEW)
        self.assertFalse((app / "_internal").exists())

    def test_killed_before_any_file_the_old_app_is_whole(self):
        app = self.work / "app"
        for die in (1, 2, 3):  # first runtime file, middle of the runtime, runtime done and exe not yet
            with self.subTest(die=die):
                self.fill(app, OLD)
                self.assertNotEqual(self.setup_run(die), 0)
                self.assertEqual({k: v for k, v in tree(app).items() if k in OLD}, OLD)
                self.assertEqual(self.setup_run(), 0)  # the next run finishes the job
                self.assertEqual(tree(app), NEW)

    def test_repairs_an_app_that_lost_its_runtime(self):  # what v0.2.10 and earlier setups could leave
        app = self.work / "app"
        self.fill(app, {"Convert.exe": "old"})
        self.assertEqual(self.setup_run(), 0)
        self.assertEqual(tree(app), NEW)


if __name__ == "__main__":
    unittest.main()
