"""Audio and video through ffmpeg. build_args is pure so it can be tested without ffmpeg."""
import os
import re
from functools import lru_cache

from .process import find_tool, run

PROBE_TIMEOUT = 60  # seconds, for the quick ffmpeg calls only: a conversion itself has no limit
LOSSY = {"libmp3lame", "aac", "libopus", "libvorbis", "wmav2", "ac3", "mp2"}
CRF = {"h264": (18, 23, 28), "hevc": (20, 26, 32), "libvpx-vp9": (24, 31, 37), "av1": (25, 32, 40)}
HW = {"h264": ("h264_nvenc", "h264_qsv", "h264_amf"), "hevc": ("hevc_nvenc", "hevc_qsv", "hevc_amf")}
SOFT = {"h264": "libx264", "hevc": "libx265", "libvpx-vp9": "libvpx-vp9"}
SUB_CODEC = {"mp4": "mov_text", "mov": "mov_text", "webm": "webvtt"}  # mkv keeps the stream as it is
BITMAP_SUBS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}  # pictures, cannot become text
FIT_BYTES = 25_000_000  # the "MP4 (25 MB max)" target: what mail and chat services usually accept
FIT_AUDIO_K = 96
DAMAGED = "ffmpeg reported errors in this file, the output may be incomplete"
HDR = "HDR video: colours may look different"
# sample rates each encoder accepts; a rate not listed goes up to the next one, or down to the last
_MPEG = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000)
RATES = {"libmp3lame": _MPEG, "libvorbis": _MPEG, "wmav2": _MPEG, "libopus": (8000, 12000, 16000, 24000, 48000),
         "mp2": _MPEG[3:], "ac3": _MPEG[6:]}
MP2_LOW = (32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)  # kbit/s below 32000 Hz
MP2_HIGH = (32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384)
# libopus takes these layouts only: without the filter a 5.1(side) source fails
OPUS_LAYOUTS = ["-af", "aformat=channel_layouts=mono|stereo|3.0|quad|5.0|5.1|6.1|7.1"]


class Partial(str):
    """A note about loss the chosen target implies: the original is kept, but it is not a warning."""


def _damaged(err):
    """True when a successful run still wrote errors (`-v error`): a cut or damaged input."""
    # SVT-AV1 writes its "Svt[info]:" banner straight to stderr whatever -v says
    return any(ln.strip() and not ln.startswith("Svt[info]:") for ln in err.splitlines())


@lru_cache(maxsize=1)
def usable_encoders(ffmpeg):
    """Encoders ffmpeg lists; hardware ones only if a 1-frame test encode works."""
    _, out, _ = run([ffmpeg, "-hide_banner", "-encoders"], timeout=PROBE_TIMEOUT)
    listed = {ln.split()[1] for ln in out.splitlines() if ln.startswith(" V") or ln.startswith(" A")}
    ok = set(listed)
    for enc in {e for es in HW.values() for e in es} & listed:
        try:
            rc, _, _ = run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=256x256:d=0.1", "-frames:v", "1",
                            "-c:v", enc, "-f", "null", "-"], timeout=PROBE_TIMEOUT)
        except RuntimeError:  # a hung driver: this encoder is not usable
            rc = 1
        if rc:
            ok.discard(enc)
    return frozenset(ok)


def _video_encoder(codec, hw, have):
    if hw:
        for e in HW.get(codec, ()):
            if e in have:
                return e
    if codec == "av1":
        return "libsvtav1" if "libsvtav1" in have else "libaom-av1"
    return SOFT.get(codec, codec)


def _quality_args(enc, crf):
    if "nvenc" in enc:
        return ["-rc", "vbr", "-cq", str(crf)]
    if "qsv" in enc:
        return ["-global_quality", str(crf)]
    if "amf" in enc:
        return ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf)]
    if enc in ("libvpx-vp9", "libaom-av1"):
        return ["-crf", str(crf), "-b:v", "0"]
    return ["-crf", str(crf)]


def _fit_audio(codec, kbps, hz, ch):
    """The bitrate closest to the one asked that the encoder accepts at this rate and channel count."""
    if codec == "libopus":
        return min(kbps, 256 * ch)
    if codec == "mp2":
        table = MP2_LOW if hz and hz < 32000 else MP2_HIGH
        return max((t for t in table if t <= kbps), default=table[0])
    if codec == "ac3" and ch > 3:
        return max(kbps, 48)
    if codec == "libvorbis":  # limits per channel, found by trying
        low, high = next((lo, hi) for top, lo, hi in ((8000, 8, 42), (12000, 12, 50), (16000, 16, 100), (24000, 16, 90),
                                                      (32000, 30, 190), (48000, 32, 240)) if (hz or 48000) <= top)
        floor = low * 3 // 2 if ch == 2 else low * ch  # a stereo pair needs less than twice mono
        return min(max(kbps, floor), high * ch)
    return kbps


def _audio_args(fmt, o, src_hz=0, src_ch=0):
    c = fmt.codec
    deep = o["bit_depth"] == 24
    if c == "pcm":
        end = "be" if fmt.id == "aiff" else "le"
        a = ["-c:a", f"pcm_s{24 if deep else 16}{end}"]
    elif c in ("flac", "alac"):
        a = ["-c:a", c, "-sample_fmt", ("s32" if deep else "s16") + ("p" if c == "alac" else "")]
        if deep:
            a += ["-bits_per_raw_sample", "24"]
    else:
        a = ["-c:a", c]
    hz = o["sample_rate"] or src_hz
    rate = next((r for r in RATES[c] if r >= hz), RATES[c][-1]) if hz and c in RATES else hz
    if c in LOSSY:
        a += ["-b:a", f"{_fit_audio(c, o['bitrate'], rate, o['channels'] or src_ch or 2)}k"]
    if c == "libopus":
        a += OPUS_LAYOUTS
    if o["sample_rate"] or rate != hz:
        a += ["-ar", str(rate)]
    if o["channels"]:
        a += ["-ac", str(o["channels"])]
    return a


def build_args(ffmpeg, src, dst, kind, fmt, opts, have=frozenset(), subs=(), source=(0, 0), odd=False):
    """Argument list for one conversion. kind is "audio" or "video"; opts is the option dict for it. From the input:
    subs its subtitle codecs, source (Hz, channels) of the sound, odd whether the picture has an odd side."""
    # -protocol_whitelist file: a path that looks like a URL must never make ffmpeg touch the network
    head = [ffmpeg, "-y", "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", src]
    if kind == "audio":
        track = opts["audio_track"] - 1
        # Ogg files (Opus, Vorbis) keep title and artist on the audio stream, not on the file
        meta = f"0:s:a:{track}" if str(src).lower().endswith((".opus", ".ogg", ".oga")) else "0"
        return head + ["-vn", "-map", f"0:a:{track}", "-map_metadata", meta] + _audio_args(fmt, opts, *source) + [dst]
    if fmt.id == "gif":
        vf = (f"fps={max(1, opts['fps'])},scale='min({opts['width']},iw)':-1:flags=lanczos,"
              "split[a][b];[a]palettegen[p];[b][p]paletteuse")
        return head + ["-map", "0:V:0", "-an", "-vf", vf, "-loop", "0", dst]  # V: never an attached picture
    codec = fmt.codec
    q = {"high": 0, "medium": 1, "low": 2}.get(opts["video_quality"], 1)
    args = head + ["-map", "0:V:0"]
    if codec == "prores_ks":
        args += ["-c:v", codec, "-profile:v", "2", "-pix_fmt", "yuv422p10le"]
    else:
        enc = _video_encoder(codec, opts["hw"], have)
        args += ["-c:v", enc] + _quality_args(enc, CRF[codec][q]) + ["-pix_fmt", "yuv420p"]
        if enc == "libx265" or enc.startswith("hevc"):
            args += ["-tag:v", "hvc1"]
        if enc == "libaom-av1":
            args += ["-cpu-used", "6"]
    prores = codec == "prores_ks"  # 4:2:2 needs an even width only, 4:2:0 both sides even
    if opts["height"]:
        h = f"min(ih,{opts['height']})"
        args += ["-vf", f"scale=-2:'trunc({h}/2)*2'" if odd and not prores else f"scale=-2:'{h}'"]
    elif odd:
        args += ["-vf", "scale=trunc(iw/2)*2:" + ("ih" if prores else "trunc(ih/2)*2")]
    if opts["fps"]:
        args += ["-r", str(opts["fps"])]
    if opts["keep_audio"]:
        a = {"libvpx-vp9": "libopus", "prores_ks": "pcm_s16le"}.get(codec, "aac")
        args += ["-map", f"0:a:{opts['audio_track'] - 1}?", "-c:a", a] + ([] if a == "pcm_s16le" else ["-b:a", "192k"])
        if a == "libopus":
            args += OPUS_LAYOUTS
    else:
        args += ["-an"]
    if opts["subtitles"]:
        args += ["-map", "0:s?"]
        if fmt.ext == "mkv" and "mov_text" in subs:  # Matroska cannot hold mov_text
            for i, s in enumerate(subs):
                args += [f"-c:s:{i}", "srt" if s == "mov_text" else "copy"]
        else:
            args += ["-c:s", SUB_CODEC.get(fmt.ext, "copy")]
    if fmt.ext in ("mp4", "mov"):
        args += ["-movflags", "+faststart"]
    return args + [dst]


def _listing(ffmpeg, src):
    """What ffmpeg prints about the input: its length and one line per stream."""
    # no output file: ffmpeg lists the streams on stderr and exits 1, which is fine here
    return run([ffmpeg, "-hide_banner", "-protocol_whitelist", "file", "-i", src], timeout=PROBE_TIMEOUT)[2]


def _probe(err):
    """(audio track count, subtitle codec names) in a _listing()."""
    audio = len(re.findall(r"^\s+Stream #0:\d+\S*: Audio:", err, re.M))
    return audio, re.findall(r"^\s+Stream #0:\d+\S*: Subtitle: (\w+)", err, re.M)


def _pictures(err):
    """(video track count, attached picture count) in a _listing()."""
    lines = re.findall(r"^\s+Stream #0:\d+\S*: Video:.*", err, re.M)
    covers = sum("(attached pic)" in ln for ln in lines)
    return len(lines) - covers, covers


def _source_audio(err, track):
    """(Hz, channel count) of one audio track; 0 for what cannot be read."""
    lines = re.findall(r"^\s+Stream #0:\d+\S*: Audio:.*", err, re.M)
    m = re.search(r", (\d+) Hz, ([^,\n]+)", lines[track - 1]) if 0 < track <= len(lines) else None
    if not m:
        return 0, 0
    layout = m[2].strip().split("(")[0]
    n = re.match(r"(\d+)(?:\.(\d+)| channels)", layout)
    return int(m[1]), int(n[1]) + int(n[2] or 0) if n else {"mono": 1, "quad": 4}.get(layout, 2)


def _source_video(err):
    """(odd width or height, HDR) of the first real video track."""
    lines = re.findall(r"^\s+Stream #0:\d+\S*: Video:.*", err, re.M)
    line = next((ln for ln in lines if "(attached pic)" not in ln), "")
    m = re.search(r", (\d+)x(\d+)\b", line)
    return bool(m) and bool(int(m[1]) % 2 or int(m[2]) % 2), "smpte2084" in line or "arib-std-b67" in line


def _subtitles(ffmpeg, src, dst, kind, cancel):
    """A subtitle file to another format, or the first subtitle track of a video."""
    charenc, warn = [], None
    if kind == "sub":
        with open(src, "rb") as f:
            raw = f.read()
        if not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            try:
                raw.decode("utf-8")
            except UnicodeDecodeError:
                charenc = ["-sub_charenc", "CP1252"]  # the usual encoding of older French subtitle files
        if str(src).lower().endswith(".ass") and not str(dst).lower().endswith(".ass"):
            warn = "the ASS styling was not carried over"
    else:
        _, subs = _probe(_listing(ffmpeg, src))
        if not subs:
            raise RuntimeError("this video has no subtitle track")
        if subs[0] in BITMAP_SUBS:
            raise RuntimeError("the subtitles are pictures: they cannot become text")
        warn = "only the subtitles were extracted"  # a warning keeps the video: it is far more than its subtitles
        if len(subs) > 1:
            warn += f" (first of {len(subs)} tracks)"
    args = [ffmpeg, "-y", "-v", "error", "-nostdin", "-protocol_whitelist", "file", *charenc, "-i", src, "-map", "0:s:0", dst]
    rc, _, err = run(args, cancel)
    if rc:
        raise RuntimeError("ffmpeg failed: " + err.strip()[-300:])
    if _damaged(err):
        warn = "; ".join(filter(None, [warn, DAMAGED]))
    return warn


def fit_bitrate(seconds, audio_k):
    """Video kbit/s that keeps `seconds` of video under FIT_BYTES, with 7 % left for the container and overshoot."""
    kbps = int(FIT_BYTES * 8 * 0.93 / seconds / 1000) - audio_k
    if kbps < 100:
        raise RuntimeError(f"this video is too long to fit in {FIT_BYTES // 1_000_000} MB")
    return min(kbps, 20_000)  # a few frames would ask for more than the encoder can take


def _fit(ffmpeg, src, dst, opts, cancel):
    """H.264 at the bitrate its length allows. The result is checked: one retry lower, then it is an error."""
    listing = _listing(ffmpeg, src)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", listing)
    seconds = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0
    if seconds <= 0:
        raise RuntimeError("the length of this video cannot be read")
    n_audio, subs = _probe(listing)
    audio = opts["keep_audio"] and n_audio > 0
    if audio and opts["audio_track"] > n_audio:
        raise RuntimeError(f"audio track {opts['audio_track']} not found: the file has {n_audio}")
    kbps = fit_bitrate(seconds, FIT_AUDIO_K if audio else 0)
    for rate in (kbps, int(kbps * 0.8)):
        # fewer bits look better on a smaller picture
        auto = 360 if rate < 400 else 480 if rate < 1000 else 720 if rate < 2500 else 0
        height = min(h for h in (auto, opts["height"]) if h) if auto or opts["height"] else 0
        args = [ffmpeg, "-y", "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", src, "-map", "0:V:0",
                "-c:v", "libx264", "-b:v", f"{rate}k", "-maxrate", f"{rate}k", "-bufsize", f"{rate}k", "-pix_fmt", "yuv420p"]
        args += ["-vf", f"scale=-2:'trunc(min(ih,{height})/2)*2'" if height else "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
        if opts["fps"]:
            args += ["-r", str(opts["fps"])]
        args += ["-map", f"0:a:{opts['audio_track'] - 1}", "-c:a", "aac", "-b:a", f"{FIT_AUDIO_K}k"] if audio else ["-an"]
        rc, _, err = run(args + ["-movflags", "+faststart", dst], cancel)
        if rc:
            raise RuntimeError(f"ffmpeg failed: {err.strip().splitlines()[-1] if err.strip() else rc}")
        if os.path.getsize(dst) <= FIT_BYTES:
            break
    else:
        raise RuntimeError(f"could not get under {FIT_BYTES // 1_000_000} MB")
    dropped = (["only one audio track was kept"] if audio and n_audio > 1 else []) + (["subtitles were dropped"] if subs else [])
    videos = _pictures(listing)[0]
    if videos > 1:
        dropped.append(f"{videos} video tracks, only the first was kept")
    if n_audio and not audio:
        dropped.append("the sound was left out")
    if _source_video(listing)[1]:
        dropped.append(HDR)
    if _damaged(err):
        dropped.append(DAMAGED)
    # always a warning: the original has more quality and must not go to the Recycle Bin
    return "; ".join([f"compressed to fit {FIT_BYTES // 1_000_000} MB", *dropped])


def convert(src, dst, kind, fmt, opts, cancel=None):
    """Returns a warning string when part of the input was lost, a Partial when only the chosen target implies it,
    else None."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found: install it (winget install Gyan.FFmpeg) and restart Convert")
    if os.path.isfile(src):  # ffmpeg goes by content: a "song.mp3" playlist would pull other files into the output
        with open(src, "rb") as f:
            if f.read(8) == b"ffconcat":
                raise RuntimeError("this is a playlist, not a media file")
    if fmt.ext in ("srt", "vtt", "ass"):
        return _subtitles(ffmpeg, src, dst, kind, cancel)
    if fmt.id == "mp4-25mb":
        return _fit(ffmpeg, src, dst, opts, cancel)
    listing = _listing(ffmpeg, src)
    n_audio, subs = _probe(listing)
    video = kind == "video" and fmt.id != "gif"
    uses_audio = kind == "audio" or (video and opts["keep_audio"])
    track = opts["audio_track"] if uses_audio else 1  # the gif options have none
    if uses_audio and track > max(n_audio, 1):
        raise RuntimeError(f"audio track {track} not found: the file has {n_audio}")
    out = []
    if uses_audio and n_audio > 1:
        out.append(f"{n_audio} audio tracks, only the first was kept" if track == 1
                   else f"{n_audio} audio tracks, only track {track} was kept")
    if video and subs:
        if opts["subtitles"] and fmt.ext != "mkv" and BITMAP_SUBS & set(subs):
            opts = {**opts, "subtitles": False}  # picture subtitles cannot be converted to text
            out.append("picture subtitles cannot go in " + fmt.ext.upper() + ", they were dropped (MKV keeps them)")
        elif not opts["subtitles"]:
            out.append("subtitles were dropped")
    videos, covers = _pictures(listing)
    implied = []
    if kind == "audio" and videos:
        implied.append("only the sound was converted")
    elif kind == "audio" and covers:
        implied.append("the cover picture was left out")
    elif kind == "video":
        if videos > 1:
            out.append(f"{videos} video tracks, only the first was kept")
        if n_audio and not uses_audio:
            implied.append("the sound was left out")
        elif fmt.id == "gif" and not out:
            implied.append("a GIF has less quality")
    have = usable_encoders(ffmpeg) if kind == "video" else frozenset()
    odd, hdr = _source_video(listing) if kind == "video" else (False, False)
    if hdr and fmt.codec != "prores_ks":  # ProRes keeps 10 bits
        out.append(HDR)
    extra = {"subs": subs, "odd": odd, "source": _source_audio(listing, track) if kind == "audio" else (0, 0)}
    args = build_args(ffmpeg, src, dst, kind, fmt, opts, have, **extra)
    rc, _, err = run(args, cancel)
    if rc and "-c:v" in args and any(h in args[args.index("-c:v") + 1] for h in ("nvenc", "qsv", "amf")):
        # a hardware encoder has size and format limits ffmpeg only reports at encode time (NVENC refuses tiny frames)
        rc, _, err = run(build_args(ffmpeg, src, dst, kind, fmt, {**opts, "hw": False}, have, **extra), cancel)
        if not rc:
            out.append("the hardware encoder failed on this video, the software encoder was used")
    if rc:
        raise RuntimeError(f"ffmpeg failed: {err.strip().splitlines()[-1] if err.strip() else rc}")
    if _damaged(err):
        out.append(DAMAGED)
    if out:
        return "; ".join(out + implied)
    return Partial("; ".join(implied)) if implied else None
