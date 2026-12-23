# Update futures - Opus 5.6

Written 2026-12-23 after a full review of v0.2.12 (commit `fad0bb3`). Items 1 to 13 (v0.2.13) and 14 to 25 (v0.2.14) are published; the rest is a plan.

**How it was reviewed.** Four Sonnet agents (documents, media, window, installer and security) and one Haiku agent
(tests, docs). Opus re-checked the most serious findings.
Status: **[V]** Opus reproduced it or confirmed it in the code. **[A]** an agent reproduced it. **[R]** only read in the code.

**Health.** 609 tests pass, 11 skipped. No serious security problem found, no unused package.
The weak point: **a conversion can lose something and say nothing.** If "move originals to the Recycle Bin" is on (it is off
by default), the original is then binned too. The code keeps the original only when a warning is raised, and these cases raise none.

## v0.2.13: nothing lost in silence

| # | Problem | Where | Smallest fix | Status |
|---|---|---|---|---|
| 1 | A half-downloaded MP4 or FLAC converts to a shorter file, no warning | `ffmpeg_conv.convert` | ffmpeg wrote errors but returned 0: warn | V (MP4), A (FLAC) |
| 2 | Video to MP3 (picture lost), video to GIF (sound lost), "Keep audio" off, second video stream, cover art: no warning | `ffmpeg_conv.convert` | Keep the original, with a note (decision A) | V (MP3, GIF), A (rest) |
| 3 | A 16-bit grey PNG becomes a **fully white** JPG or WebP | `image_conv._prep` | Scale to 8-bit first | V (JPG), A (WebP) |
| 4 | DOCX: table rows inside content controls vanish; also moved text, equations, symbols | `doc_conv` | Unwrap the containers, warn for the rest | V (rows), A (rest) |
| 5 | ODT without content gives a blank file; deleted tracked text **comes back** in the output | `doc_conv` | Refuse; skip `tracked-changes` | V (blank), A (deleted text) |
| 6 | HTML in another alphabet, UTF-16 without BOM, one bad byte in UTF-8: garbled text | `doc_conv` text reader | Read the page's charset, refuse NULs, warn on fallback | V (HTML), A (rest) |
| 7 | Damaged PDF or CBZ: missing lines or blank pages, no warning. A cut PDF with whole pages missing was already caught | `pdf_conv` | Warn when MuPDF reports a repair or an error | A |
| 8 | DOCX to RTF drops pictures, HTML to PDF drops local images, no warning | `doc_conv` | Warn | A |
| 9 | Files sent from Explorer are lost when the open window is busy for about 2 s | `ui._forward` | Success only when the bytes really left; retry until a deadline | V (code), A (run) |
| 10 | Pick PNG, add one more picture: the format silently goes back to the last saved one, and the quality resets | `ui.add_files` | Keep the current choice | V (code), A (run) |
| 11 | OPUS/OGG to MP3 loses title and artist | `ffmpeg_conv.build_args` | Copy the tags from the audio stream | V |
| 12 | CMYK JPG (print files) to PNG or GIF fails | `image_conv._prep` | Convert to RGB through the colour profile | V (PNG), A (GIF) |
| 13 | Project notes are wrong: `known-issues.md`, `ROADMAP*.md`, `BUILD_HISTORY.md` say published versions are not; `update-check-plan.md` is finished | `docs/` | Correct them (`update-check-plan.md` stays: `decisions.md` and `BUILD_HISTORY.md` point to it) | V (known-issues, ROADMAP-next), R (rest) |

Every fix gets one test that fails without it.

## v0.2.14: files that fail or look wrong

| # | Problem | Status |
|---|---|---|
| 14 | Odd-sized video (321x241) fails with the software encoder | A |
| 15 | MP4 with subtitles to MKV fails when "Keep subtitles" is on | A |
| 16 | Some sound settings fail: 5.1(side) to OPUS, OPUS at 44.1 kHz, MP2 and OGG at low sample rates | A |
| 17 | Phone or camera MPO photo to WebP becomes a 2-frame animation | A |
| 18 | HDR video to MP4: no warning, colours probably washed out | A (no warning), R (colours) |
| 19 | A picture wider than the page is cropped in the PDF | A |
| 20 | CSV: `Nom, prénom;Age` is split at the comma, not the semicolon | V |
| 21 | Tiny crafted ODT, CSV or JSON uses a lot of memory: add limits | A |
| 22 | TXT with a page-break character to DOCX fails; nested ODT table written twice | A |
| 23 | 60 failed files make a window taller than the screen | A |
| 24 | Retry after a failure converts the good files again (decision B) | A |
| 25 | Small ones: 1-frame video to "MP4 25 MB" fails; transparent RGB PNG to JPG shows the hidden colour; "PDF (all in one file)" is not remembered; relaunch hides "Open folder"; `--cli` with no file exits 0 | A |

## v0.2.15: installer, access, CI

Coded 2026-12-23, not published. Item 31: the 2,000-file limit stays (see `known-issues.md`). Item 29 also covers the buttons, the checkbox and the Advanced box.

| # | Problem | Status |
|---|---|---|
| 26 | Old per-user install: if a file is in use, leftovers stay for good | A |
| 27 | The downloaded update (about 110 MB) is not deleted after the update | R |
| 28 | CI never builds the Explorer menu DLL, so a break there is not seen | R |
| 29 | Keyboard focus is invisible on the format list and drop box; white on blue is 3.2:1 in dark theme (visual: list first, wait for OK) | A |
| 30 | Second window possible when one Convert runs as administrator | R |
| 31 | Certificate stays if the Windows 11 menu is unticked on upgrade; files after the 2,000th are dropped; two wrong sentences in `SECURITY.md` and `make_msix.ps1`; CI actions pinned by tag | R |

## Later (only if asked)

- Conversions in a separate process, so the window never stalls (large job).
- CSV written with semicolons for French Excel (proposed earlier, not answered).
- QSV and AMF encoders: needs a PC that has them.
- Splitting `ui.py` (1,070 lines): works today, no user benefit. Not planned.

## Decisions for the user (both answered yes, 2026-12-23)

- **A (blocks item 2).** Recycle Bin on, video to MP3 or GIF: keep the original video? Advice: yes, with a neutral note, not a red one.
- **B (blocks item 24).** Convert pressed again after a partial failure: redo only the failed files? Advice: yes, if format and options did not change.

## How the work is done (low usage)

1. Sonnet builders write the code, one per group of files, never two on the same file:
   media and images (1, 2, 3, 11, 12), documents (4 to 8), window (9, 10). Haiku corrects the notes (13).
2. Opus writes the briefs, reads each diff, and re-runs its own checks. No agent report is accepted without that.
3. One full test run at the end, from source, then the frozen build and its smoke test.
4. Commit, build, push, tag and release: each only on the user's word.

## Not checked in this review

The frozen exe, a real elevated install or uninstall, the real Explorer menu, real toasts, screen readers, display scaling,
AMD and Intel encoders, and real Word, LibreOffice, iPhone or camera files (all test files were made by script).
