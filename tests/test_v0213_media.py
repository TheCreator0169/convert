"""v0.2.13: content lost without a warning, so the original stays out of the Recycle Bin."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageCms

from convert_win import image_conv
from convert_win.converter import convert_file, merge_files
from convert_win.process import find_tool, run
from convert_win.settings import DEFAULTS

FFMPEG = find_tool("ffmpeg")
CMYK_PROFILE = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/spool/drivers/color/RSWOP.icm"


def ff(*args):
    rc, _, err = run([FFMPEG, "-y", "-v", "error", *map(str, args)])
    assert rc == 0, err


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.opts = {k: dict(v) for k, v in DEFAULTS.items()}
        p = mock.patch("convert_win.converter.send2trash")
        self.trash = p.start()
        self.addCleanup(p.stop)
        self.notes = []

    def conv(self, src, fmt, trash=True):
        self.notes.clear()
        return convert_file(src, fmt, self.opts, trash_original=trash, notes=self.notes)[0]


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class Media(Base):
    def video(self, name="v.mp4", sound=True, *extra):
        out = self.dir / name
        ff("-f", "lavfi", "-i", "testsrc=s=160x120:d=2", *(["-f", "lavfi", "-i", "sine=d=2"] if sound else []), *extra,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", out)
        return out

    def assert_neutral(self, src, fmt, text):
        self.conv(src, fmt)
        self.assertEqual(self.notes, [f"{src.name}: original kept ({text})"])
        self.conv(src, fmt, trash=False)
        self.assertEqual(self.notes, [])
        self.trash.assert_not_called()

    def test_cut_files_are_reported_and_kept(self):
        flac = self.dir / "a.flac"
        ff("-f", "lavfi", "-i", "sine=d=5", flac)
        for src, fmt in ((self.video(), "mkv"), (flac, "mp3")):
            src.write_bytes(src.read_bytes()[: src.stat().st_size // 2])
            self.conv(src, fmt)
            self.assertIn("ffmpeg reported errors", " ".join(self.notes), src.name)
        self.trash.assert_not_called()

    def test_healthy_software_encoders_give_no_warning(self):
        self.opts["video"]["hw"] = False
        src = self.video()
        for fmt in ("mp4-hevc", "mp4-av1", "webm"):
            self.conv(src, fmt)
            self.assertEqual(self.notes, [], fmt)

    def test_video_to_sound(self):
        self.assert_neutral(self.video(), "mp3", "only the sound was converted")

    def test_video_with_sound_to_gif(self):
        self.assert_neutral(self.video(), "gif", "the sound was left out")

    def test_keep_audio_off(self):
        self.opts["video"]["keep_audio"] = False
        self.assert_neutral(self.video(), "mkv", "the sound was left out")

    def test_silent_video_to_gif(self):
        self.assert_neutral(self.video(sound=False), "gif", "a GIF has less quality")

    def test_cover_art(self):
        cover, song = self.dir / "c.png", self.dir / "s.mp3"
        ff("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", cover)
        ff("-f", "lavfi", "-i", "sine=d=1", "-i", cover, "-map", "0", "-map", "1", "-c:v", "copy",
           "-disposition:v", "attached_pic", song)
        self.assert_neutral(song, "wav", "the cover picture was left out")

    def test_second_video_track_is_a_plain_warning(self):
        src = self.dir / "two.mkv"
        ff("-f", "lavfi", "-i", "testsrc=s=160x120:d=1", "-f", "lavfi", "-i", "testsrc2=s=160x120:d=1", "-map", "0",
           "-map", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
        for fmt in ("mp4", "gif"):
            self.conv(src, fmt)
            self.assertEqual(self.notes, [f"two.mkv: 2 video tracks, only the first was kept", "two.mkv: original kept"])
        self.trash.assert_not_called()

    def test_neutral_note_joins_a_real_warning(self):
        src = self.dir / "two.mkv"
        ff("-f", "lavfi", "-i", "testsrc=s=160x120:d=1", "-f", "lavfi", "-i", "sine=d=1", "-f", "lavfi", "-i", "sine=f=880:d=1",
           "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src)
        self.conv(src, "mp3")
        self.assertEqual(self.notes, ["two.mkv: 2 audio tracks, only the first was kept; only the sound was converted",
                                      "two.mkv: original kept"])

    def test_opus_and_ogg_tags_are_carried(self):
        for name, fmt in (("t.opus", "mp3"), ("t.ogg", "flac")):
            src = self.dir / name
            ff("-f", "lavfi", "-i", "sine=d=1", "-metadata", "title=Titre", "-metadata", "artist=Moi", src)
            _, _, info = run([FFMPEG, "-hide_banner", "-i", str(self.conv(src, fmt, trash=False))])
            self.assertIn("Titre", info, name)
            self.assertIn("Moi", info, name)


class Images(Base):
    def grey16(self):
        im = Image.new("I;16", (256, 16))
        im.putdata([x * 257 for _ in range(16) for x in range(256)])
        src = self.dir / "g.png"
        im.save(src)
        return src

    def assert_mid_grey(self, im):
        im = im.convert("L")
        for x in (64, 128, 192):
            self.assertAlmostEqual(im.getpixel((x, 8)), x, delta=6)

    def test_16_bit_grey_to_8_bit_targets(self):
        src = self.grey16()
        for fmt in ("jpg", "webp", "avif", "gif", "bmp", "ico"):
            with image_conv._open(self.conv(src, fmt, trash=False)) as out:
                if fmt == "ico":
                    out = out.convert("L").crop((0, 120, 256, 136))  # the picture is centred on a square
                self.assert_mid_grey(out)
        self.assertEqual(self.notes, [])

    def test_big_endian_16_bit_to_heic(self):
        src = self.dir / "b.tif"
        Image.new("I;16B", (16, 16), 32896).save(src)
        with image_conv._open(self.conv(src, "heic", trash=False)) as out:
            self.assertAlmostEqual(out.convert("I").getpixel((8, 8)), 32896, delta=600)

    def test_dark_16_bit_stays_dark(self):
        src = self.dir / "dark.png"
        Image.new("I;16", (16, 16), 200).save(src)
        for fmt in ("bmp", "jpg"):
            with Image.open(self.conv(src, fmt, trash=False)) as out:
                self.assertLess(out.convert("L").getpixel((8, 8)), 4, fmt)

    def test_16_bit_grey_in_pdf_and_merge(self):
        import pymupdf

        src = self.grey16()
        for pdf in (self.conv(src, "pdf", trash=False), merge_files([src, src], self.opts)[0]):
            with pymupdf.open(pdf) as doc:
                pix = doc[0].get_pixmap()
                self.assertAlmostEqual(pix.pixel(pix.width // 2, pix.height // 2)[0], 128, delta=8)

    def test_16_bits_are_kept_in_png_and_tiff(self):
        src = self.grey16()
        for fmt in ("png", "tiff"):
            with Image.open(self.conv(src, fmt, trash=False)) as out:
                self.assertEqual(out.getpixel((128, 8)), 128 * 257, fmt)

    def cmyk(self, icc):
        src = self.dir / "c.jpg"
        Image.new("CMYK", (16, 16), (200, 30, 120, 20)).save(src, quality=100, icc_profile=icc)
        with Image.open(src) as im:
            return src, im.convert("RGB").getpixel((8, 8)), im.copy()

    def assert_rgb(self, src, fmt, expected):
        with Image.open(self.conv(src, fmt, trash=False)) as out:
            self.assertNotIn("icc_profile", out.info, fmt)
            for got, want in zip(out.convert("RGB").getpixel((8, 8)), expected):
                self.assertAlmostEqual(got, want, delta=6, msg=fmt)

    @unittest.skipUnless(CMYK_PROFILE.is_file(), "no CMYK profile on this PC")
    def test_cmyk_goes_through_its_profile(self):
        src, naive, im = self.cmyk(CMYK_PROFILE.read_bytes())
        managed = ImageCms.profileToProfile(im, str(CMYK_PROFILE), ImageCms.createProfile("sRGB"),
                                            outputMode="RGB").getpixel((8, 8))
        self.assertGreater(max(abs(a - b) for a, b in zip(managed, naive)), 12)
        for fmt in ("png", "webp", "bmp", "jpg"):
            self.assert_rgb(src, fmt, managed)

    def test_broken_cmyk_profile_falls_back(self):
        src, naive, _ = self.cmyk(b"not a profile")
        for fmt in ("png", "jpg"):
            self.assert_rgb(src, fmt, naive)


if __name__ == "__main__":
    unittest.main()
