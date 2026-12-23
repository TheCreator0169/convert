"""Images through Pillow (HEIC and AVIF through plugins). Multi-frame input is kept for PDF, TIFF, GIF and WebP."""
import io
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

import pillow_avif  # noqa: F401  registers AVIF
from pillow_heif import register_heif_opener

from .formats import MERGE
from .process import Cancelled, find_tool, run

register_heif_opener()

PIL_NAME = {"jpg": "JPEG", "png": "PNG", "heic": "HEIF", "avif": "AVIF", "webp": "WEBP", "tiff": "TIFF",
            "gif": "GIF", "bmp": "BMP", "pdf": "PDF", "ico": "ICO"}
NO_ALPHA = {"jpg", "bmp", "pdf", "merge"}
MULTI = {"pdf", "tiff", "gif", "webp"}  # formats that can hold several frames
META = {"jpg", "png", "webp", "tiff"}  # formats that get EXIF and the colour profile back
ORIENTATION = 274
MAX_FRAMES = 500  # an animation kept as several frames is held in memory: refuse the ones that would not fit
MAX_FRAME_PIXELS = 400_000_000  # frames x width x height, about 1.6 GB as RGBA
MAX_IMAGE_PIXELS = 178_000_000  # one image (one frame) in pixels, read from the header before any decoding
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS  # Pillow's own bomb guard uses the same limit (it refuses at twice this)


def _svg(src):
    """One SVG drawn at its own size, through MuPDF from memory: with no folder, it cannot reach other files."""
    import pymupdf

    with pymupdf.open(stream=Path(src).read_bytes(), filetype="svg") as doc:
        page = doc[0]
        if page.rect.width * page.rect.height > MAX_IMAGE_PIXELS:  # before drawing: a huge width= is a memory bomb
            raise RuntimeError(f"image too large (limit {MAX_IMAGE_PIXELS // 1_000_000} million pixels)")
        pix = page.get_pixmap(alpha=True)
    return Image.frombytes("RGBa", (pix.width, pix.height), pix.samples).convert("RGBA")


def _ffmpeg_jxl(args, cancel=None):
    """Pillow has no JPEG XL: ffmpeg translates it from and to PNG, on copies in a temp folder (ffmpeg reads "%d" in a name)."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("JPEG XL needs ffmpeg: install it (winget install Gyan.FFmpeg) and restart Convert")
    rc, _, err = run([ffmpeg, "-y", "-v", "error", "-nostdin", "-protocol_whitelist", "file", *args], cancel,
                     timeout=None if cancel else 120)
    if rc:
        raise RuntimeError(f"ffmpeg could not handle JPEG XL: {err.strip().splitlines()[-1] if err.strip() else rc}")


def _open_jxl(src):
    with tempfile.TemporaryDirectory(prefix="convert-jxl-") as d:
        copy = Path(d) / "in.jxl"
        shutil.copyfile(src, copy)
        # two frames at most: a second one only says "animated", and the caller then keeps the original
        _ffmpeg_jxl(["-max_pixels", str(MAX_IMAGE_PIXELS), "-i", str(copy), "-frames:v", "2", str(Path(d) / "%d.png")])
        im = Image.open(Path(d) / "1.png")
        im.load()
        im.info["animated_jxl"] = (Path(d) / "2.png").exists()
    return im


def _save_jxl(image, dst, quality, cancel):
    with tempfile.TemporaryDirectory(prefix="convert-jxl-") as d:
        png, out = Path(d) / "in.png", Path(d) / "out.jxl"
        image.save(png, "PNG", icc_profile=image.info.get("icc_profile"))
        distance = max(0.1, (100 - quality) * 0.09 + 0.1)  # libjxl's own quality scale: 90 is "visually lossless"
        _ffmpeg_jxl(["-i", str(png), "-frames:v", "1", "-c:v", "libjxl", "-distance", f"{distance:.2f}", str(out)], cancel)
        shutil.copyfile(out, dst)


def _open(src):
    if str(src).lower().endswith(".svg"):
        return _svg(src)
    if str(src).lower().endswith(".jxl"):
        return _open_jxl(src)
    try:
        im = Image.open(src)
    except Image.DecompressionBombError as e:
        raise RuntimeError(f"image too large (limit {MAX_IMAGE_PIXELS // 1_000_000} million pixels)") from e
    if im.width * im.height > MAX_IMAGE_PIXELS:
        im.close()
        raise RuntimeError(f"image too large: {im.width}x{im.height} "
                           f"(limit {MAX_IMAGE_PIXELS // 1_000_000} million pixels)")
    return im


def _to_rgb(im):
    """CMYK to sRGB through the embedded profile; plain conversion without one, or with a broken one."""
    from PIL import ImageCms

    out, icc = None, im.info.get("icc_profile")
    if icc:
        try:
            out = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                            ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass
    out = out or im.convert("RGB")
    out.info.pop("icc_profile", None)  # the CMYK profile must not be saved with RGB pixels
    return out


def _prep(im, fmt, opts):
    # a transparent colour (PNG tRNS) is transparency too; before any resize, which would blend the hidden colour in
    if fmt.id in NO_ALPHA and im.mode in ("RGB", "L") and "transparency" in im.info:
        im = im.convert("RGBA")
    # 16-bit grey: a plain convert() clips it to white. PNG, TIFF, HEIC and JPEG XL can hold the 16 bits.
    if fmt.id not in ("png", "tiff", "heic", "jxl") and im.mode.startswith("I"):
        wide = im.convert("I")
        low, high = wide.getextrema()
        if im.mode != "I" or (low >= 0 and 255 < high <= 65535):  # "I" alone does not say its depth
            im = wide.point(lambda v: v * (1 / 256)).convert("L")
    if im.mode == "I;16B" and fmt.id == "heic":
        im = im.convert("I").convert("I;16")  # HEIF refuses big-endian, and a direct convert() clips to 255
    if im.mode == "CMYK" and fmt.id != "tiff":
        im = _to_rgb(im)
    if opts["max_size"]:
        im.thumbnail((opts["max_size"], opts["max_size"]))
    if fmt.id in NO_ALPHA and im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    if fmt.id in NO_ALPHA and im.mode != "RGB":
        return im.convert("RGB")
    return im


def still_count(src, fmt):
    """Images in a multi-image HEIC for a single-image target (one output each); 1 for everything else.
    Header only, before anything is written. Refused above MAX_FRAMES or the total pixel budget."""
    if fmt.id in MULTI or str(src).lower().endswith((".svg", ".jxl")):
        return 1
    try:
        im = Image.open(src)
    except Image.DecompressionBombError as e:
        raise RuntimeError(f"image too large (limit {MAX_IMAGE_PIXELS // 1_000_000} million pixels)") from e
    with im:
        n = getattr(im, "n_frames", 1)
        if im.format != "HEIF" or n < 2:  # AVIF and GIF/WebP/TIFF keep the first-frame behaviour
            return 1
        if n > MAX_FRAMES:
            raise RuntimeError(f"too many images in this HEIC: {n} (limit {MAX_FRAMES})")
        pixels = 0
        for i in range(n):
            im.seek(i)
            pixels += im.width * im.height
        if pixels > MAX_FRAME_PIXELS:
            raise RuntimeError(f"too many pixels in this HEIC: over {MAX_FRAME_PIXELS // 1_000_000} million in all")
    return n


def _save_kw(fmt, opts, exif, icc):
    """Quality, EXIF (orientation removed: the pixels are upright) and colour profile for one saved file."""
    kw = {"quality": opts["quality"]} if fmt.id in ("jpg", "heic", "avif", "webp", "pdf") else {}
    if ORIENTATION in exif:
        del exif[ORIENTATION]
    if fmt.id in META:
        if len(exif):
            kw["exif"] = exif
        if icc:
            kw["icc_profile"] = icc
    return kw


def convert_stills(src, fmt, opts, cancel, new_path):
    """One file per image of a multi-image HEIC. new_path(i) reserves and returns the file for image i (1-based), so
    numbering follows the file order. An image over MAX_IMAGE_PIXELS is skipped and named in the warning. Any failure
    or cancel removes every file written. Returns (paths, warning or None)."""
    written, skipped = [], []
    try:
        with Image.open(src) as im:
            total = im.n_frames
            for i in range(total):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                im.seek(i)
                if im.width * im.height > MAX_IMAGE_PIXELS:
                    skipped.append(str(i + 1))
                    continue
                icc = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "L", "LA", "P") else None
                exif = Image.Exif()  # a fresh one per image: getexif() would keep the tags of an earlier image when this one has none
                if im.info.get("exif"):
                    exif.load(im.info["exif"])
                frame = _prep(ImageOps.exif_transpose(im), fmt, opts)
                kw = _save_kw(fmt, opts, exif, icc)
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                dst = new_path(i + 1)
                written.append(dst)
                frame.save(dst, PIL_NAME[fmt.id], **kw)
                if not dst.exists() or dst.stat().st_size == 0:
                    raise RuntimeError("converter wrote no output")
    except BaseException:
        for p in written:
            p.unlink(missing_ok=True)
        raise
    if not written:
        raise RuntimeError(f"no image could be converted: all {total} over the limit "
                           f"({MAX_IMAGE_PIXELS // 1_000_000} million pixels)")
    warn = None
    if skipped:
        warn = (f"images {', '.join(skipped)} of {total} skipped: over "
                f"{MAX_IMAGE_PIXELS // 1_000_000} million pixels")
    return written, warn


def pdf_page(src, opts):
    """The picture as a one-page PDF in memory, upright and flattened on white, for the merge."""
    with _open(src) as im:
        page = _prep(ImageOps.exif_transpose(im), MERGE, opts)
        out = io.BytesIO()
        page.save(out, "PDF", quality=opts["quality"])
    return out.getvalue()


def convert(src, dst, fmt, opts, cancel=None):
    """Returns a warning string when the output is not the whole input, else None. Cancel is checked between frames."""
    with _open(src) as im:
        mpo = im.format == "MPO"  # a camera's extra pictures are not an animation or pages: only the first is taken
        total = 1 if im.format == "PSD" else getattr(im, "n_frames", 1)  # PSD "frames" are layers: keep the picture
        icc = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "L", "LA", "P") else None
        exif = im.getexif()
        take = total if fmt.id in MULTI and not mpo else 1
        if take > 1 and (take > MAX_FRAMES or take * im.width * im.height > MAX_FRAME_PIXELS):
            raise RuntimeError(f"animation too large: {take} frames of {im.width}x{im.height} "
                               f"(limit {MAX_FRAMES} frames and {MAX_FRAME_PIXELS // 1_000_000} million pixels in all)")
        frames, durations, frame_pixels = [], [], 0
        for i in range(take):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if i:  # the first frame is already there, and PSD counts its own from 1
                im.seek(i)
            if im.width * im.height > MAX_IMAGE_PIXELS:  # every frame, before it is decoded: _open() only sees the first
                raise RuntimeError(f"image too large: {im.width}x{im.height} "
                                   f"(limit {MAX_IMAGE_PIXELS // 1_000_000} million pixels)")
            frame_pixels += im.width * im.height  # each frame's own size, not the first one's
            if frame_pixels > MAX_FRAME_PIXELS:
                raise RuntimeError(f"animation too large: over {MAX_FRAME_PIXELS // 1_000_000} million pixels in all")
            durations.append(im.info.get("duration", 100))
            frames.append(_prep(ImageOps.exif_transpose(im), fmt, opts))
        loop = im.info.get("loop", 0)
        animated = im.info.get("animated_jxl")
    kw = _save_kw(fmt, opts, exif, icc)
    if fmt.id == "ico":  # square, with the usual sizes that the picture can fill
        side = max(frames[0].size)
        square = Image.new("RGBA", (side, side))
        square.paste(frames[0].convert("RGBA"), ((side - frames[0].width) // 2, (side - frames[0].height) // 2))
        frames = [square]
        kw["sizes"] = [(s, s) for s in (16, 32, 48, 64, 128, 256) if s <= side] or [(side, side)]
    if len(frames) > 1:
        kw.update(save_all=True, append_images=frames[1:])
        if fmt.id in ("gif", "webp"):
            kw.update(duration=durations, loop=loop)
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    lost = []
    if fmt.id == "jxl":
        _save_jxl(frames[0], dst, opts["quality"], cancel)
        if len(exif):
            lost.append("the camera data (EXIF) was not carried over")
    else:
        frames[0].save(dst, PIL_NAME[fmt.id], **kw)
    if str(src).lower().endswith(".jxl"):
        lost.append("camera data in a JPEG XL file is not carried over")
        if animated:
            lost.append("only the first frame of the animation was converted")
    if total > take:
        lost.append(f"only the first frame of {total} was converted")
    return "; ".join(lost) or None
