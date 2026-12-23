"""v0.2.13: content that was lost in silence now either survives, warns (so the original is kept) or fails loudly."""
import base64
import io
import tempfile
import unittest
import unittest.mock
import zipfile
from pathlib import Path

import pymupdf
from PySide6.QtWidgets import QApplication

from convert_win import converter, doc_conv, pdf_conv, table_conv
from convert_win.formats import DEFAULTS, output_fmt

ODF = " ".join(f'xmlns:{k}="{v}"' for k, v in doc_conv.ODF_NS.items())
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpMIQAAAABJRU5ErkJggg==")
FRENCH = "Été à côté : l’élève paie 5 € “déjà”."
DAMAGED = "the file is damaged, some content may be missing"


class Base(unittest.TestCase):
    def setUp(self):
        QApplication.instance() or QApplication(["convert"])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.opts = {k: dict(v) for k, v in DEFAULTS.items()}

    def write(self, name, data):
        path = self.dir / name
        path.write_bytes(data)
        return path

    def doc(self, src, fmt_id):
        """(output path, warning) of doc_conv or table_conv."""
        kind, fmt = output_fmt(src, fmt_id)
        dst = self.dir / f"out.{fmt.ext}"
        engine = table_conv if kind == "table" else doc_conv
        return dst, engine.convert(src, dst, fmt, self.opts["doc"])


class Odt(Base):
    def odt(self, body, name="a.odt"):
        with zipfile.ZipFile(self.dir / name, "w") as z:
            z.writestr("content.xml", f"<office:document-content {ODF}><office:body>{body}</office:body></office:document-content>")
        return self.dir / name

    def test_no_content_xml_fails(self):
        with zipfile.ZipFile(self.dir / "a.odt", "w") as z:
            z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        with self.assertRaisesRegex(RuntimeError, "not an ODT"):
            doc_conv.load(self.dir / "a.odt")

    def test_spreadsheet_renamed_odt_fails(self):
        with self.assertRaisesRegex(RuntimeError, "not an ODT"):
            doc_conv.load(self.odt("<office:spreadsheet/>"))

    def test_tracked_deletion_is_not_shown(self):
        out = doc_conv._odt_html(self.odt(
            "<office:text><text:tracked-changes><text:changed-region><text:deletion><text:p>supprimé</text:p></text:deletion>"
            "</text:changed-region></text:tracked-changes><text:p>gardé</text:p></office:text>"))
        self.assertIn("gardé", out)
        self.assertNotIn("supprimé", out)


class Docx(Base):
    def docx(self, body_xml="", build=None, name="a.docx"):
        import docx
        from docx.oxml import parse_xml
        from docx.oxml.ns import nsdecls

        d = docx.Document()
        if body_xml:
            wrapper = parse_xml(f'<w:body {nsdecls("w", "m")}>{body_xml}</w:body>')
            for i, el in enumerate(list(wrapper)):
                d.element.body.insert(i, el)
        if build:
            build(d)
        d.save(str(self.dir / name))
        return self.dir / name

    def test_containers_are_unwrapped(self):
        def p(t):
            return f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"

        def sdt(x):
            return f"<w:sdt><w:sdtContent>{x}</w:sdtContent></w:sdt>"

        cell = f"<w:tc>{p('cellule')}</w:tc>"
        rows = sdt(sdt(f"<w:tr>{sdt(cell)}</w:tr>"))
        inline = "".join(f"<w:{t}><w:r><w:t>{word}</w:t></w:r></w:{t}>"
                         for t, word in (("moveTo", "arrivé"), ("dir", "direction"), ("bdo", "ordre"), ("moveFrom", "parti")))
        out = doc_conv._docx_html(self.docx(f"<w:tbl>{rows}</w:tbl><w:p>{inline}</w:p><w:moveTo>{p('bloc')}</w:moveTo>"))
        for word in ("cellule", "arrivé", "direction", "ordre", "bloc"):
            self.assertIn(word, out)
        self.assertNotIn("parti", out)

    def test_equation_and_symbol_warn(self):
        for i, xml in enumerate(("<w:p><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath></w:p>",
                                 '<w:p><w:r><w:sym w:font="Symbol" w:char="F061"/></w:r></w:p>')):
            _, warn = self.doc(self.docx(xml, name=f"{i}.docx"), "txt")
            self.assertIn("not carried over", warn or "")

    def test_plain_docx_gives_no_warning(self):
        src = self.docx(build=lambda d: d.add_paragraph("bonjour"))
        for fmt_id in ("txt", "rtf", "pdf"):
            self.assertIsNone(self.doc(src, fmt_id)[1], fmt_id)

    def test_docx_to_rtf_warns_for_pictures_and_tables(self):
        pic = self.docx(build=lambda d: d.add_picture(io.BytesIO(PNG)), name="p.docx")
        tab = self.docx(build=lambda d: d.add_table(rows=1, cols=2), name="t.docx")
        self.assertIn("pictures", self.doc(pic, "rtf")[1] or "")
        self.assertIn("tables", self.doc(tab, "rtf")[1] or "")
        self.assertIsNone(self.doc(pic, "odt")[1])


class Html(Base):
    def test_local_image_warns_and_keeps_the_original(self):
        src = self.write("a.html", b'<p>x</p><img src="photo.png">')
        for fmt_id in ("pdf", "docx", "odt", "rtf"):
            self.assertIn("pictures", self.doc(src, fmt_id)[1] or "", fmt_id)
        notes = []
        with unittest.mock.patch.object(converter, "send2trash") as trash:
            converter.convert_file(src, "docx", self.opts, trash_original=True, notes=notes)
        trash.assert_not_called()

    def test_background_picture_warns(self):
        for i, html in enumerate((b'<body background="photo.png">x</body>', b'<p style="background-image:url(a.png)">x</p>')):
            src = self.write(f"{i}.html", html)
            self.assertIn("pictures", self.doc(src, "docx")[1] or "", html)

    def test_html_without_image_gives_no_warning(self):
        src = self.write("a.html", b"<p>x</p>")
        for fmt_id in ("pdf", "docx", "odt", "rtf"):
            self.assertIsNone(self.doc(src, fmt_id)[1], fmt_id)


class Encoding(Base):
    def read(self, data, name="a.txt"):
        warnings = []
        return doc_conv._read(self.write(name, data), warnings), warnings

    def test_meta_charset_both_forms(self):
        word = "Привет"
        for meta in ('<meta charset="windows-1251">',
                     '<meta http-equiv="Content-Type" content="text/html; charset=windows-1251">'):
            text, warnings = self.read((meta + word).encode("cp1251"), "a.html")
            self.assertIn(word, text)
            self.assertEqual(warnings, [])

    def test_latin1_meta_keeps_windows_characters(self):
        text, _ = self.read(('<meta charset=iso-8859-1>' + FRENCH).encode("cp1252"), "a.htm")
        self.assertIn(FRENCH, text)

    def test_unknown_or_ignored_meta_falls_back(self):
        for data, name in ((('<meta charset=nope>' + FRENCH).encode("utf-8"), "a.html"),
                           (('<meta charset=base64>' + FRENCH).encode("utf-8"), "b.html"),
                           (('<meta charset=windows-1251>' + FRENCH).encode("utf-8"), "c.txt"),
                           ((" " * 1100 + '<meta charset=windows-1251>' + FRENCH).encode("utf-8"), "d.html"),
                           (('<meta charset=windows-1251>' + FRENCH).encode("utf-8"), "e.html")):  # a wrong label
            self.assertIn(FRENCH, self.read(data, name)[0], name)

    def test_utf16_without_bom(self):
        for enc in ("utf-16-le", "utf-16-be"):
            self.assertEqual(self.read(FRENCH.encode(enc)), (FRENCH, []), enc)

    def test_other_nuls_are_refused(self):
        with self.assertRaisesRegex(RuntimeError, "NUL"):
            self.read(b"some text\x00 and more text after it")

    def test_cp1252_stays_silent(self):
        self.assertEqual(self.read(FRENCH.encode("cp1252")), (FRENCH, []))

    def test_mostly_utf8_is_decoded_and_warns(self):
        text, warnings = self.read("éàèçù ".encode("utf-8") + b"\xe9 fin")
        self.assertTrue(text.startswith("éàèçù � fin"), text)
        self.assertEqual(len(warnings), 1)

    def test_warning_reaches_every_output(self):
        bad = "éàèçù".encode("utf-8") + b"\xe9"
        for name, data, fmt_id in (("a.txt", bad, "pdf"), ("a.md", bad, "docx"), ("a.html", bad, "odt"),
                                   ("a.csv", b"a,b\n1," + bad, "json"), ("a.json", b'[{"a": "' + bad + b'"}]', "csv")):
            self.assertIn("characters", self.doc(self.write(name, data), fmt_id)[1] or "", name)


class Pdf(Base):
    def pdf_bytes(self):
        with pymupdf.open() as d:
            for i in range(3):
                d.new_page().insert_text((72, 72), f"page {i} hello")
            return d.tobytes()

    def damaged(self):
        data = self.pdf_bytes()
        return self.write("bad.pdf", data[:data.rindex(b"xref")])  # no cross-reference table: MuPDF repairs it

    def run_all(self, src, ids=("txt", "docx", "png", "jpg")):
        warns = {}
        for fmt_id in ids:
            _, fmt = output_fmt(src, fmt_id)
            warns[fmt_id] = pdf_conv.convert(src, fmt, self.opts["pdf"])[1]
        return warns

    def test_damaged_pdf_warns_on_every_output(self):
        for fmt_id, warn in self.run_all(self.damaged()).items():
            self.assertIn(DAMAGED, warn or "", fmt_id)

    def test_damaged_pdf_is_named_by_a_merge(self):
        notes = []
        out = converter.merge_files([self.write("good.pdf", self.pdf_bytes()), self.damaged()], self.opts, notes=notes)
        self.assertTrue(out[0].exists())
        self.assertEqual(notes, ["bad.pdf: " + DAMAGED])

    def healthy(self, src, ids):
        for fmt_id, warn in self.run_all(src, ids).items():
            self.assertNotIn("damaged", warn or "", f"{src.name} {fmt_id}")

    def test_healthy_pdfs(self):
        self.healthy(self.write("mupdf.pdf", self.pdf_bytes()), ("txt", "docx", "png", "jpg"))
        src = self.write("s.html", f"<h1>titre</h1><p><b>{FRENCH}</b> <a href='https://example.com'>lien</a></p>"
                         f"<table border=1><tr><td>a</td></tr></table>"
                         f"<img src='data:image/png;base64,{base64.b64encode(PNG).decode()}'>".encode("utf-8"))
        out, _ = self.doc(src, "pdf")
        self.healthy(out, ("txt", "docx", "png", "jpg"))
        pdf_conv.merge([out, self.dir / "mupdf.pdf"], self.dir / "m.pdf", None)

    def test_damaged_content_without_repair_warns(self):
        with pymupdf.open() as d:
            for _ in range(2):  # the second page keeps its text
                d.new_page().insert_text((72, 72), "hello world " * 5)
            data = d.tobytes(deflate=True)
        i = data.index(b"stream\n") + 11
        src = self.write("cs.pdf", data[:i] + b"\xff" * 12 + data[i + 12:])  # same length: the xref stays right
        with pymupdf.open(src) as d:
            self.assertFalse(d.is_repaired)
        for fmt_id, warn in self.run_all(src, ("txt", "png")).items():
            self.assertIn(DAMAGED, warn or "", fmt_id)
        with zipfile.ZipFile(self.dir / "t.cbz", "w") as z:
            z.writestr("1.png", PNG)
            z.writestr("2.png", PNG[:45])
        for fmt_id, warn in self.run_all(self.dir / "t.cbz", ("pdf",)).items():  # png output fails loudly on its own
            self.assertIn(DAMAGED, warn or "", fmt_id)

    def test_healthy_epub_and_cbz(self):
        with zipfile.ZipFile(self.dir / "a.epub", "w") as z:
            z.writestr("mimetype", "application/epub+zip")
            z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" '
                       'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf" '
                       'media-type="application/oebps-package+xml"/></rootfiles></container>')
            z.writestr("s.css", "@font-face{font-family:x;src:url(no.otf)} p{font-family:x;width:calc(100% - 2px)} "
                       'nav[epub|type~="toc"]>ol{list-style:none}')
            z.writestr("c.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                       '<metadata/><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest>'
                       '<spine><itemref idref="a"/></spine></package>')
            z.writestr("a.xhtml", '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title>'
                       '<link rel="stylesheet" type="text/css" href="s.css"/>'
                       f"</head><body><h1>titre</h1><p>{FRENCH}</p></body></html>")
        with zipfile.ZipFile(self.dir / "a.cbz", "w") as z:
            z.writestr("1.png", PNG)
            z.writestr("2.png", PNG)
        self.healthy(self.dir / "a.epub", ("pdf", "txt", "docx", "png"))
        (self.dir / "a.pdf").unlink()
        self.healthy(self.dir / "a.cbz", ("pdf", "png", "jpg"))


if __name__ == "__main__":
    unittest.main()
