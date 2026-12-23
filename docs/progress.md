# Progress

Read at session start with `CLAUDE.md`, `decisions.md` and `known-issues.md`. Update at session end.
Build details (hashes, archives) live in `BUILD_HISTORY.md`; do not copy them here.

## Current work

**v0.2.15 built from `f46637e`, not published (2026-12-23): installer, access, CI.** Items 26 to 31 of `update-futures-Opus-5.6.md`; tests in `test_v0215.py`. 703 tests pass (1 skipped). Not run for real: the elevated setup steps, a second launch while Convert runs as administrator, the new CI build step (only a push shows it).

**v0.2.14 PUBLISHED 2026-12-23: files that failed or looked wrong.** Items 14 to 25 of `update-futures-Opus-5.6.md`; tests in `test_v0214_media.py`, `test_v0214_docs.py`, `test_v0214_window.py`. Built from `f3991a1`, release at `f7a1f88`, CI green: 694 tests, 12 skipped; download and signature checked with the app's code.

**v0.2.13 PUBLISHED 2026-12-23: nothing lost in silence.** Items 1 to 13 of `update-futures-Opus-5.6.md`; tests in `test_v0213_media.py`, `test_v0213_docs.py`, `test_v0213_window.py`. Built from `2477d4f`, release at `0b189ba`, CI green: 656 tests, 12 skipped; download and signature checked with the app's code.

**v0.2.11 done (2026-12-11): a stopped setup no longer breaks the app** (`installer\runtime.iss`, `tests\test_installer.py`). 589 tests pass. Committed `52897d4`, built from `a9bc617`, PUBLISHED 2026-12-11 (release v0.2.11, `3f8f949`, CI green: 589 tests, 10 skipped, download and signature checked with the app's code).

**v0.2.12 PUBLISHED 2026-12-11** (release v0.2.12, `89bf895`, CI green: 609 tests, 12 skipped; download and signature checked with the app's code; setup tested by the user): install to `Program Files` with an admin prompt (`installer\migrate.ps1` removes the per-user copy), CI actions on Node 24 with Inno Setup installed there, and lot 2 of conversions (PDF to DOCX, MP4 under 25 MB, CSV and JSON, JPEG XL). Standard accounts without an admin password can no longer install.

**v0.2.10 done (2026-12-11): the update line stays.** The release page found is kept in `settings.json` (`update_found`) and shown at every launch until installed, no extra request; hidden when the check is switched off. 586 tests pass. Committed `bced727`, built from `e1e98f7`, PUBLISHED 2026-12-11 (release v0.2.10, `6e839bb`, CI green, download and signature checked with the app's code).

**v0.2.9 coded (2026-12-11): new conversions, "lot 1" approved by the user. 585 tests pass. Committed `398f9fa`, built, PUBLISHED 2026-12-11 (release v0.2.9, `5d2b156`, CI green, download and signature checked with the app's code).**
Plan (order; tests after each step; commit/build/publish only on the user's word):
0. Security first: SVG/EPUB/XPS/CBZ go through MuPDF; check external file reads (by path and from memory), entity bombs, zip size cap (`_check_unzipped`). Drop a format that still reads files.
1. Image inputs SVG, ICO, PSD (composite only), TGA, JP2; output ICO (square, sizes not above source). SVG through pymupdf, pixel cap before rendering.
2. Ebooks/comics EPUB, MOBI, CBZ, XPS into the `pdf` type (output PDF and TXT). Only formats with a real test fixture ship.
3. Subtitles SRT, VTT, ASS (new type, through ffmpeg_conv, cp1252 fallback, warning on ASS styling) and extraction from video. Check every hard-coded type list (ui.SUPPORTED, quick, gen_ext_header, installer RemoveMenuVerbs, _missing_ffmpeg, "video id else audio" places).
4. Merge entry in the format list for 2+ images or 2+ PDFs (name `... merged.pdf`, originals never trashed, not in --cli/--quick).
5. DLL rebuild, one smoke_frozen fixture per family, version 0.2.9, README, known-issues.

**v0.2.7 built, published (2026-12-11): install an update from the update line.** Publishing needs the `.sig` next to the installer (`tools\release_sign.ps1 -Setup ...`); copies up to v0.2.6 only show the link, so the full loop can first be seen from v0.2.7 to v0.2.8.

**Latest published release: v0.2.14** (see the v0.2.14 entry above; CI green).

**v0.2.6 done (2026-12-11): audit release. Committed and built locally, pushed, published.**
- Security: HTML input can no longer read a local file through a background; RTF nesting capped at 1000; ffconcat playlists refused; the elevated PowerShell steps load system modules only.
- Stability: 60 s timeout on the ffmpeg probe and encoder test; cancel kills a stubborn ffmpeg and stays a cancel when the output is locked; closing during a batch hides the window and quits when the batch ends; the quick-convert toast names what was dropped.
- Speed: pymupdf, send2trash and urllib.request are imported on first use (`convert_win.ui` import about 520 ms to 225 ms on this PC).
- Tests: `tests/test_v026.py`.

v0.2.5 details: the log below and `BUILD_HISTORY.md`. The v0.2.4 entry below is history (published).

**v0.2.4 (2026-11-21): Windows 11 menu.**
- Code: a sparse MSIX package `TheCreator0169.Convert` (`win11\AppxManifest.xml`, one desktop10 ItemType "*" entry with Verb Id 0000ConvertMenu) and a native C++ IExplorerCommand DLL (`shell_ext\ConvertMenu.cpp`, built by `tools\build_shell_ext.ps1` with VS 2019 Build Tools). The entry is hidden unless a selected file has a supported extension; it starts Convert.exe with the selected files.
- Signing: `tools\make_msix.ps1` signs with a throw-away self-signed certificate CN=TheCreator0169; its private key is deleted at the end of the build. No SignPath, no paid certificate.
- Installer: still PrivilegesRequired=lowest. Optional task `win11menu` (Windows 11 only, ticked by default) runs `register.ps1` in two steps: `-TrustOnly` elevated (one UAC prompt) adds the certificate to Cert:\LocalMachine\TrustedPeople, then a normal-user step runs Add-AppxPackage -ExternalLocation. Uninstall runs `unregister.ps1` (package) and, only if `HKCU\Software\Convert\Win11Trust` exists, one more UAC prompt to remove the certificate (`unregister.ps1 -CertOnly`).
- Real result on the user's Windows 11 build 26300: the entry is NOT at the root of the short menu. Windows lists it under "Applications extensions" in the short menu (user confirmed). So the top-level goal is not reached on this build. Other Windows 11 builds not checked. Windows 10 has no such menu.
- Not verified yet: the uninstall path (UAC to remove the certificate); upgrade over an existing package at the user's PC through the installer UI (not silent); multi-file selection launching one window; whether the second "Convert" under "Show more options" (classic HKCU verb plus the package entry) is acceptable; other Windows 11 builds.
- README.md and SECURITY.md were already updated for this.

**Open, in the user's hands or needing an OK:** QSV and AMF encoders (no such hardware here; NVENC tested on an RTX 3050); the v0.2.4 items above; D1-D7 of `docs\ROADMAP.md` (defaults applied, not re-read).
## Done

- Omega structure (`.claude\`: 8 Haiku agents, 7 skills, settings; `CLAUDE.md`; `docs\`).
- v0.1.0 core + CLI, window (v0.2.0 scope of the roadmap) and menu code (v0.3.0 scope) written together; versions in the roadmap are not tagged separately.

## Log

- 2026-11-18: environment: Python 3.13 present; ffmpeg and Inno Setup missing. 46 tests green; frozen smoke OK for image, doc, PDF.
- 2026-11-18: all work this session was done by Sonnet directly; no Haiku agent was invoked (agents created mid-session, not loaded). Next session they exist.
- 2026-11-18: v0.1.3 done by Sonnet directly: DOCX reader (links, content controls, pictures, lists, nested and merged tables, FR/DE/ES/IT heading names), ffmpeg warns on extra audio tracks and subtitles. 104 tests green (1 skipped). Version string unchanged (0.1.1); not built, not committed.
- 2026-11-18: v0.1.4 coded by Sonnet directly: PDF drawn page by page (no Qt page number, narrower side margins), DOCX writer (lists, tables, links, pictures), DOCX reader footnotes and nested lists, own ODT and RTF readers (odfpy and striprtf removed). 121 tests green. A pixel check caught white text in Windows dark mode; an ODT zip handle left open was caught by the temp cleanup.
- 2026-11-18: v0.1.5 coded by Sonnet directly: cancel checked between frames and pages (image, document), frame cap (500 frames / 400 million pixels) for animations, one line per failed file (selectable, wrapped), "Open log folder" button, "Cancelling..." message. 132 tests green. Real window check: 200-frame 60 MB GIF to WebP cancelled after 0.4 s, nothing left.
- 2026-11-18: v0.1.5 pushed and released (hash checked). v0.1.6 coded: "Audio track" (1-4) and "Keep subtitles" options, clear error for a missing track, picture-subtitle warning; new `tests/test_encoders.py` converts every audio id (12) and every video format for real and checks the codec. 145 tests green (run without `QT_QPA_PLATFORM=offscreen`, PDF text is empty under it). Not built, not committed.
- 2026-11-19: v0.1.6 pushed and released (hash checked). v0.1.7 coded: `tests/test_coverage_gaps.py` (every image input, palette/CMYK/grayscale, UTF-16/BOM text, PDF page naming/dpi/encrypted, a corrupt file per family, silent video, CLI exit codes), `tools/smoke_frozen.py` called by `build.ps1`, `.github/workflows/tests.yml` plus README badge. The smoke test found a real bug: NVENC refuses tiny videos and the conversion failed; now retried in software with a warning. H9 hashes not done (needs pip-tools download OK).
- 2026-11-19: v0.1.7 pushed and released (hash checked). The first CI run failed 2 tests: a real `unique_path` bug (dangling symlink followed on Windows, skipped on this PC for lack of a link privilege) and an encoding-dependent test. Both fixed locally and committed; the fix is not in the published v0.1.7, it goes in the next version. CI rerun needs a push.
- 2026-11-19: v0.1.8 built (fix for the dangling link in unique_path, version bump); 164 tests, frozen smoke OK. Pushed (`43b112a`) and released as v0.1.8 (asset hash checked); CI green on main.
- 2026-11-19: v0.1.8 (unique_path fix) and v0.1.9 to v0.1.13 released, each hash checked on GitHub. v0.1.9: installer pages. v0.1.10 never published (its ffmpeg last page is inside v0.1.11). v0.1.11: new window (tiles, automatic height, select styling, bottom row, version centred). v0.1.12: Advanced keeps the option names when switched off; progress bar resets on Clear. v0.1.13: daily update notice on the right. The real install, upgrade, uninstall round trip ran in the user's terminal for v0.1.8 to v0.1.9 only; later setups were not installed by the agent.
- 2026-11-19 lessons: a visual round needs the element list and an OK first (done each time); a Qt placeholder text stops the combo from selecting item 0 (found by a screenshot, now tested); the full test suite must pass before a commit and a build (v0.1.13 was committed once with one failing old test, caught by the run's own output and fixed); `gh release create` needs the full commit hash for `--target`; never type a hash from memory.
- 2026-11-19: v0.1.14 built and installed on the user's PC (silent, real HKCU): H9 done (hashes, fresh-venv install and 182 tests), update check hardened after a security-auditor audit, real NVENC test passed. Not pushed yet.
- 2026-11-19: copyright holder kept as TheCreator0169 (user's decision). The only open items are QSV/AMF encoders (no hardware here) and the Windows 11 top-level menu.
- 2026-11-20: v0.1.15 to v0.2.2 released, each hash checked on GitHub (full commit hash as target). v0.1.15-0.1.18: hardening, tile states, accessibility, compact installer. v0.2.0: HEIC with several images gives one file per image. v0.2.1: light theme and Theme choice (System/Dark/Light; right-click the version label, or Tab then Menu key). v0.2.2: legacy `.doc` input, text only (own reader on olefile 0.47). Each of 0.2.0 to 0.2.2 was installed over the previous one on the user's PC and tried before publishing. 488 tests. Details and what was not verified: `BUILD_HISTORY.md`.
- 2026-11-20 decision: the user stopped at v0.2.2 and asked for a cleanup release, v0.2.3 (in progress, not yet built). The Windows 11 top-level menu is deferred and would be v0.2.4: it needs a signing route (SignPath Foundation, a paid certificate of about 220-300 USD a year, or none), VS Build Tools and the Windows SDK, a native C++ DLL and a sparse MSIX, and a change to ROADMAP D4. The "Show more options" menu stays. Open items: QSV/AMF encoders (no hardware), Windows 11 top-level menu, real iPhone HEIC and non-Western `.doc` files untested, the lossy warning for `.doc` not seen in the frozen console.
- 2026-11-21: v0.1.14 to v0.2.3 are published on GitHub (the 2026-11-19 line "Not pushed yet" for v0.1.14 is out of date). This file's status line for v0.1.13 as latest was out of date too; corrected in Current work.
- 2026-11-21: v0.2.4 started: Windows 11 menu through a sparse MSIX and a native C++ IExplorerCommand DLL (details in Current work). Code written; not built, not published, not committed.
- 2026-11-21 decision: per-user trust does not work (see decisions.md); the certificate goes to LocalMachine\TrustedPeople with one UAC prompt.
- 2026-11-21 result: on the user's Windows 11 build 26300 the entry is under "Applications extensions" in the short menu, not at the root (user confirmed).
- 2026-11-25: v0.2.5 coded: Windows 11 quick-convert flyout (`Convert to <format>` from `formats.QUICK`, then `Open Convert...`) and `convert_win\quick.py` for `Convert.exe --quick`. Details in Current work. Not built, not published, not committed.
