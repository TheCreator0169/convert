"""v0.2.14: wide pictures in PDF, the CSV delimiter, small files that ask for huge output, control characters, nested tables."""
import base64
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import pymupdf
from lxml import etree
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from convert_win import doc_conv, table_conv
from convert_win.formats import DEFAULTS, output_fmt

ODF = " ".join(f'xmlns:{k}="{v}"' for k, v in doc_conv.ODF_NS.items())


def picture(width, height):
    """A blue PNG as a data: URI, with a red right edge and a green bottom edge."""
    img = QImage(width, height, QImage.Format_RGB32)
    img.fill(QColor("blue"))
    p = QPainter(img)
    p.fillRect(QRect(width - width // 10, 0, width // 10, height), QColor("red"))
    p.fillRect(QRect(0, height - height // 10, width, height // 10), QColor("lime"))
    p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(data)).decode()


class Base(unittest.TestCase):
    def setUp(self):
        QApplication.instance() or QApplication(["convert"])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.opts = {k: dict(v) for k, v in DEFAULTS.items()}

    def write(self, name, text):
        path = self.dir / name
        path.write_bytes(text.encode("utf-8"))
        return path

    def doc(self, src, fmt_id):
        kind, fmt = output_fmt(src, fmt_id)
        dst = self.dir / f"out.{fmt.ext}"
        engine = table_conv if kind == "table" else doc_conv
        engine.convert(src, dst, fmt, self.opts["doc"])
        return dst

    def odt(self, body, name="a.odt"):
        with zipfile.ZipFile(self.dir / name, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("content.xml", f"<office:document-content {ODF}><office:body><office:text>{body}"
                                      "</office:text></office:body></office:document-content>")
        return self.dir / name


class Pictures(Base):
    def bbox(self, html):
        """The rectangle of the picture in the PDF (points), and the colours found on the rendered pages."""
        out = self.doc(self.write("a.html", html), "pdf")
        boxes, colours = [], set()
        with pymupdf.open(out) as d:
            for page in d:
                boxes += [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
                pix = page.get_pixmap()
                for rgb in pix.color_count(colors=True):
                    r, g, b = rgb[:3]
                    if r > 200 and g < 60 and b < 60:
                        colours.add("red")
                    if g > 200 and r < 60 and b < 60:
                        colours.add("lime")
            page_rect = d[0].rect
        self.assertTrue(boxes, html[:40])
        for box in boxes:
            self.assertIn(box, page_rect + (42, 42, -42, -42), f"{box} outside the margins")
        return boxes, colours

    def test_wide_and_tall_pictures_fit_the_page(self):
        wide, tall = picture(2000, 500), picture(300, 3000)
        for html in (f'<p><img src="{wide}"></p>', f'<ul><li><img src="{wide}"></li></ul>',
                     f'<blockquote><img src="{wide}"></blockquote>', f'<p><img src="{wide}" width="1500"></p>',
                     f'<table border="1" cellpadding="4"><tr><td><img src="{wide}"></td></tr></table>',
                     f'<p><img src="{tall}"></p>',
                     f'<table border="1" cellpadding="4"><tr><td><img src="{tall}"></td></tr></table>'):
            boxes, colours = self.bbox(html)
            self.assertEqual(colours, {"red", "lime"}, html[:60])
            ratio = 4 if "width" in html or boxes[0].width > boxes[0].height else 0.1
            self.assertAlmostEqual(boxes[0].width / boxes[0].height, ratio, delta=ratio / 50)

    def test_small_picture_keeps_its_size(self):
        (box,), _ = self.bbox(f'<p><img src="{picture(200, 100)}"></p>')
        self.assertAlmostEqual(box.width, 150, delta=1)  # 200 px at 96 dpi
        self.assertAlmostEqual(box.height, 75, delta=1)

    def test_other_outputs_keep_the_original_size(self):
        import docx

        out = self.doc(self.write("a.html", f'<img src="{picture(2000, 500)}" width="2000" height="500">'), "docx")
        self.assertEqual(docx.Document(str(out)).inline_shapes[0].width, 2000 * 9525)


class Delimiter(Base):
    def rows(self, text):
        return json.loads(table_conv._csv_to_json(text, []))

    def test_comma_inside_a_header_name(self):
        self.assertEqual(self.rows("Nom, prénom;Age\nDupont, Jean;42\n"), [{"Nom, prénom": "Dupont, Jean", "Age": "42"}])

    def test_the_rows_decide(self):
        self.assertEqual(self.rows("a,b,c;d\n1;2\n3;4\n"), [{"a,b,c": "1", "d": "2"}, {"a,b,c": "3", "d": "4"}])

    def test_normal_files_unchanged(self):
        self.assertEqual(self.rows("a;b\n1,5;2,5\n"), [{"a": "1,5", "b": "2,5"}])
        self.assertEqual(self.rows('a,b\n"x;y",2\n'), [{"a": "x;y", "b": "2"}])
        self.assertEqual(self.rows("a, b\n1, 2\n"), [{"a": "1", " b": " 2"}])
        self.assertEqual(self.rows("a,b\n1\n"), [{"a": "1", "b": ""}])
        self.assertEqual(self.rows("name\nDupont; Jean\nx\n"), [{"name": "Dupont; Jean"}, {"name": "x"}])
        with self.assertRaisesRegex(RuntimeError, "at least one row"):
            self.rows("a;b\n")


class Huge(Base):
    def test_too_many_cells_are_refused_both_ways(self):
        n = int(table_conv.MAX_CELLS ** 0.5) + 2
        csv_text = ",".join(f"c{i}" for i in range(n)) + "\n" + "1\n" * n
        with self.assertRaisesRegex(RuntimeError, "cells"):
            table_conv._csv_to_json(csv_text, [])
        data = [{f"k{i}": 1} for i in range(n)]
        with self.assertRaisesRegex(RuntimeError, "cells"):
            table_conv._json_to_csv(json.dumps(data), [])

    def test_repeated_spaces_are_capped(self):
        out = doc_conv._odt_html(self.odt('<text:p>a<text:s text:c="30000000"/>b</text:p>'))
        self.assertEqual(out.count("&nbsp;"), doc_conv.MAX_SPACES)
        many = f'<text:s text:c="{doc_conv.MAX_SPACES}"/>' * (doc_conv.MAX_ODT_SPACES // doc_conv.MAX_SPACES + 2)
        with self.assertRaisesRegex(RuntimeError, "spaces"):
            doc_conv._odt_html(self.odt(f"<text:p>{many}</text:p>"))

    def odt_table(self, cols, rows, count=1):
        cell = (f'<table:table-cell table:number-columns-spanned="{cols}" table:number-rows-spanned="{rows}">'
                "<text:p>x</text:p></table:table-cell>")
        return self.odt(f"<table:table>{f'<table:table-row>{cell}</table:table-row>' * count}</table:table>")

    def docx_table(self, span, count=1):
        import docx
        from docx.oxml import parse_xml
        from docx.oxml.ns import nsdecls

        d = docx.Document()
        row = f'<w:tr><w:tc><w:tcPr><w:gridSpan w:val="{span}"/></w:tcPr><w:p/></w:tc></w:tr>'
        d.element.body.insert(0, parse_xml(f'<w:tbl {nsdecls("w")}>{row * count}</w:tbl>'))
        d.save(str(self.dir / "a.docx"))
        return self.dir / "a.docx"

    def test_huge_spans_are_capped(self):
        out = doc_conv._odt_html(self.odt_table(30_000_000, 30_000_000))
        self.assertIn(f'colspan="{doc_conv.MAX_SPAN}"', out)
        self.assertNotIn("rowspan", out)  # the table has one row
        self.assertIn(f'colspan="{doc_conv.MAX_SPAN}"', doc_conv._docx_html(self.docx_table(30_000_000)))

    def test_a_big_table_without_spans_passes(self):
        doc_conv._check_grid(doc_conv.MAX_GRID, 10, doc_conv.MAX_GRID * 10)

    def test_spans_cannot_build_a_huge_grid(self):
        count = doc_conv.MAX_GRID // doc_conv.MAX_SPAN + 1
        with self.assertRaisesRegex(RuntimeError, "table"):
            doc_conv._odt_html(self.odt_table(doc_conv.MAX_SPAN, 1, count))
        with self.assertRaisesRegex(RuntimeError, "table"):
            doc_conv._docx_html(self.docx_table(doc_conv.MAX_SPAN, count))


class Control(Base):
    def test_control_characters_in_every_output(self):
        src = self.write("a.txt", "avant\x0capr\u00e8s \x01\x0b\x1b fin \U0001F600\nsuite")
        import docx

        text = "\n".join(p.text for p in docx.Document(str(self.doc(src, "docx"))).paragraphs)
        for word in ("avant", "après", "fin \U0001F600", "suite"):
            self.assertIn(word, text)
        self.assertNotIn("avantaprès", text)
        with zipfile.ZipFile(self.doc(src, "odt")) as z:
            xml = etree.fromstring(z.read("content.xml"))  # must be well formed
        texts = ["".join(xml.itertext())]
        for fmt_id in ("html", "rtf"):
            texts.append(doc_conv.load(self.doc(src, fmt_id)).toPlainText())
        for out in texts:
            for word in ("avant", "après", "fin \U0001F600", "suite"):
                self.assertIn(word, out)


class Nested(Base):
    def test_nested_table_is_written_once(self):
        def row(x):
            return f"<table:table-row><table:table-cell>{x}</table:table-cell></table:table-row>"

        inner = f"<table:table>{row('<text:p>dedans</text:p>')}</table:table>"
        out = doc_conv._odt_html(self.odt(
            f"<table:table><table:table-header-rows>{row('<text:p>titre</text:p>')}</table:table-header-rows>"
            f"<table:table-row-group><table:table-rows>{row(inner)}</table:table-rows></table:table-row-group></table:table>"))
        self.assertEqual((out.count("titre"), out.count("dedans"), out.count("<tr>")), (1, 1, 3))


if __name__ == "__main__":
    unittest.main()
