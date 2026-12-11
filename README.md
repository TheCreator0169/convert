<p align="center"><img src="assets/logo.png" alt="Convert logo" width="128"></p>

# Convert for Windows

[![tests](https://github.com/TheCreator0169/convert/actions/workflows/tests.yml/badge.svg)](https://github.com/TheCreator0169/convert/actions/workflows/tests.yml)

Right-click files in Explorer, choose **Convert**, pick a format, done. On Windows 11 **Convert** is a submenu, like WinRAR's: one click converts, no window. Everything runs on your PC: your files are never uploaded,
no account, no analytics. Once a day Convert asks GitHub whether a newer version exists, and only when you click the update line, downloads that installer from this repository's releases, checks its signature and starts it (turn the check off with `"update_check": false` in `%APPDATA%\Convert\settings.json`).

<p align="center"><img src="assets/screenshot.png" alt="The Convert window with a PNG ready to become a JPEG" width="442"></p>

The result goes **next to the original** and nothing is overwritten. Convert many files at once, or drag them onto the window.

| Input type | Output formats |
|---|---|
| 🎵 Audio | MP3, M4A, WAV, AIFF, FLAC, ALAC, Opus, OGG, WMA, AC3, WavPack, MP2 |
| 🎬 Video | MP4 (H.264, HEVC, AV1, or compressed to 25 MB), MOV, WebM, MKV, GIF, any audio format, or its subtitles (SRT) |
| 🖼️ Images | JPEG, PNG, HEIC, AVIF, WebP, TIFF, GIF, BMP, PDF, ICO, JPEG XL (also reads SVG, ICO, PSD, TGA, JPEG 2000) |
| 📄 Documents | PDF, DOCX, ODT, RTF, TXT, HTML (from TXT, MD, HTML, RTF, DOC, DOCX, ODT) |
| 📕 PDF, EPUB, CBZ | PNG or JPEG (one per page), TXT, DOCX (text only); EPUB and CBZ also to PDF |
| 💬 Subtitles | SRT, WebVTT, ASS |
| 🧮 Data | CSV and JSON, both ways |

**Merge:** select several images, or several PDFs, and choose **PDF (all in one file)**. The pages follow the list order and the originals are always kept.

A HEIC with several images, converted to a single-image format, gives one file per image (`name_1.jpg`, `name_2.jpg`, ...).

## Quick convert (Windows 11)

Right-click one or more files, **Convert**, then **Convert to ...**. The file is converted at once, with no window, **next to the original**, and a Windows notification tells you when it is done (or what failed).

| You select | The submenu offers |
|---|---|
| 🖼️ Images | JPEG, PNG, WebP, PDF |
| 🎵 Audio | MP3, M4A, WAV, FLAC |
| 🎬 Video | MP4, WebM, GIF, MP3 |
| 📄 Documents | PDF, DOCX, TXT |
| 📕 PDF | PNG, JPEG, TXT (EPUB, CBZ: also PDF) |
| 💬 Subtitles | SRT, WebVTT |
| 🧮 CSV, JSON | JSON, CSV |

- When all selected files share a format (all `.png`), that format is left out of the list. A mixed selection (for example images and documents) only offers **Open Convert...**; audio plus video counts as audio.
- **Open Convert...** at the bottom opens the window, with every format and option above.
- On Windows 10, or under **Show more options** (Shift+F10) on Windows 11, **Convert** opens the window directly.

## Install

1. Download `Convert-Setup-vX.Y.Z.exe` from the [latest release](https://github.com/TheCreator0169/convert/releases/latest) and run it. It asks for **one administrator (UAC) prompt**: Convert is installed in `Program Files`, where only an administrator can change it. Updating from v0.2.11 or earlier removes the old copy and keeps your settings.
2. Windows 11: leave **Show Convert in the Windows 11 right-click menu** ticked. It registers a small signed package and adds its certificate to the Trusted People store. What is trusted and how to remove it: [SECURITY.md](SECURITY.md).
3. Right-click any file and choose **Convert**.

- Windows 11 puts **Convert** in the **Applications extensions** submenu first. To get it in the main menu: right-click a file, **Customize menu** (*Personnaliser le menu*) at the bottom, **App extensions** (*Extensions d'application*), switch **Convert** on. Seen on build 26300; the wording may differ.
- Unticked the option? **Convert** stays under **Show more options** and opens the window.
- Windows warns "protected your PC"? Click **More info**, then **Run anyway**. The installer is not signed.
- Audio and video need ffmpeg. When it is missing, the installer offers to install it with winget (you can untick it); by hand: `winget install Gyan.FFmpeg`. Everything else works without it.

Untested on other machines: keep your originals until you trust it.

## Window

Theme: right-click the version label at the bottom of the window and choose System, Dark or Light. With the keyboard, Tab to the label and press the Menu key.

## Uninstall

Windows Settings, Apps, Convert (an administrator prompt). It removes the program, the menu entries, the Windows 11 package and its certificate, and asks whether to keep your settings.

## Security

Everything runs locally; the only network calls are the optional daily update check the download you start by clicking the update line, and winget fetching ffmpeg if you leave that box ticked in the installer. The installer is not code-signed. It needs administrator rights to install into `Program Files`; Convert itself never runs as administrator. The optional Windows 11 menu step adds one self-signed certificate (`CN=TheCreator0169`) to the machine's Trusted People store; its private key is deleted when the release is built. Full list of what is installed, trusted and removed, and how to report a problem: [SECURITY.md](SECURITY.md).

## Known limits

- Legacy `.doc` (Word 97-2003) inputs keep the text only: no formatting, pictures, headers, footnotes or text boxes (headers, footnotes and text boxes are not read at all); tables become tab-separated lines, and an empty cell in the middle of a row is lost. Password-protected files are refused. A `.doc` name on HTML, WordML or plain text is refused ("not a Word document"); RTF, DOCX and ODT content under a `.doc` name is read as that format. Only files made by Word 365 were tested. ODT keeps headings, lists, tables, links and PNG, JPEG, GIF and BMP pictures; text frames and drawings are not read. RTF keeps paragraphs, bold and italic, links and tables; headings, lists and pictures are not read. Either one gives a warning and the original is kept.
- An animated GIF keeps every frame only for PDF, TIFF, GIF and WebP outputs.

Details: `docs\known-issues.md`.

## Develop

```
py -3.13 -m venv .venv-win
.venv-win\Scripts\python.exe -m pip install -r requirements.txt
.venv-win\Scripts\python.exe -m unittest discover -s tests -t .
```

Run the window with `.venv-win\Scripts\python.exe convert.pyw`; build with `powershell -File build.ps1 vX.Y.Z`.

## License

MIT, see `LICENSE`. ffmpeg is not bundled and keeps its own license.
Inspired by the macOS app [Convert](https://github.com/newtonstudios/convert) by newtonstudios; written from scratch.

## Support

If Convert is useful to you, you can buy me a coffee.

<a href="https://www.buymeacoffee.com/TheCreator0169"><img src="https://img.buymeacoffee.com/button-api/?text=Buy%20me%20a%20coffee&emoji=&slug=TheCreator0169&button_colour=FFDD00&font_colour=000000&font_family=Cookie&outline_colour=000000&coffee_colour=ffffff" /></a>
