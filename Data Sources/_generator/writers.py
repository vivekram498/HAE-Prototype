# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Minimal, dependency-free writers for .docx, .xlsx and .pdf sample files."""
import zipfile
from xml.sax.saxutils import escape

# ----------------------------------------------------------------------------------------- DOCX
_DOCX_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""
_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="{main}"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""
_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""
_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="28"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="24"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Small"><w:name w:val="Small"/><w:basedOn w:val="Normal"/><w:rPr><w:i/><w:sz w:val="18"/><w:color w:val="666666"/></w:rPr></w:style>
</w:styles>"""


def _core(title, author, modified_by, created, modified, extra=""):
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title>{escape(title)}</dc:title><dc:creator>{escape(author)}</dc:creator><cp:lastModifiedBy>{escape(modified_by)}</cp:lastModifiedBy>{extra}
<dcterms:created xsi:type="dcterms:W3CDTF">{created}T09:00:00Z</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">{modified}T15:30:00Z</dcterms:modified>
</cp:coreProperties>"""


def _app(app):
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>{app}</Application></Properties>"""


def _run(text, bold=False, italic=False, color=None):
    rpr = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:color w:val="{color}"/>' if color else "")
    return f'<w:r>{"<w:rPr>" + rpr + "</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _rich(text):
    """**bold** segments inside a line."""
    parts = text.split("**")
    return "".join(_run(p, bold=(i % 2 == 1)) for i, p in enumerate(parts) if p)


def _para(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{_rich(text)}</w:p>"


def _table(rows):
    border = '<w:top w:val="single" w:sz="4" w:color="999999"/><w:left w:val="single" w:sz="4" w:color="999999"/>' \
             '<w:bottom w:val="single" w:sz="4" w:color="999999"/><w:right w:val="single" w:sz="4" w:color="999999"/>' \
             '<w:insideH w:val="single" w:sz="4" w:color="999999"/><w:insideV w:val="single" w:sz="4" w:color="999999"/>'
    out = f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{border}</w:tblBorders></w:tblPr>'
    for i, r in enumerate(rows):
        out += "<w:tr>" + "".join(f"<w:tc><w:p>{_run(str(c), bold=(i == 0))}</w:p></w:tc>" for c in r) + "</w:tr>"
    return out + "</w:tbl><w:p/>"


def docx(path, title, blocks, author="Unknown", modified_by=None, created="2026-01-01", modified=None, keywords=""):
    """blocks: list of (kind, value): ('title'|'h1'|'h2'|'p'|'bullet'|'small', str) or ('table', rows)."""
    body = ""
    for kind, val in blocks:
        if kind == "table":
            body += _table(val)
        elif kind == "bullet":
            body += _para("• " + val)
        else:
            body += _para(val, {"title": "Title", "h1": "Heading1", "h2": "Heading2", "small": "Small", "p": None}[kind])
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           f'{body}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
           '</w:body></w:document>')
    kw = f"<cp:keywords>{escape(keywords)}</cp:keywords>" if keywords else ""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _DOCX_CT)
        z.writestr("_rels/.rels", _RELS.format(main="word/document.xml"))
        z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", _STYLES)
        z.writestr("docProps/core.xml", _core(title, author, modified_by or author, created, modified or created, kw))
        z.writestr("docProps/app.xml", _app("Microsoft Office Word"))


# ----------------------------------------------------------------------------------------- XLSX
def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def xlsx(path, title, sheets, author="Unknown", modified_by=None, created="2026-01-01", modified=None):
    """sheets: list of (name, rows). Numbers stay numbers; row 0 is bold."""
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    wb_sheets, wb_rels = "", ""
    files = {}
    for i, (name, rows) in enumerate(sheets, 1):
        ct.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        wb_sheets += f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        wb_rels += f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        xml_rows = ""
        for r, row in enumerate(rows, 1):
            cells = ""
            for c, v in enumerate(row):
                ref = f"{_col(c)}{r}"
                style = ' s="1"' if r == 1 else ""
                if v is None or v == "":
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cells += f'<c r="{ref}"{style}><v>{v}</v></c>'
                else:
                    cells += f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
            xml_rows += f'<row r="{r}">{cells}</row>'
        widths = "<cols>" + "".join(f'<col min="{k + 1}" max="{k + 1}" width="{w}" customWidth="1"/>'
                                    for k, w in enumerate([max(10, min(60, max(len(str(row[k])) if k < len(row) and row[k] is not None else 0 for row in rows) + 2))
                                                           for k in range(max(len(r) for r in rows))])) + "</cols>"
        files[f"xl/worksheets/sheet{i}.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                                               f'{widths}<sheetData>{xml_rows}</sheetData></worksheet>')
    ct.append("</Types>")
    rels_main = _RELS.format(main="xl/workbook.xml")
    wb_rels += f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
              '</styleSheet>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "".join(ct))
        z.writestr("_rels/.rels", rels_main)
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets>{wb_sheets}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{wb_rels}</Relationships>')
        z.writestr("xl/styles.xml", styles)
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr("docProps/core.xml", _core(title, author, modified_by or author, created, modified or created))
        z.writestr("docProps/app.xml", _app("Microsoft Excel"))


# ----------------------------------------------------------------------------------------- PDF
def _pdf_text(s):
    s = s.replace("→", "->").replace("≥", ">=").replace("’", "'").replace("“", '"').replace("”", '"')
    b = s.encode("cp1252", errors="replace")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _wrap(text, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return lines


def pdf(path, title, blocks, author="Unknown", created="2026-01-01", modified=None, footer=""):
    """blocks like docx(); tables are rendered in Courier. US Letter pages."""
    lines = []  # (font, size, text, gap_before)
    for kind, val in blocks:
        if kind == "title":
            lines.append(("F2", 16, val, 0))
        elif kind == "h1":
            lines.append(("F2", 13, val, 10))
        elif kind == "h2":
            lines.append(("F2", 11, val, 6))
        elif kind in ("p", "bullet", "small"):
            txt = ("• " + val) if kind == "bullet" else val
            txt = txt.replace("**", "")
            size = 8 if kind == "small" else 10
            for i, l in enumerate(_wrap(txt, 100 if size == 10 else 120)):
                lines.append(("F1", size, ("   " + l) if (kind == "bullet" and i) else l, 4 if i == 0 else 0))
        elif kind == "table":
            widths = [max(len(str(r[c])) for r in val) + 2 for c in range(len(val[0]))]
            for i, r in enumerate(val):
                lines.append(("F3" if i else "F4", 8.5, "".join(str(c).ljust(widths[k]) for k, c in enumerate(r)), 4 if i == 0 else 0))
    pages, cur, y = [], [], 740
    for font, size, txt, gap in lines:
        lead = size * 1.35 + gap
        if y - lead < 60:
            pages.append(cur)
            cur, y = [], 740
        y -= lead
        cur.append((font, size, txt, y))
    pages.append(cur)

    objs = []

    def add(b):
        objs.append(b)
        return len(objs)

    fonts = {"F1": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"),
             "F2": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"),
             "F3": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"),
             "F4": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")}
    pages_id = len(objs) + 1 + 2 * len(pages)
    kids = []
    for pn, pg in enumerate(pages, 1):
        stream = b""
        for font, size, txt, yy in pg:
            stream += b"BT /" + font.encode() + b" " + str(size).encode() + b" Tf 56 " + f"{yy:.1f}".encode() + b" Td (" + _pdf_text(txt) + b") Tj ET\n"
        foot = f"{footer}   Page {pn} of {len(pages)}".strip()
        stream += b"BT /F1 7 Tf 56 30 Td (" + _pdf_text(foot) + b") Tj ET\n"
        cid = add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream")
        res = " ".join(f"/{k} {v} 0 R" for k, v in fonts.items())
        kids.append(add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] /Contents {cid} 0 R /Resources << /Font << {res} >> >> >>".encode()))
    assert len(objs) + 1 == pages_id
    add(f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode())
    cat = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    d = lambda s: s.replace("-", "")
    info = add(b"<< /Title (" + _pdf_text(title) + b") /Author (" + _pdf_text(author) + b") /CreationDate (D:" + d(created).encode() +
               b"090000) /ModDate (D:" + d(modified or created).encode() + b"153000) /Producer (Sample generator) >>")
    out = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root {cat} 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    open(path, "wb").write(out)
