"""v0.2.12 lot 2: PDF to DOCX, video under a size limit, CSV and JSON, JPEG XL. Real conversions."""
import csv
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import docx
import pymupdf
from PIL import Image
from PySide6.QtWidgets import QApplication

from convert_win import converter, ffmpeg_conv, process
from convert_win.formats import DEFAULTS, option_key, outputs_for

FFMPEG = process.find_tool("ffmpeg")
JXL = bool(FFMPEG) and "libjxl" in subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True,
                                                  text=True, timeout=60).stdout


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

    def to(self, src, fmt, notes=None):
        return converter.convert_file(src, fmt, DEFAULTS, True, notes=notes)

    def write(self, name, text, encoding="utf-8"):
        p = self.dir / name
        p.write_bytes(text.encode(encoding))
        return p


class PdfToDocx(Tmp):
    def pdf(self, *pages):
        doc = pymupdf.open()
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        doc.save(self.dir / "in.pdf")
        doc.close()
        return self.dir / "in.pdf"

    def test_text_goes_in_and_the_pdf_is_kept(self):
        notes = []
        out = self.to(self.pdf("first page", "second page"), "docx", notes)[0]
        self.assertEqual([p.text for p in docx.Document(str(out)).paragraphs if p.text], ["first page", "second page"])
        self.assertIn("text only", notes[0])
        self.trash.assert_not_called()

    def test_a_pdf_without_text_writes_nothing(self):
        src = self.pdf("")
        with self.assertRaisesRegex(RuntimeError, "no text"):
            self.to(src, "docx")
        self.assertEqual(list(self.dir.iterdir()), [src])


class Tables(Tmp):
    def test_french_csv_to_json_keeps_every_value_as_written(self):
        src = self.write("a.csv", "nom;code;note\r\nÉlodie;007;1,50\r\nBob;;\r\n", "cp1252")
        out = self.to(src, "json")[0]
        self.assertEqual(json.loads(out.read_text("utf-8")),
                         [{"nom": "Élodie", "code": "007", "note": "1,50"}, {"nom": "Bob", "code": "", "note": ""}])
        self.trash.assert_called_once()

    def test_json_to_csv(self):
        src = self.write("a.json", '[{"a": 1.10, "b": "x,y"}, {"c": null, "a": true}]')
        out = self.to(src, "csv")[0]
        with open(out, encoding="utf-8-sig", newline="") as f:
            self.assertEqual(list(csv.reader(f)), [["a", "b", "c"], ["1.10", "x,y", ""], ["true", "", ""]])

    def test_nested_values_and_repeated_headers_keep_the_original(self):
        for name, text, fmt in (("n.json", '[{"a": {"b": 1}}]', "csv"), ("d.csv", "a,a\n1,2\n", "json")):
            notes = []
            out = self.to(self.write(name, text), fmt, notes)[0]
            self.assertTrue(notes, name)
            self.assertTrue(out.stat().st_size)
        self.trash.assert_not_called()

    def test_data_that_would_be_lost_is_refused(self):
        bad = (("a.csv", "a,b\n1,2,3\n", "json"), ("b.csv", "a,b\n", "json"), ("c.csv", "", "json"),
               ("d.json", '{"a": 1}', "csv"), ("e.json", "[1, 2]", "csv"), ("f.json", '[{"a": 1, "a": 2}]', "csv"),
               ("g.json", "[]", "csv"), ("h.json", "not json", "csv"))
        for name, text, fmt in bad:
            with self.subTest(name):
                src = self.write(name, text)
                with self.assertRaises((RuntimeError, ValueError)):
                    self.to(src, fmt)
                self.assertEqual(list(self.dir.iterdir()), [src])
                src.unlink()

    def test_its_own_format_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "already"):
            self.to(self.write("a.csv", "a\n1\n"), "csv")

    def test_offered_formats(self):
        self.assertEqual([f.id for f in outputs_for(["a.csv"])], ["json"])
        self.assertEqual([f.id for f in outputs_for(["a.json"])], ["csv"])


class Fit(Tmp):
    def test_its_own_options_without_quality_or_hardware(self):
        self.assertEqual(option_key("video", "mp4-25mb"), "fit")
        self.assertEqual(set(DEFAULTS["fit"]), {"height", "fps", "keep_audio", "audio_track"})

    def test_bitrate_from_the_length(self):
        self.assertEqual(ffmpeg_conv.fit_bitrate(100, 96), 1764)  # 25 MB * 0.93 over 100 s, less the audio
        with self.assertRaisesRegex(RuntimeError, "too long"):
            ffmpeg_conv.fit_bitrate(3600, 96)

    @unittest.skipUnless(FFMPEG, "ffmpeg not found")
    def test_the_result_is_under_the_limit_and_the_video_is_kept(self):
        src = self.dir / "v.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=4", "-f", "lavfi", "-i",
                        "sine=d=4", "-shortest", "-pix_fmt", "yuv420p", str(src)], check=True, timeout=120)
        notes = []
        with mock.patch.object(ffmpeg_conv, "FIT_BYTES", 200_000):
            out = self.to(src, "mp4-25mb", notes)[0]
            self.assertLessEqual(out.stat().st_size, 200_000)
        self.assertEqual(out.suffix, ".mp4")
        self.assertIn("kept", " ".join(notes))
        self.trash.assert_not_called()


@unittest.skipUnless(JXL, "ffmpeg without libjxl")
class JpegXl(Tmp):
    def test_png_to_jxl_and_back(self):
        folder = self.dir / "100% sûr"
        folder.mkdir()
        src = folder / "a.png"
        Image.new("RGBA", (40, 20), (255, 0, 0, 128)).save(src)
        jxl = self.to(src, "jxl")[0]
        self.assertEqual(jxl.suffix, ".jxl")
        back = self.to(jxl, "png")[0]
        with Image.open(back) as im:
            self.assertEqual((im.size, im.mode), ((40, 20), "RGBA"))

    def test_broken_file(self):
        with self.assertRaises(RuntimeError):
            self.to(self.write("x.jxl", "not a picture"), "png")


if __name__ == "__main__":
    unittest.main()
