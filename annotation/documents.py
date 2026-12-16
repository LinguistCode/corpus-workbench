"""The text of a document file, as a list of paragraphs, for build_corpus.py.

Formats
  .txt          UTF-8 (a byte-order mark is removed); one paragraph per non-empty line.
  .docx         Word: the paragraphs of the main text, tables included (one paragraph per cell
                paragraph), in document order. Headers, footers, footnotes, comments and deleted
                text (tracked changes) are left out; a line break inside a paragraph starts a new one.
  .pptx         PowerPoint: the text of each slide's shapes, slide by slide, in the presentation's
                order; one paragraph per text paragraph. Speaker notes are left out.
  .xlsx         Excel: every cell holding text (not numbers, dates or formulas' numeric results),
                sheet by sheet in the workbook's order, row by row; one paragraph per cell.
  .pdf          the text layer of each page (pypdf, layout mode), in page order. A paragraph ends
                where the vertical gap between two lines is larger than the line spacing; the
                lines of a paragraph are joined with a space. Running headers and footers, page
                numbers and footnotes are part of the text layer and are kept; scanned pages without
                a text layer give no text (no OCR); end-of-line hyphenation is left as it is.
  .html, .htm   a saved web page: its text, without scripts, styles, navigation, headers and
                footers (see annotation/web.py); the <main> or <article> element when there is one.

The Office formats are read from their XML (ECMA-376), without any other library.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

SUFFIXES = (".txt", ".docx", ".pptx", ".xlsx", ".pdf", ".html", ".htm")

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SPACES = re.compile(r"[ \t  -​  　]+")


def document_files(folder: Path) -> list[Path]:
    """The documents in a folder and its sub-folders, sorted (Office's ~$ lock files left out)."""
    return sorted(p for p in Path(folder).rglob("*")
                  if p.is_file() and p.suffix.lower() in SUFFIXES and not p.name.startswith("~$"))


def paragraphs(path: Path) -> list[str]:
    """The non-empty paragraphs of a document. A .txt file gives its non-empty lines, stripped and
    otherwise unchanged (as before other formats were read: an index of .txt files must not change);
    the other formats have whitespace runs collapsed to one space and soft hyphens removed."""
    ext = Path(path).suffix.lower()
    if ext == ".txt":
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        return [ln.strip() for ln in text.splitlines() if ln.strip()]
    if ext == ".docx":
        raw = _docx(path)
    elif ext == ".pptx":
        raw = _pptx(path)
    elif ext == ".xlsx":
        raw = _xlsx(path)
    elif ext == ".pdf":
        raw = _pdf(path)
    elif ext in (".html", ".htm"):
        from .web import html_text
        raw = html_text(Path(path).read_bytes())["paragraphs"]
    else:
        raise ValueError(f"Unsupported file type: {path}")
    return [p for p in (clean(x) for x in raw) if p]


def clean(s: str) -> str:
    return _SPACES.sub(" ", s.replace("­", "")).strip()


# --------------------------------------------------------------------------- Office files
def _xml(zf: zipfile.ZipFile, name: str):
    return ET.fromstring(zf.read(name))


def _rels(zf: zipfile.ZipFile, part: str) -> dict:
    """Relationship id -> target part (a path inside the package) for one part."""
    p = PurePosixPath(part)
    rels = p.parent / "_rels" / (p.name + ".rels")
    if str(rels) not in zf.namelist():
        return {}
    out = {}
    for r in _xml(zf, str(rels)).iter(PR + "Relationship"):
        t = r.get("Target", "")
        if r.get("TargetMode") == "External":
            continue
        target = PurePosixPath(t.lstrip("/")) if t.startswith("/") else p.parent / t
        parts = []
        for x in target.parts:           # resolve ../
            if x == "..":
                parts and parts.pop()
            elif x != ".":
                parts.append(x)
        out[r.get("Id")] = "/".join(parts)
    return out


MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_SKIP = {W + "del", W + "moveFrom", MC_FALLBACK}   # deleted text; the fallback copy of a drawing


def _docx_block(e, out: list):
    """The paragraphs inside e (the body, a table cell, a text box), in document order."""
    for ch in e:
        if ch.tag == W + "p":
            lines, boxes = [""], []
            _docx_runs(ch, lines, boxes)
            out += lines
            for box in boxes:                      # text boxes anchored in the paragraph: after it
                _docx_block(box, out)
        elif ch.tag not in _SKIP:
            _docx_block(ch, out)


def _docx_runs(e, lines: list, boxes: list):
    for ch in e:
        tag = ch.tag
        if tag == W + "t":
            lines[-1] += ch.text or ""
        elif tag == W + "tab":
            lines[-1] += " "
        elif tag in (W + "br", W + "cr"):
            if ch.get(W + "type") in (None, "textWrapping"):
                lines.append("")
        elif tag == W + "noBreakHyphen":
            lines[-1] += "-"
        elif tag == W + "txbxContent":
            boxes.append(ch)
        elif tag not in _SKIP:
            _docx_runs(ch, lines, boxes)


def _docx(path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        body = _xml(zf, "word/document.xml").find(W + "body")
        out: list[str] = []
        if body is not None:
            _docx_block(body, out)
        return out


def _slide_order(zf) -> list[str]:
    pres = "ppt/presentation.xml"
    rels = _rels(zf, pres)
    ids = _xml(zf, pres).find(P + "sldIdLst")
    if ids is None:
        return []
    return [rels[s.get(R + "id")] for s in ids.findall(P + "sldId") if s.get(R + "id") in rels]


def _pptx(path) -> list[str]:
    out = []
    with zipfile.ZipFile(path) as zf:
        for slide in _slide_order(zf):
            root = _xml(zf, slide)
            for p in root.iter(A + "p"):
                lines, cur = [], []
                for e in p:
                    if e.tag in (A + "r", A + "fld"):
                        t = e.find(A + "t")
                        cur.append(t.text or "" if t is not None else "")
                    elif e.tag == A + "br":
                        lines.append("".join(cur))
                        cur = []
                lines.append("".join(cur))
                out += lines
    return out


def _xlsx(path) -> list[str]:
    out = []
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in _xml(zf, "xl/sharedStrings.xml").findall(S + "si"):
                shared.append("".join(t.text or "" for t in si.iter(S + "t")
                                      if not _in_phonetic(si, t)))
        book = "xl/workbook.xml"
        rels = _rels(zf, book)
        sheets = _xml(zf, book).find(S + "sheets")
        for sh in (sheets.findall(S + "sheet") if sheets is not None else []):
            part = rels.get(sh.get(R + "id"))
            if not part or part not in names:
                continue
            for c in _xml(zf, part).iter(S + "c"):
                t = c.get("t")
                if t == "s":
                    v = c.find(S + "v")
                    if v is not None and v.text is not None and v.text.strip().isdigit() and int(v.text) < len(shared):
                        out += shared[int(v.text)].splitlines()
                elif t == "inlineStr":
                    out += "".join(x.text or "" for x in c.iter(S + "t")).splitlines()
                elif t == "str":                 # a formula whose result is text
                    v = c.find(S + "v")
                    if v is not None and v.text:
                        out += v.text.splitlines()
    return out


def _in_phonetic(si, t) -> bool:
    """Japanese phonetic guides (<rPh>) are not part of the cell's text."""
    for rph in si.findall(S + "rPh"):
        if any(x is t for x in rph.iter(S + "t")):
            return True
    return False


# --------------------------------------------------------------------------- PDF
def _pdf(path) -> list[str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("Reading PDF files needs the pypdf package (pip install pypdf)") from None
    out = []
    reader = PdfReader(str(path))
    for page in reader.pages:
        try:        # layout mode: a vertical gap between two blocks of text is an empty line
            text = page.extract_text(extraction_mode="layout") or ""
        except Exception:  # noqa: BLE001 - pypdf's layout mode fails on some pages
            text = page.extract_text() or ""
        para = []
        for line in text.splitlines():
            if line.strip():
                para.append(line.strip())
            elif para:
                out.append(" ".join(para))
                para = []
        if para:
            out.append(" ".join(para))
    return out
