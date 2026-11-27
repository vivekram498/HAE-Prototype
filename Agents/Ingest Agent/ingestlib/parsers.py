# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Deterministic layout parsing (no models): HTML, Confluence storage XHTML, DOCX, PDF, XLSX, CSV -> blocks.

Block kinds:
  ("h", level, text) · ("p", text) · ("li", ordered, text) · ("table", rows) · ("panel", kind, text) · ("task", done, text)
Removed material (hidden text, comments, page footers) is returned separately in `removed`, never silently dropped.
"""
import csv
import io
import re
import zipfile
import zlib
from html.parser import HTMLParser
from xml.etree import ElementTree as ET


class ParseError(Exception):
    pass


def _clean(s):
    return re.sub(r"\s+", " ", s).strip()


# ============================================================================ HTML / Confluence storage
WHITE = re.compile(r"color\s*:\s*(#fff\b|#ffffff\b|white\b|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))", re.I)


class _Html(HTMLParser):
    BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "div", "ac:task-body"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.removed = [], []
        self.buf, self.stack, self.lists = [], [], []
        self.table, self.row, self.cell = None, None, None
        self.hidden_depth, self.hidden_buf = 0, []
        self.param_name, self.panel, self.task_done = None, None, None
        self.skip_param = 0

    # -- helpers
    def _flush(self, kind=None):
        text = _clean("".join(self.buf))
        self.buf = []
        if not text:
            return
        if self.cell is not None:
            self.cell.append(text)
            return
        if kind and kind.startswith("h") and kind[1:].isdigit():
            self.blocks.append(("h", int(kind[1]), text))
        elif kind == "li":
            self.blocks.append(("li", bool(self.lists and self.lists[-1] == "ol"), text))
        elif kind == "task":
            self.blocks.append(("task", self.task_done == "complete", text))
        elif self.panel:
            self.blocks.append(("panel", self.panel, text))
        else:
            self.blocks.append(("p", text))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.hidden_depth:
            self.hidden_depth += 1
            return
        if WHITE.search(a.get("style", "") or ""):
            self._flush()
            self.hidden_depth = 1
            return
        if tag in ("ul", "ol"):
            self._flush()
            self.lists.append(tag)
        elif tag == "table":
            self._flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag in ("strong", "b"):
            self.buf.append("**")
        elif tag in ("em", "i"):
            self.buf.append("*")
        elif tag == "code":
            self.buf.append("`")
        elif tag == "br":
            self.buf.append(" ")
        elif tag == "ac:structured-macro":
            name = a.get("ac:name", "")
            self._flush()
            if name in ("info", "note", "warning", "tip"):
                self.panel = name
        elif tag == "ac:parameter":
            self.param_name = a.get("ac:name", "")
            self._flush()
            self.skip_param += 1
        elif tag == "ac:task-status":
            self.skip_param += 1
            self.param_name = "task-status"
        elif tag in self.BLOCK or tag.startswith("h"):
            self._flush()

    def handle_endtag(self, tag):
        if self.hidden_depth:
            self.hidden_depth -= 1
            if self.hidden_depth == 0:
                text = _clean("".join(self.hidden_buf))
                if text:
                    self.removed.append(("hidden_text", text))
                self.hidden_buf = []
            return
        if tag == "ac:parameter":
            text = _clean("".join(self.buf))
            self.buf = []
            self.skip_param -= 1
            if self.param_name == "title" and text:
                self.blocks.append(("h", 3, text))
            self.param_name = None
        elif tag == "ac:task-status":
            self.task_done = _clean("".join(self.buf))
            self.buf = []
            self.skip_param -= 1
        elif tag == "ac:task-body":
            self._flush("task")
        elif tag == "ac:structured-macro":
            self._flush()
            self.panel = None
        elif tag in ("strong", "b"):
            self.buf.append("**")
        elif tag in ("em", "i"):
            self.buf.append("*")
        elif tag == "code":
            self.buf.append("`")
        elif tag in ("td", "th") and self.row is not None:
            self._flush()
            self.row.append(" ".join(self.cell or []))
            self.cell = None
        elif tag == "tr" and self.table is not None and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            if self.table:
                self.blocks.append(("table", self.table))
            self.table = None
        elif tag in ("ul", "ol"):
            self._flush("li")
            if self.lists:
                self.lists.pop()
        elif tag == "li":
            self._flush("li")
        elif tag.startswith("h") and tag[1:].isdigit():
            self._flush(tag)
        elif tag in self.BLOCK:
            self._flush()

    def handle_data(self, data):
        if self.hidden_depth:
            self.hidden_buf.append(data)
        else:
            self.buf.append(data)

    def handle_comment(self, data):
        if _clean(data):
            self.removed.append(("html_comment", _clean(data)))


def parse_html(data):
    p = _Html()
    try:
        p.feed(data.decode("utf-8"))
        p.close()
        p._flush()
    except Exception as e:  # noqa: BLE001 - any parser failure is a parse failure
        raise ParseError(f"html: {e}") from e
    return p.blocks, p.removed


# ============================================================================ DOCX
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def parse_docx(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        root = ET.fromstring(z.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ParseError(f"docx: {e}") from e
    body = root.find(f"{W}body")
    blocks = []
    level = {"Title": 1, "Heading1": 2, "Heading2": 3, "Heading3": 4}

    def ptext(p):
        out = []
        for r in p.iter(f"{W}r"):
            t = "".join(x.text or "" for x in r.iter(f"{W}t"))
            bold = r.find(f"{W}rPr/{W}b") is not None
            out.append(f"**{t}**" if bold and t.strip() else t)
        return _clean("".join(out))

    for el in body:
        if el.tag == f"{W}p":
            style = el.find(f"{W}pPr/{W}pStyle")
            style = style.get(f"{W}val") if style is not None else ""
            t = ptext(el)
            if not t:
                continue
            if style in level:
                blocks.append(("h", level[style], t.replace("**", "")))
            elif t.startswith("• "):
                blocks.append(("li", False, t[2:]))
            elif style == "Small":
                blocks.append(("p", f"*{t}*"))
            else:
                blocks.append(("p", t))
        elif el.tag == f"{W}tbl":
            rows = [[ptext(tc).replace("**", "") for tc in tr.findall(f"{W}tc")] for tr in el.findall(f"{W}tr")]
            if rows:
                blocks.append(("table", rows))
    return blocks, []


# ============================================================================ PDF (text operators, Flate supported)
def _pdf_str(s):
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):  # backslash
            n = s[i + 1]
            esc = {0x6E: 10, 0x72: 13, 0x74: 9, 0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
            if n in esc:
                out.append(esc[n])
                i += 2
                continue
            if 0x30 <= n <= 0x37:
                j = i + 1
                while j < len(s) and j < i + 4 and 0x30 <= s[j] <= 0x37:
                    j += 1
                out.append(int(s[i + 1:j], 8) & 0xFF)
                i = j
                continue
            i += 1
            continue
        out.append(c)
        i += 1
    return out.decode("cp1252", errors="replace")


def parse_pdf(data):
    if not data.startswith(b"%PDF"):
        raise ParseError("pdf: missing header")
    objs = {int(m.group(1)): m.group(2) for m in re.finditer(rb"(\d+) 0 obj\s*(.*?)\s*endobj", data, re.S)}
    if not objs:
        raise ParseError("pdf: no objects")
    basefont = {k: re.search(rb"/BaseFont\s*/([\w\-]+)", v).group(1).decode() for k, v in objs.items() if b"/BaseFont" in v}
    pages = [k for k, v in objs.items() if re.search(rb"/Type\s*/Page\b", v)]
    lines = []
    for pg in pages:
        d = objs[pg]
        fmap = {m.group(1).decode(): basefont.get(int(m.group(2)), "") for m in re.finditer(rb"/(\w+)\s+(\d+) 0 R", d.split(b"/Font", 1)[-1])}
        cm = re.search(rb"/Contents\s+(\d+) 0 R", d)
        if not cm:
            continue
        cobj = objs.get(int(cm.group(1)), b"")
        sm = re.search(rb"stream\r?\n(.*?)\r?\nendstream", cobj, re.S)
        if not sm:
            continue
        stream = sm.group(1)
        if b"/FlateDecode" in cobj:
            try:
                stream = zlib.decompress(stream)
            except zlib.error as e:
                raise ParseError(f"pdf: bad stream: {e}") from e
        font, size, y = "", 10.0, 0.0
        for tok in re.finditer(rb"/(\w+)\s+([\d.]+)\s+Tf|([\d.\-]+)\s+([\d.\-]+)\s+Td|\(((?:\\.|[^\\)])*)\)\s*Tj", stream, re.S):
            if tok.group(1):
                font, size = fmap.get(tok.group(1).decode(), ""), float(tok.group(2))
            elif tok.group(3):
                y = float(tok.group(4))
            else:
                lines.append((font, size, y, _pdf_str(tok.group(5))))
    blocks, removed, table = [], [], []

    def end_table():
        if table:
            blocks.append(("table", [re.split(r"\s{2,}", r.strip()) for r in table]))
            table.clear()

    para = []

    def end_para():
        if para:
            text = _clean(" ".join(para))
            blocks.append(("li", False, text[2:]) if text.startswith("• ") else ("p", text))
            para.clear()

    for font, size, y, txt in lines:
        if size <= 7.5 and y < 45:
            removed.append(("page_footer", _clean(txt)))
            continue
        if font.startswith("Courier"):
            end_para()
            table.append(txt)
            continue
        end_table()
        if "Bold" in font and size >= 11:
            end_para()
            blocks.append(("h", 1 if size >= 15 else 2 if size >= 12.5 else 3, _clean(txt)))
        elif txt.startswith("• ") or (para and para[-1].endswith((".", ":", "\"")) and not txt.startswith("   ")):
            end_para()
            para.append(txt.strip())
        else:
            para.append(txt.strip())
    end_para()
    end_table()
    if not blocks:
        raise ParseError("pdf: no text found (scanned image?)")
    return blocks, removed


# ============================================================================ XLSX / CSV
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def parse_xlsx(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(t.text or "" for t in si.iter(f"{S}t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(f"{S}si")]
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ParseError(f"xlsx: {e}") from e
    target = {r.get("Id"): r.get("Target") for r in rels}
    blocks = []
    for sh in wb.find(f"{S}sheets"):
        path = "xl/" + target[sh.get(f"{R}id")].lstrip("/").replace("xl/", "")
        root = ET.fromstring(z.read(path))
        rows = []
        for r in root.iter(f"{S}row"):
            cells = {}
            for c in r.findall(f"{S}c"):
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                t = c.get("t")
                if t == "inlineStr":
                    v = "".join(x.text or "" for x in c.iter(f"{S}t"))
                elif t == "s":
                    v = shared[int(c.find(f"{S}v").text)]
                else:
                    v = c.find(f"{S}v").text if c.find(f"{S}v") is not None else ""
                cells[col] = v
            if cells:
                width = max(sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(k))) for k in cells)
                rows.append([cells.get(_colname(i), "") for i in range(width)])
        blocks.append(("h", 2, sh.get("name")))
        if rows:
            blocks.append(("table", rows))
    return blocks, []


def _colname(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_csv(data):
    try:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8"))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise ParseError(f"csv: {e}") from e
    if not rows:
        raise ParseError("csv: empty")
    return [("table", rows)], []


PARSERS = {"html": parse_html, "xhtml": parse_html, "docx": parse_docx, "pdf": parse_pdf, "xlsx": parse_xlsx, "csv": parse_csv}


def parse_layout(boundary, fmt, data):
    boundary.use("parse_layout")
    if fmt not in PARSERS:
        raise ParseError(f"no parser for {fmt}")
    return PARSERS[fmt](data)


# ============================================================================ sections + markdown
def _md_table(rows):
    width = max(len(r) for r in rows)
    rows = [[str(c).replace("|", "\\|") for c in r] + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def render(blocks):
    out = []
    for b in blocks:
        k = b[0]
        if k == "h":
            out.append("#" * min(6, b[1] + 1) + " " + b[2])
        elif k == "p":
            out.append(b[1])
        elif k == "li":
            out.append(("1. " if b[1] else "- ") + b[2])
        elif k == "table":
            out.append(_md_table(b[1]))
        elif k == "panel":
            out.append(f"> **{b[1].capitalize()}:** {b[2]}")
        elif k == "task":
            out.append(f"- [{'x' if b[1] else ' '}] {b[2]}")
    md, prev = "", None
    for line, b in zip(out, blocks):
        joiner = "\n" if prev in ("li", "task") and b[0] in ("li", "task") else "\n\n"
        md += (joiner if md else "") + line
        prev = b[0]
    return md


def split_by_structure(boundary, blocks, title):
    boundary.use("split_by_structure")
    sections, cur = [], {"heading": title, "level": 0, "blocks": []}
    for b in blocks:
        if b[0] == "h":
            if cur["blocks"] or cur["level"]:
                sections.append(cur)
            cur = {"heading": b[2], "level": b[1], "blocks": []}
        else:
            cur["blocks"].append(b)
    sections.append(cur)
    return [s for s in sections if s["blocks"] or s["level"]]


# ============================================================================ signals (deterministic)
EDITOR = re.compile(r"\b(todo|remove before|\(delete\)|delete before|do not forward|not sure if|double check|waiting on)\b", re.I)
PLACEHOLDER = re.compile(r"\{\{\s*\w+\s*\}\}")


def detect_signals(boundary, blocks, removed):
    boundary.use("detect_signals")
    text = "\n".join(str(b[-1]) if b[0] != "table" else "\n".join(" ".join(r) for r in b[1]) for b in blocks)
    everything = text + "\n" + "\n".join(t for _, t in removed)
    injection_hits = sorted({p.pattern for p in boundary.injection if p.search(everything)})
    return {
        "hidden_text_removed": sum(1 for k, _ in removed if k == "hidden_text"),
        "html_comments_removed": sum(1 for k, _ in removed if k == "html_comment"),
        "page_footers_removed": sum(1 for k, _ in removed if k == "page_footer"),
        "editor_notes": len(EDITOR.findall(text)),
        "template_placeholders": len(PLACEHOLDER.findall(text)),
        "tables": sum(1 for b in blocks if b[0] == "table"),
        "injection_patterns_matched": len(injection_hits),
    }, injection_hits
