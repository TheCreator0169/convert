"""The installer runs elevated and installs to Program Files. Static checks on convert.iss, and migrate.ps1 (which removes
the per-user install of v0.2.11 and earlier) run for real on temp folders and a test registry key."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ISS = (ROOT / "installer" / "convert.iss").read_text("utf-8-sig")


def section(name):
    body = ISS.split(f"\n[{name}]", 1)[1].split("\n[", 1)[0]
    return [line for line in body.splitlines() if line and not line.startswith((";", "#"))]


class ElevatedSetup(unittest.TestCase):
    def test_program_files_and_no_way_back_to_a_user_folder(self):
        setup = section("Setup")
        self.assertIn("PrivilegesRequired=admin", setup)
        self.assertIn(r"DefaultDirName={commonpf64}\Convert", setup)
        self.assertFalse([line for line in setup if line.startswith("PrivilegesRequiredOverridesAllowed")])

    def test_user_steps_do_not_run_elevated(self):
        run = section("Run")
        for needle in ("--install-menu", "migrate.ps1", r'register.ps1"" -AppDir ""{app}"""', "cm:OpenConvert"):
            lines = [line for line in run if needle in line]
            self.assertTrue(lines, needle)
            for line in lines:
                self.assertIn("runasoriginaluser", line)
        trust = [line for line in run if "-TrustOnly" in line]
        self.assertEqual(len(trust), 1)
        self.assertNotIn("runasoriginaluser", trust[0])
        self.assertLess(next(i for i, line in enumerate(run) if "migrate.ps1" in line),
                        next(i for i, line in enumerate(run) if "register.ps1" in line))

    def test_code_starts_user_programs_as_the_user(self):
        code = ISS.split("\n[Code]", 1)[1]
        self.assertNotIn("Exec(WingetExe()", code.replace("ExecAsOriginalUser(WingetExe()", ""))
        self.assertIn("ExecAsOriginalUser(WingetExe()", code)

    def test_nothing_goes_to_hkcu_or_user_folders_as_admin(self):
        self.assertNotIn("[Registry]", ISS)
        self.assertNotIn("{userprograms}", "\n".join(section("Icons")))


@unittest.skipUnless(os.name == "nt", "Windows only")
class Migrate(unittest.TestCase):
    KEY = r"HKCU:\Software\ConvertTestMigrate"

    def ps(self, command):
        exe = os.path.expandvars(r"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe")
        env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
        return subprocess.run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], env=env,
                              capture_output=True, text=True, timeout=120)

    def migrate(self, tmp):
        return self.ps(f"& '{ROOT / 'installer' / 'migrate.ps1'}' -Old '{tmp / 'old'}' -Keys '{self.KEY}\\gone'"
                       f" -Shortcuts '{tmp / 'Convert.lnk'}' -Package 'ConvertTest.NoSuchPackage'")

    def tearDown(self):
        self.ps(f"Remove-Item '{self.KEY}' -Recurse -Force -ErrorAction SilentlyContinue")

    def test_removes_the_per_user_install(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "old" / "win11").mkdir(parents=True)
            for name in ("old/unins000.exe", "old/win11/register.ps1", "Convert.lnk", "keep.txt"):
                (tmp / name).write_text("x")
            self.ps(f"New-Item '{self.KEY}\\gone' -Force | Out-Null")
            done = self.migrate(tmp)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["keep.txt"])
            self.assertEqual(self.ps(f"Test-Path '{self.KEY}\\gone'").stdout.strip(), "False")

    def test_leaves_a_folder_that_is_not_an_install(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp / "old").mkdir()
            (tmp / "old" / "mine.txt").write_text("x")
            (tmp / "Convert.lnk").write_text("x")
            self.assertEqual(self.migrate(tmp).returncode, 0)
            self.assertEqual(sorted(p.name for p in tmp.rglob("*")), ["Convert.lnk", "mine.txt", "old"])




class ElevatedMenuCommand(unittest.TestCase):
    def test_menu_flags_write_no_log(self):
        """The uninstaller runs --uninstall-menu elevated: it must not write or prune in a user-writable folder."""
        from unittest import mock

        from convert_win import main, settings, shell_integration
        with mock.patch.object(settings, "setup_logging") as log, mock.patch.object(shell_integration, "uninstall") as un, \
                mock.patch.object(shell_integration, "install") as inst:
            self.assertEqual(main.main(["--uninstall-menu"]), 0)
            self.assertEqual(main.main(["--install-menu"]), 0)
        un.assert_called_once()
        inst.assert_called_once()
        log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
