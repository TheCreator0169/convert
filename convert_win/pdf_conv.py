"""PDF, EPUB and CBZ to PDF, PNG/JPEG (one file per page), plain text or a text-only DOCX, with PyMuPDF."""
import re
import zipfile
from pathlib import Path

from .formats import unique_path
from .process import Cancelled


MAX_PAGES = 500
DAMAGED = "the file is damaged, some content may be missing"
MAX_PIXELS = 100_000_000  # per page: about 400 MB of RGB
# MuPDF errors seen on healthy EPUB files (modern CSS, a missing font): no content is lost
HARMLESS = ("syntax error: css syntax error", "format error: cannot locate font")


def _open(src):
    """An ebook or comic is opened from memory, so MuPDF has no folder to read other files from; the zip size cap of
    the document reader applies first."""
    import pymupdf  # loaded on first use: 130 ms of every start otherwise

    ext = Path(src).suffix.lower()[1:]
    if ext == "pdf":
        return pymupdf.open(src)
    from .doc_conv import _check_unzipped

    with zipfile.ZipFile(src) as z:
        _check_unzipped(z)
    return pymupdf.open(stream=Path(src).read_bytes(), filetype=ext)


def _damaged(doc):
    """True when MuPDF had to repair the file or met an error since the last reset: lines or pages may be gone.
    Its other messages (odd fonts, colour profiles) are common on healthy files."""
    import pymupdf

    lines = pymupdf.TOOLS.mupdf_warnings().splitlines()
    return doc.is_repaired or any((" error: " in s or s.startswith(("premature end", "cannot decode")))
                                  and not s.startswith(HARMLESS) for s in lines)


def merge(sources, dst, page_of, cancel=None):
    """Every file into `dst`, in order. page_of(path) gives the PDF bytes of a picture. Returns the names of damaged PDFs."""
    import pymupdf

    damaged = []
    with pymupdf.open() as out:
        for src in sources:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if Path(src).suffix.lower() == ".pdf":
                pymupdf.TOOLS.reset_mupdf_warnings()
                with pymupdf.open(src) as doc:
                    if doc.needs_pass:
                        raise RuntimeError(f"{Path(src).name} is password protected")
                    out.insert_pdf(doc)
                    if _damaged(doc):
                        damaged.append(Path(src).name)
            else:
                with pymupdf.open(stream=page_of(src), filetype="pdf") as doc:
                    out.insert_pdf(doc)
        out.save(dst, garbage=3, deflate=True)
    return damaged


def _docx(doc, dst, cancel):
    """The text of each page, one paragraph per block, a page break between pages."""
    import docx

    out = docx.Document()
    for n, page in enumerate(doc):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if n:
            out.add_page_break()
        for block in page.get_text("blocks"):
            if block[6] == 0:  # 0 is text, 1 a picture
                text = re.sub("[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]", "", block[4])  # not allowed in XML
                out.add_paragraph(" ".join(text.split()))
    out.save(dst)


def convert(src, fmt, opts, cancel=None):
    """Returns (files written, warning or None); removes partial output on any failure."""
    outs, warn = [], None
    if fmt.id == "pdf" and Path(src).suffix.lower() == ".pdf":
        raise RuntimeError("already a PDF")
    try:
        import pymupdf

        pymupdf.TOOLS.reset_mupdf_warnings()
        with _open(src) as doc:
            if doc.needs_pass:
                raise RuntimeError("password protected")
            if fmt.id == "pdf":
                dst = unique_path(src, "pdf")
                outs.append(dst)
                dst.write_bytes(doc.convert_to_pdf())
            elif fmt.id in ("txt", "docx"):
                texts = []
                for page in doc:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    texts.append(page.get_text())
                empty = sum(not t.strip() for t in texts)
                if empty == len(texts):
                    raise RuntimeError("no text found (scanned PDF?)")
                if empty:
                    warn = f"{empty} of {len(texts)} page(s) had no text (scanned or blank)"
                dst = unique_path(src, fmt.ext)
                outs.append(dst)
                if fmt.id == "txt":
                    dst.write_text("\n\n".join(texts), "utf-8")
                else:
                    _docx(doc, dst, cancel)
                    warn = "; ".join(filter(None, ["text only: pictures and layout were not carried over", warn]))
            else:
                if doc.page_count > MAX_PAGES:
                    raise RuntimeError(f"{doc.page_count} pages: more than the {MAX_PAGES} page limit for images")
                pad = len(str(doc.page_count))
                scale = opts["dpi"] / 72
                for n, page in enumerate(doc, 1):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if page.rect.width * page.rect.height * scale * scale > MAX_PIXELS:
                        raise RuntimeError(f"page {n} is too large at {opts['dpi']} dpi: lower the resolution")
                    dst = unique_path(src, fmt.ext, f" p{n:0{pad}d}")
                    outs.append(dst)
                    page.get_pixmap(dpi=opts["dpi"]).save(dst)
            if _damaged(doc):  # after the work: MuPDF repairs and complains as pages are read
                warn = "; ".join(filter(None, [warn, DAMAGED]))
        if not outs or any(not o.exists() or o.stat().st_size == 0 for o in outs):
            raise RuntimeError("converter wrote no output")
    except BaseException:
        for o in outs:
            o.unlink(missing_ok=True)
        raise
    return outs, warn
