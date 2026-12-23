"""v0.2.14: media and picture conversions that failed or silently lost something."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from convert_win import ffmpeg_conv
from convert_win.converter import convert_file
from convert_win.formats import OUTPUTS
from convert_win.process import find_tool, run
from convert_win.settings import DEFAULTS

FFMPEG = find_tool("ffmpeg")


def ff(*args):
    rc, _, err = run([FFMPEG, "-y", "-v", "error", *map(str, args)])
    assert rc == 0, err


def info(path):
    return run([FFMPEG, "-hide_banner", "-i", str(path)])[2]


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.opts = {k: dict(v) for k, v in DEFAULTS.items()}
        self.opts["video"]["hw"] = False
        p = mock.patch("convert_win.converter.send2trash")
        self.trash = p.start()
        self.addCleanup(p.stop)
        self.notes = []

    def conv(self, src, fmt):
        self.notes.clear()
        return convert_file(src, fmt, self.opts, trash_original=True, notes=self.notes)[0]

    def size(self, path):
        return tuple(map(int, re.search(r"Video:.*?, (\d+)x(\d+)", info(path)).groups()))


class Video(Base):
    def video(self, name, size, *extra):
        out = self.dir / name
        codec = ["-c:v", "libvpx-vp9"] if out.suffix == ".webm" else ["-c:v", "libx264"]
        ff("-f", "lavfi", "-i", f"testsrc=s={size}:d=0.5", *extra, *codec, "-pix_fmt", "yuv420p", out)
        return out

    def test_odd_sizes_become_even(self):
        src = self.video("odd.webm", "321x241")
        for height in (0, 720):
            self.opts["video"]["height"] = height
            for fmt in ("mp4", "mkv", "mp4-hevc"):
                self.assertEqual(self.size(self.conv(src, fmt)), (320, 240), (fmt, height))

    def test_odd_width_to_prores(self):
        w, h = self.size(self.conv(self.video("odd.webm", "321x241"), "mov"))
        self.assertEqual((w, h), (320, 241))  # ProRes only needs the width

    def test_mov_text_to_mkv(self):
        srt = self.dir / "s.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:00,400\nbonjour\n", encoding="utf-8")
        src = self.dir / "v.mp4"
        ff("-f", "lavfi", "-i", "testsrc=s=160x120:d=0.5", "-i", srt, "-i", srt, "-map", "0", "-map", "1", "-map", "2",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:s", "mov_text", src)
        self.opts["video"]["subtitles"] = True
        self.assertEqual(re.findall(r"Subtitle: (\w+)", info(self.conv(src, "mkv"))), ["subrip", "subrip"])

    def test_mixed_subtitle_codecs_are_set_per_stream(self):
        fmt = OUTPUTS["video"]["mkv"]
        args = ffmpeg_conv.build_args("ffmpeg", Path("a.mp4"), Path("a.mkv"), "video", fmt,
                                      {**DEFAULTS["video"], "subtitles": True}, subs=["mov_text", "hdmv_pgs_subtitle"])
        self.assertEqual((args[args.index("-c:s:0") + 1], args[args.index("-c:s:1") + 1]), ("srt", "copy"))

    def test_hdr_is_a_warning(self):
        for trc in ("smpte2084", "arib-std-b67"):
            src = self.video(f"{trc}.mp4", "160x120", "-vf", f"setparams=color_trc={trc}")
            for fmt in ("mp4", "mp4-25mb", "gif"):
                self.conv(src, fmt)
                self.assertIn("HDR video: colours may look different", self.notes[0], (trc, fmt))
            self.trash.assert_not_called()

    def test_tiny_video_fits(self):
        src = self.dir / "one.mp4"
        ff("-f", "lavfi", "-i", "testsrc=s=160x120", "-frames:v", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", src)
        out = self.conv(src, "mp4-25mb")
        self.assertIn("Video: h264", info(out))
        self.assertLess(out.stat().st_size, ffmpeg_conv.FIT_BYTES)


class Sound(Base):
    def sound(self, name, hz=48000, layout="stereo", *codec):
        out = self.dir / name
        ff("-f", "lavfi", "-i", f"anoisesrc=r={hz}:d=0.5", "-af", f"aformat=channel_layouts={layout}", *codec, out)
        return out

    def assert_audio(self, src, fmt, codec, hz, layout, **opts):
        self.opts["audio"].update({**DEFAULTS["audio"], **opts})
        out = self.conv(src, fmt)
        self.assertRegex(info(out), rf"Audio: {codec}.*?, {hz} Hz, {re.escape(layout)}", (src.name, fmt, opts))

    def test_side_layout_to_opus(self):
        self.assert_audio(self.sound("a.ac3", 48000, "5.1(side)"), "opus", "opus", 48000, "5.1")
        src = self.dir / "v.mkv"
        ff("-f", "lavfi", "-i", "testsrc=s=160x120:d=0.5", "-i", self.dir / "a.ac3", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "copy", src)
        self.assertRegex(info(self.conv(src, "webm")), r"Audio: opus.*?, 48000 Hz, 5\.1")

    def test_rates_an_encoder_refuses(self):
        src = self.sound("a.wav", 44100)
        self.assert_audio(src, "opus", "opus", 48000, "stereo", sample_rate=44100)
        self.assert_audio(src, "ac3", "ac3", 32000, "stereo", sample_rate=22050)
        high = self.sound("h.wav", 96000)
        for fmt, codec in (("mp3", "mp3"), ("ogg", "vorbis"), ("wma", "wmav2")):
            self.assert_audio(high, fmt, codec, 48000, "stereo")

    def test_mp2_bitrate_at_a_low_rate(self):
        self.assert_audio(self.sound("a.wav"), "mp2", "mp2", 22050, "stereo", sample_rate=22050)
        self.assert_audio(self.sound("b.wav", 8000, "mono"), "mp2", "mp2", 16000, "mono", bitrate=512)
        self.assert_audio(self.sound("c.wav"), "mp2", "mp2", 48000, "stereo", bitrate=500)

    def test_vorbis_bitrate_limits(self):
        for hz, layout, br in ((8000, "mono", 512), (22050, "mono", 192), (48000, "stereo", 32), (48000, "stereo", 512),
                               (48000, "5.1", 32), (48000, "7.1", 512)):
            self.assert_audio(self.sound(f"{hz}{layout}{br}.wav", hz, layout), "ogg", "vorbis", hz, layout, bitrate=br)

    def test_accepted_vorbis_bitrate_is_left_alone(self):
        args = ffmpeg_conv.build_args("ffmpeg", Path("a.wav"), Path("a.ogg"), "audio", OUTPUTS["audio"]["ogg"],
                                      {**DEFAULTS["audio"], "bitrate": 48}, source=(48000, 2))
        self.assertEqual(args[args.index("-b:a") + 1], "48k")

    def test_opus_mono_bitrate(self):
        self.assert_audio(self.sound("a.wav", 48000, "mono"), "opus", "opus", 48000, "mono", bitrate=512)


class Pictures(Base):
    def test_mpo_keeps_the_first_picture(self):
        src = self.dir / "p.jpg"
        Image.new("RGB", (32, 32), "red").save(src, "MPO", save_all=True,
                                               append_images=[Image.new("RGB", (32, 32), "blue")])
        for fmt in ("webp", "gif", "tiff", "pdf", "png"):
            out = self.conv(src, fmt)
            self.assertEqual(self.notes, ["p.jpg: only the first frame of 2 was converted", "p.jpg: original kept"], fmt)
            if fmt == "pdf":
                import pymupdf

                with pymupdf.open(out) as doc:
                    self.assertEqual(doc.page_count, 1)
            else:
                with Image.open(out) as im:
                    self.assertEqual(getattr(im, "n_frames", 1), 1, fmt)
                    self.assertGreater(im.convert("RGB").getpixel((16, 16))[0], 200, fmt)
        self.trash.assert_not_called()

    def test_transparent_colour_is_flattened_on_white(self):
        for mode, colour, seen in (("RGB", (255, 0, 0), (0, 128, 0)), ("L", 0, 128)):
            im = Image.new(mode, (32, 32), colour)
            im.paste(seen, (16, 0, 32, 32))
            src = self.dir / f"{mode}.png"
            im.save(src, transparency=colour)
            for max_size in (0, 16):
                self.opts["image"]["max_size"] = max_size
                for fmt in ("jpg", "bmp"):
                    with Image.open(self.conv(src, fmt)) as out:
                        self.assertGreater(min(out.convert("RGB").getpixel((2, 2))), 245, (mode, fmt, max_size))


if __name__ == "__main__":
    unittest.main()
