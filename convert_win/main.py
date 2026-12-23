"""Entry point. `--cli [format] files...` converts without a window; `--cli` alone lists formats.
`--quick <format> files...` converts without a window and shows a Windows toast notification (the Explorer flyout)."""
import sys
from pathlib import Path

from . import settings
from .formats import OUTPUTS


USAGE = """Convert for Windows
  Convert.exe [files]               open the window
  Convert.exe --quick FORMAT files  convert without a window (the Explorer submenu); the result is a notification
  Convert.exe --cli [FORMAT files]  convert in a console; --cli alone lists the format ids
  Convert.exe --install-menu        add Convert to the Explorer menu (current user)
  Convert.exe --uninstall-menu      remove it
  Convert.exe --version | --help"""


def _attach_console():
    """A windowed exe has no console: attach the parent's so the output shows."""
    if getattr(sys, "frozen", False):
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8")
            sys.stderr = sys.stdout
    for s in (sys.stdout, sys.stderr):  # None in the windowed exe
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")  # a file name the console encoding cannot write must not fail the run


def cli(argv):
    _attach_console()
    if not argv:
        for t, fmts in OUTPUTS.items():
            print(f"{t}: " + " ".join(fmts))
        return 0
    fmt_id, files = argv[0], argv[1:]
    if not files:
        print("usage: Convert.exe --cli FORMAT files", file=sys.stderr)
        return 2
    from .converter import KEPT, convert_file, describe, scrub
    st = settings.load()
    code = 0
    for f in files:
        try:
            notes = []
            for out in convert_file(f, fmt_id, st["options"], st["trash_originals"], notes=notes):
                print(f"{f} -> {out}")
            for n in notes:
                print(f"{'note' if KEPT in n else 'warning'}: {n}", file=sys.stderr)
        except Exception as e:  # report each file, keep going
            settings.setup_logging().error("failed %s: %s", Path(f).name, scrub(describe(e), f))
            print(f"{f}: {describe(e)}", file=sys.stderr)
            code = 1
    return code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # before the log: the uninstaller runs --uninstall-menu elevated, which must not write or prune in a user folder
    if argv and argv[0] in ("--install-menu", "--uninstall-menu"):
        from . import shell_integration
        (shell_integration.install if argv[0] == "--install-menu" else shell_integration.uninstall)()
        return 0
    settings.setup_logging()
    if argv and argv[0] == "--cli":
        return cli(argv[1:])
    if argv and argv[0] == "--quick":
        from . import quick
        return quick.run(argv[1:])
    if argv and argv[0] in ("--version", "--help", "-h"):
        _attach_console()
        from .version import CONVERT_VERSION
        print(f"Convert {CONVERT_VERSION}" if argv[0] == "--version" else USAGE)
        return 0
    if argv and argv[0].startswith("--"):  # a typo must not open the window or be dropped silently
        _attach_console()
        print(f"unknown option {argv[0]}\n{USAGE}", file=sys.stderr)
        return 2
    from . import ui
    from .converter import _is_network_path
    return ui.run([a for a in argv if not _is_network_path(a) and Path(a).is_file()])  # is_file() would touch a UNC share


if __name__ == "__main__":
    sys.exit(main())
