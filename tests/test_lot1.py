"""v0.2.9: SVG/ICO/PSD/TGA/JP2 inputs, ICO output, EPUB/CBZ, subtitles, merge into one PDF. Real conversions."""
import io
import os
import struct
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import pymupdf
from PIL import Image
from PySide6.QtWidgets import QApplication

from convert_win import converter, process
from convert_win.formats import DEFAULTS, MERGE, outputs_for

FFMPEG = process.find_tool("ffmpeg")
SRT = "1\n00:00:00,000 --> 00:00:01,000\nDéjà vu à côté\n"


def setUpModule():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        p = mock.patch.object(converter, "send2trash")
        self.trash = p.start()
        self.addCleanup(p.stop)

    def to(self, src, fmt, trash=False, notes=None):
        return converter.convert_file(src, fmt, DEFAULTS, trash, notes=notes)

    def png(self, name, size=(40, 20), color="red"):
        p = self.dir / name
        Image.new("RGB", size, color).save(p)
        return p


class Pictures(Tmp):
    def test_svg_tga_jp2_ico_psd_open(self):
        (self.dir / "a.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="30" height="10">'
                                        '<rect width="30" height="10" fill="red" fill-opacity="0.5"/></svg>', "utf-8")
        Image.new("RGB", (30, 10), "red").save(self.dir / "b.tga")
        Image.new("RGB", (30, 10), "red").save(self.dir / "c.jp2")
        Image.new("RGBA", (32, 32), "red").save(self.dir / "d.ico")
        psd = b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 10, 30, 8, 3) + struct.pack(">III", 0, 0, 0)
        (self.dir / "e.psd").write_bytes(psd + struct.pack(">H", 0) + b"\xff" * 300 + b"\x00" * 600)
        for name, size in (("a.svg", (30, 10)), ("b.tga", (30, 10)), ("c.jp2", (30, 10)), ("d.ico", (32, 32)),
                           ("e.psd", (30, 10))):
            out = self.to(self.dir / name, "png")[0]
            with Image.open(out) as im:
                self.assertEqual(im.size, size, name)
                r, g, b = im.convert("RGB").getpixel((5, 5))
                self.assertGreater(r, 200, name)
                self.assertLess(b, 60, name)
        with Image.open(self.dir / "a.png") as im:  # half transparent stays half transparent, and stays red
            r, g, b, a = im.getpixel((5, 5))
            self.assertTrue(120 <= a <= 135 and r > 240, (r, a))

    def test_ico_is_square_with_the_sizes_the_picture_can_fill(self):
        out = self.to(self.png("a.png", (100, 60)), "ico")[0]
        with Image.open(out) as im:
            self.assertEqual(sorted(im.info["sizes"]), [(16, 16), (32, 32), (48, 48), (64, 64)])

    def test_a_huge_svg_is_refused_before_it_is_drawn(self):
        (self.dir / "big.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100000" height="100000"/>')
        with self.assertRaisesRegex(RuntimeError, "too large"):
            self.to(self.dir / "big.svg", "png")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["big.svg"])


class Books(Tmp):
    def cbz(self):
        page = io.BytesIO()
        Image.new("RGB", (60, 80), "red").save(page, "PNG")
        p = self.dir / "comic.cbz"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("1.png", page.getvalue())
            z.writestr("2.png", page.getvalue())
        return p

    def test_cbz_to_pdf(self):
        out = self.to(self.cbz(), "pdf")[0]
        with pymupdf.open(out) as d:
            self.assertEqual(d.page_count, 2)

    def test_epub_to_text_and_pdf(self):
        p = self.dir / "book.epub"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("mimetype", "application/epub+zip")
            z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:'
                       'opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf" media-type="application/'
                       'oebps-package+xml"/></rootfiles></container>')
            z.writestr("c.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
                       '<manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest>'
                       '<spine><itemref idref="a"/></spine></package>')
            z.writestr("a.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Chapitre un</p></body></html>')
        self.assertIn("Chapitre un", self.to(p, "txt")[0].read_text("utf-8"))
        with pymupdf.open(self.to(p, "pdf")[0]) as d:
            self.assertGreaterEqual(d.page_count, 1)

    def test_a_pdf_is_not_offered_pdf(self):
        self.assertNotIn("pdf", [f.id for f in outputs_for(["a.pdf"])])
        self.assertIn("pdf", [f.id for f in outputs_for(["a.epub"])])


@unittest.skipUnless(FFMPEG, "ffmpeg not found")
class Subtitles(Tmp):
    def test_srt_to_vtt_and_back_keeps_accents_in_cp1252_and_utf8(self):
        for name, enc in (("u.srt", "utf-8"), ("w.srt", "cp1252")):
            (self.dir / name).write_bytes(SRT.encode(enc))
            vtt = self.to(self.dir / name, "vtt")[0]
            self.assertIn("Déjà vu à côté", vtt.read_text("utf-8"))
        self.assertIn("Déjà", self.to(self.dir / "u.vtt", "srt")[0].read_text("utf-8"))

    def test_ass_to_srt_warns_and_keeps_the_original(self):
        (self.dir / "a.srt").write_text(SRT, "utf-8")
        ass = self.to(self.dir / "a.srt", "ass")[0]
        notes = []
        self.to(ass, "srt", trash=True, notes=notes)
        self.assertTrue(any("styling" in n for n in notes), notes)
        self.trash.assert_not_called()

    def test_subtitles_out_of_a_video_never_trash_the_video(self):
        (self.dir / "s.srt").write_text(SRT, "utf-8")
        mkv = self.dir / "v.mkv"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1", "-i", str(self.dir / "s.srt"),
                        "-c:v", "mpeg4", "-c:s", "srt", str(mkv)], check=True)
        out = self.to(mkv, "srt", trash=True)[0]
        self.assertIn("Déjà", out.read_text("utf-8"))
        self.trash.assert_not_called()
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1", "-c:v", "mpeg4",
                        str(self.dir / "n.mp4")], check=True)
        with self.assertRaisesRegex(RuntimeError, "no subtitle"):
            self.to(self.dir / "n.mp4", "srt")


class Merge(Tmp):
    def test_pictures_and_pdfs_become_one_file_in_order(self):
        a, b = self.png("a.png"), self.png("b.png", (20, 40), "blue")
        out = converter.merge_files([a, b], DEFAULTS)[0]
        self.assertEqual(out.name, "a merged.pdf")
        with pymupdf.open(out) as d:
            self.assertEqual([p.rect.width > p.rect.height for p in d], [True, False])
        again = converter.merge_files([out, out], DEFAULTS)[0]
        with pymupdf.open(again) as d:
            self.assertEqual(d.page_count, 4)
        self.trash.assert_not_called()

    def test_the_entry_shows_only_for_several_pictures_or_pdfs(self):
        for files, there in ((["a.png"], False), (["a.png", "b.jpg"], True), (["a.pdf", "b.pdf"], True),
                             (["a.pdf", "b.epub"], False), (["a.txt", "b.txt"], False)):
            self.assertEqual(MERGE in outputs_for(files), there, files)

    def test_a_bad_file_or_a_cancel_leaves_nothing(self):
        a = self.png("a.png")
        (self.dir / "bad.png").write_bytes(b"nope")
        with self.assertRaises(Exception):
            converter.merge_files([a, self.dir / "bad.png"], DEFAULTS)
        stop = threading.Event()
        stop.set()
        with self.assertRaises(process.Cancelled):
            converter.merge_files([a, a], DEFAULTS, stop)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.png", "bad.png"])

    def test_the_window_merges(self):
        from convert_win import ui
        with mock.patch.dict(os.environ, {"APPDATA": str(self.dir), "LOCALAPPDATA": str(self.dir)}):
            win = ui.Window()
            win.add_files([str(self.png("a.png")), str(self.png("b.png"))])
            win.fmt.setCurrentIndex(win.fmt.findData(MERGE.id))
            self.assertFalse(win.adv.isHidden())  # the picture options apply
            win.trash.setChecked(True)
            win._start()
            while win.worker:
                QApplication.processEvents()
        self.assertTrue((self.dir / "a merged.pdf").is_file(), win.msg.text())
        self.assertTrue((self.dir / "a.png").is_file())


class Installer(unittest.TestCase):
    def test_the_excludes_cannot_reach_inside_the_app_folders(self):
        iss = (Path(__file__).resolve().parent.parent / "installer" / "convert.iss").read_text("utf-8-sig")
        line = next(ln for ln in iss.splitlines() if ln.startswith('Source: "..\\dist\\Convert\\*"'))
        for pattern in line.split('Excludes: "')[1].split('"')[0].split(","):
            self.assertTrue(pattern.startswith("\\"), f"{pattern} also matches _internal\\...")


if __name__ == "__main__":
    unittest.main()
