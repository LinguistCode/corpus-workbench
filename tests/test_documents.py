"""Documents other than .txt (annotation/documents.py) and web pages (annotation/web.py): the text
read from Word, PowerPoint, Excel, PDF and HTML files, the download of pages (depth 1, robots.txt,
same site), build_corpus.py with such sources, and the Corpora page's endpoints."""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures" / "documents"
FAKE = Path(__file__).resolve().parent / "fake_tools"
sys.path.insert(0, str(ROOT))
from annotation import documents, web  # noqa: E402

H = {"X-Corpus-App": "1"}
HAS_PDF = importlib.util.find_spec("pypdf") is not None
POSIX = pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")


# --------------------------------------------------------------------------- Office and PDF files
# made by tests/fixtures/documents/make_fixtures.py with python-docx, python-pptx, openpyxl and
# LibreOffice (PDF)
def test_docx():
    assert documents.paragraphs(FIX / "novel.docx") == [
        "Les Misérables", "Victor Hugo wrote this novel in exile. It was published in 1862.",
        "First line", "second line after a tab.",                       # a line break; a tab
        "Cell A1", "Cell B1", "Cell A2", "Cell B2",                     # the table, cell by cell
        "Après le tableau, une phrase en français : « déjà vu ».",
        "This long paragraph wraps over several lines of the page, so that the text layer of the PDF has one "
        "line per printed line, and the reader must join them again into one paragraph with a space between "
        "the lines, as it was written in the document before it was printed.",
        "A paragraph on the second page."]                              # no header, no footer


def test_pptx():
    assert documents.paragraphs(FIX / "talk.pptx") == [
        "Corpus linguistics", "Frequency and dispersion", "Collocations and keywords",
        "Second slide", "A text box on slide two."]                     # no speaker notes


def test_xlsx():
    # text cells only, sheet by sheet, row by row: no numbers, dates or formulas without a text result
    assert documents.paragraphs(FIX / "survey.xlsx") == [
        "id", "answer", "score", "I liked the course very much.", "Too long, but useful.", "Second sheet text."]


@pytest.mark.skipif(not HAS_PDF, reason="pypdf not installed")
def test_pdf():
    paras = documents.paragraphs(FIX / "novel.pdf")
    # the running header and footer are in the text layer of each page
    assert paras.count("HEADER TEXT") == 2 and paras.count("FOOTER TEXT") == 2
    body = [p for p in paras if p not in ("HEADER TEXT", "FOOTER TEXT")]
    # the wrapped paragraph is joined again; a heading close to its paragraph is not separated
    assert body == [
        "Les Misérables Victor Hugo wrote this novel in exile. It was published in 1862.",
        "First line second line after a tab.", "Cell A1 Cell B1", "Cell A2 Cell B2",
        "Après le tableau, une phrase en français : « déjà vu ».",
        documents.paragraphs(FIX / "novel.docx")[9], "A paragraph on the second page."]


W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
       'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" ' \
       'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" ' \
       'xmlns:v="urn:schemas-microsoft-com:vml"'


def docx_with(body: str, path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W_NS}><w:body>{body}</w:body></w:document>')
    return path


def test_docx_tracked_changes_text_boxes_and_hyphens(tmp_path):
    body = (
        # a deletion (tracked change) is left out, an insertion kept
        '<w:p><w:r><w:t xml:space="preserve">Kept </w:t></w:r><w:del><w:r><w:delText>deleted </w:delText></w:r></w:del>'
        '<w:ins><w:r><w:t>inserted</w:t></w:r></w:ins></w:p>'
        # a text box: Word writes it twice (DrawingML, and a VML fallback): read once, after its paragraph
        '<w:p><w:r><w:t>Anchor</w:t></w:r><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:txbx>'
        '<w:txbxContent><w:p><w:r><w:t>In the box</w:t></w:r></w:p></w:txbxContent></wps:txbx></w:drawing></mc:Choice>'
        '<mc:Fallback><w:pict><v:textbox><w:txbxContent><w:p><w:r><w:t>In the box</w:t></w:r></w:p></w:txbxContent>'
        '</v:textbox></w:pict></mc:Fallback></mc:AlternateContent></w:r><w:r><w:t xml:space="preserve"> text</w:t></w:r></w:p>'
        # non-breaking hyphen, soft hyphen, page break (not a line break), field instruction
        '<w:p><w:r><w:t>God</w:t><w:noBreakHyphen/><w:t>fearing ex­ample</w:t><w:br w:type="page"/>'
        '<w:instrText>PAGE</w:instrText><w:t xml:space="preserve"> end</w:t></w:r></w:p>'
        '<w:p/><w:p><w:r><w:t xml:space="preserve">   </w:t></w:r></w:p>')
    assert documents.paragraphs(docx_with(body, tmp_path / "x.docx")) == [
        "Kept inserted", "Anchor text", "In the box", "God-fearing example end"]


def test_document_files_and_errors(tmp_path):
    for n in ("a.txt", "b.DOCX", "c.pdf", "~$b.docx", "d.csv", "sub/e.html", "sub/f.htm", "g.doc"):
        (tmp_path / n).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / n).write_bytes(b"x")
    assert [p.relative_to(tmp_path).as_posix() for p in documents.document_files(tmp_path)] == \
        ["a.txt", "b.DOCX", "c.pdf", "sub/e.html", "sub/f.htm"]
    with pytest.raises(zipfile.BadZipFile):
        documents.paragraphs(tmp_path / "b.DOCX")
    (tmp_path / "t.txt").write_bytes("﻿Line one\r\n\r\n  Line two \t \n".encode("utf-8"))
    assert documents.paragraphs(tmp_path / "t.txt") == ["Line one", "Line\u00a0two"]
    # inside a line, a .txt keeps its white space as it is (spaCy indexes the runs), as before .docx etc.
    (tmp_path / "u.txt").write_text("We  fear\tnothing.\n", encoding="utf-8")
    assert documents.paragraphs(tmp_path / "u.txt") == ["We  fear\tnothing."]


# --------------------------------------------------------------------------- HTML
PAGE = b"""<!DOCTYPE html><html lang="fr-FR"><head><meta charset="iso-8859-1">
<title> Le  titre </title><meta property="article:published_time" content="2024-03-05T10:00:00Z">
<style>p { color: red }</style><script>var x = "<p>no</p>";</script></head>
<body><header><a href="/">Accueil</a> Menu</header><nav><a href="/a">A</a></nav>
<main><h1>Titre</h1><p>Premi\xe8re <b>phrase</b>, suite.<br>Deuxi\xe8me ligne.</p>
<div hidden>cach\xe9</div><span aria-hidden="true">icon</span>
<ul><li>un</li><li>deux</ul><pre>ligne 1
  ligne 2</pre><p>Lien <a href="b.html#x">b</a> &amp; fin &eacute;</p></main>
<aside>Pub</aside><footer>Pied</footer></body></html>"""


def test_html_text():
    r = web.html_text(PAGE)                           # charset from <meta>
    assert r["title"] == "Le titre" and r["lang"] == "fr" and r["date"] == "2024-03-05"
    assert r["paragraphs"] == ["Titre", "Première phrase, suite.", "Deuxième ligne.", "un", "deux", "ligne 1",
                               "ligne 2", "Lien b & fin é"]
    assert r["links"] == ["/", "/a", "b.html#x"]
    # without <main>: the <article> elements; without either: the body
    a = web.html_text(b"<body><p>Out</p><article><p>In</p></article><article>Two</article></body>")
    assert a["paragraphs"] == ["In", "Two"]
    b = web.html_text("<body><h1>Only</h1><p>café</p><p>x<p>y</body>".encode("utf-8"), "utf-8")
    assert b["paragraphs"] == ["Only", "café", "x", "y"] and b["title"] == "Only" and b["date"] == ""
    # a header's charset wins over a wrong <meta>
    c = web.html_text('<meta charset="ascii"><p>été</p>'.encode("utf-8"), "utf-8")
    assert c["paragraphs"] == ["été"]


def test_html_file(tmp_path):
    (tmp_path / "p.html").write_bytes(PAGE)
    assert documents.paragraphs(tmp_path / "p.html")[1] == "Première phrase, suite."


def test_normalise_url():
    n = web.normalise_url
    assert n("example.org") == "https://example.org/"
    assert n("HTTP://Example.ORG/a?b=1#c") == "http://example.org/a?b=1"
    assert n("mailto:x@y.z") is None and n("ftp://x/y") is None and n("") is None and n("javascript:void(0)") is None
    assert n("example.org:8080/x") == "https://example.org:8080/x" and n("not a url") is None
    assert n("http://x:99999/") is None


# --------------------------------------------------------------------------- download
class Site:
    """A local web site: path -> (status, content type, body, extra headers)."""

    def __init__(self, pages):
        self.pages, self.hits = pages, []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site.hits.append((self.path, self.headers.get("User-Agent")))
                status, ctype, body, extra = site.pages.get(self.path, (404, "text/plain", b"not found", {}))
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                for k, v in extra.items():
                    self.send_header(k, v.replace("{base}", site.base))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


def html(body, title=""):
    return 200, "text/html; charset=utf-8", f"<html><head><title>{title}</title></head><body>{body}</body></html>", {}


@pytest.fixture()
def sites(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    other = Site({"/x.html": html("<p>Other site.</p>")})
    main = Site({
        "/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /private\n", {}),
        "/": html(f'<main><p>Home page text.</p><a href="/a.html">A</a> <a href="b.html#top">B</a> '
                  f'<a href="/a.html">A again</a> <a href="/private/p.html">P</a> <a href="/doc.pdf">PDF</a> '
                  f'<a href="/img">img</a> <a href="/old">old</a> <a href="/same">same</a> '
                  f'<a href="{other.base}/x.html">other</a> <a href="mailto:a@b.c">mail</a></main>', "Home"),
        "/a.html": html('<p>Page A.</p><a href="/c.html">C</a>', "A"),
        "/b.html": html("<p>Page B.</p>", "B"),
        "/c.html": html("<p>Page C (depth 2).</p>"),
        "/private/p.html": html("<p>Private.</p>"),
        "/img": (200, "image/png", b"\x89PNG", {}),
        "/old": (301, "text/html", b"", {"Location": "{base}/b.html"}),
        "/same": html("<p>Page B.</p>"),
        "/listed-private": html("<p>Listed.</p>"),
    })
    yield main, other
    main.close()
    other.close()


def test_fetch_depth_0(sites):
    s, _ = sites
    pages = web.fetch([s.base + "/", s.base + "/b.html", s.base + "/missing"], depth=0, delay=0, log=lambda m: None)
    assert [p["url"] for p in pages] == [s.base + "/", s.base + "/b.html"]
    assert pages[0]["title"] == "Home" and pages[0]["paragraphs"][0] == "Home page text." and pages[0]["depth"] == 0
    assert all(ua.startswith("CorpusWorkbench/") for _, ua in s.hits)
    assert "/robots.txt" not in [h for h, _ in s.hits]           # the listed pages are fetched as asked


def test_fetch_depth_1(sites):
    s, other = sites
    log = []
    pages = web.fetch([s.base + "/"], depth=1, delay=0, log=log.append)
    # same site only, in link order, once each; robots.txt respected; not HTML skipped; a redirect
    # to a page already kept, and a page with the same text, are kept once; no depth 2
    assert [(p["url"].replace(s.base, ""), p["depth"]) for p in pages] == [("/", 0), ("/a.html", 1), ("/b.html", 1)]
    assert not other.hits
    hits = [h for h, _ in s.hits]
    assert "/private/p.html" not in hits and "/c.html" not in hits and "/doc.pdf" not in hits
    assert any("robots.txt" in m for m in log) and any("not a web page" in m for m in log)
    assert any("same text" in m for m in log)
    # max_pages
    assert len(web.fetch([s.base + "/"], depth=1, max_pages=2, delay=0, log=lambda m: None)) == 2


def test_fetch_listed_page_ignores_robots(sites):
    s, _ = sites
    s.pages["/private/listed.html"] = html("<p>Listed private page.</p>")
    pages = web.fetch([s.base + "/private/listed.html"], delay=0, log=lambda m: None)
    assert len(pages) == 1


def test_robots_denied_on_403(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    s = Site({"/robots.txt": (403, "text/plain", b"no", {}), "/": html('<p>Home.</p><a href="/a">a</a>'),
              "/a": html("<p>A.</p>")})
    try:
        pages = web.fetch([s.base + "/"], depth=1, delay=0, log=lambda m: None)
        assert [p["url"] for p in pages] == [s.base + "/"]
    finally:
        s.close()


def test_delay_between_requests(sites):
    import time
    s, _ = sites
    t = time.monotonic()
    web.fetch([s.base + "/a.html", s.base + "/b.html"], delay=0.3, log=lambda m: None)
    assert time.monotonic() - t >= 0.3


def test_write_pages(tmp_path, sites):
    s, _ = sites
    pages = web.fetch([s.base + "/", s.base + "/a.html"], delay=0, log=lambda m: None)
    csv_path = web.write_pages(pages, tmp_path / "src")
    assert sorted(p.name for p in (tmp_path / "src").iterdir()) == ["metadata.csv", "page0001.txt", "page0002.txt"]
    assert (tmp_path / "src" / "page0002.txt").read_text(encoding="utf-8") == "Page A.\nC\n"
    import csv
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    assert rows[1]["url"] == s.base + "/a.html" and rows[1]["title"] == "A" and rows[1]["site"] == s.base[7:]


# --------------------------------------------------------------------------- build_corpus.py
def run_build(*args):
    return subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), *map(str, args)], capture_output=True,
                          text=True, timeout=300, env={**os.environ, "NO_PROXY": "127.0.0.1,localhost",
                                                       "no_proxy": "127.0.0.1,localhost"})


TT = ["--pipeline", "treetagger", "--language", "en", "--treetagger", FAKE / "treetagger", "--unitok", FAKE / "unitok",
      "--no-inverted-index"]


@POSIX
def test_build_from_office_files(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for f in ("novel.docx", "talk.pptx", "survey.xlsx"):
        (src / f).write_bytes((FIX / f).read_bytes())
    (src / "broken.docx").write_bytes(b"not a zip")
    (src / "notes.txt").write_text("A plain text file.\n", encoding="utf-8")
    (src / "meta.csv").write_text("file,kind\nnovel.docx,novel\ntalk,slides\n", encoding="utf-8")
    out = tmp_path / "c" / "index"
    r = run_build("--input", src, "--output", out, "--metadata", src / "meta.csv", *TT)
    assert r.returncode == 0, r.stderr
    assert "could not read broken.docx" in r.stderr
    docs = json.loads((out / "docs.json").read_text(encoding="utf-8"))
    assert [d["file"] for d in docs] == ["broken.docx", "notes.txt", "novel.docx", "survey.xlsx", "talk.pptx"]
    assert docs[2]["kind"] == "novel" and docs[4]["kind"] == "slides"   # CSV matched with or without extension
    from app.corpus import Corpus
    from annotation.reconstruct import IndexText
    c = Corpus(out.parent)
    assert int(c.doc_len[0]) == 0
    assert IndexText(out).text(2).split("\n")[0] == "Les Misérables"


@POSIX
def test_build_from_web_pages(tmp_path, sites):
    s, _ = sites
    urls = tmp_path / "urls.txt"
    urls.write_text(f"# a comment\n{s.base}/\n\n", encoding="utf-8")
    out = tmp_path / "w" / "index"
    r = run_build("--urls", urls, "--depth", "1", "--delay", "0", "--output", out, "--name", "Web", *TT)
    assert r.returncode == 0, r.stderr
    docs = json.loads((out / "docs.json").read_text(encoding="utf-8"))
    assert [(d["file"], d["url"].replace(s.base, ""), d["depth"]) for d in docs] == \
        [("page0001.txt", "/", "0"), ("page0002.txt", "/a.html", "1"), ("page0003.txt", "/b.html", "1")]
    assert docs[0]["title"] == "Home" and "year" not in docs[0]
    assert (out / "sources" / "pages" / "metadata.csv").is_file() and (out / "sources" / "pages" / "page0001.txt").is_file()
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "web" and meta["web_depth"] == 1
    assert run_build("--urls", urls, "--metadata", urls, "--output", out, *TT).returncode != 0


# --------------------------------------------------------------------------- Corpora page
@pytest.fixture()
def client(tmp_path):
    for k in ("CORPUS_DESKTOP", "CORPUS_PASSWORD"):
        os.environ.pop(k, None)
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(tmp_path / "cfg"), CORPUS_JOBS="1")
    import app.main as m
    m = importlib.reload(m)
    with TestClient(m.app) as c:
        yield c, data, tmp_path
    for k in ("CORPUS_JOBS", "CORPUS_CONFIG"):
        os.environ.pop(k, None)


def wait(c, job, timeout=300):
    import time
    t = time.time()
    while time.time() - t < timeout:
        j = c.get(f"/api/manage/jobs/{job['id']}").json()
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.1)
    raise AssertionError(job)


def test_inspect_counts_types(client):
    c, data, tmp = client
    src = tmp / "src"
    (src / "a").mkdir(parents=True)
    for n in ("x.txt", "a/y.docx", "a/z.htm", "a/w.html", "v.csv"):
        (src / n).write_bytes(b"x")
    r = c.post("/api/manage/inspect", json={"kind": "text", "path": str(src)}, headers=H).json()
    assert r["files"] == 4 and r["types"] == {"docx": 1, "html": 2, "txt": 1} and r["depth"] == 1


def test_web_build_validation(client):
    c, _, tmp = client
    r = c.post("/api/manage/build", json={"source": "web", "input": "https://example.org\nnot a url at all",
                                          "name": "W"}, headers=H)
    assert r.status_code == 400 and "Not a web address" in r.json()["detail"]
    r = c.post("/api/manage/build", json={"source": "web", "input": "   ", "name": "W"}, headers=H)
    assert r.status_code == 400
    r = c.post("/api/manage/build", json={"source": "web", "input": "https://example.org", "name": "W",
                                          "metadata": str(tmp / "m.csv")}, headers=H)
    assert r.status_code == 400 and "metadata" in r.json()["detail"]
    r = c.post("/api/manage/build", json={"source": "web", "input": "https://example.org", "name": "W",
                                          "depth": 2}, headers=H)
    assert r.status_code == 422


@POSIX
def test_web_build_job(client, sites):
    c, data, tmp = client
    s, _ = sites
    c.put("/api/manage/settings", json={"treetagger": str(FAKE / "treetagger"), "unitok": str(FAKE / "unitok")},
          headers=H)
    r = c.post("/api/manage/build", json={"source": "web", "input": f"{s.base}/\n{s.base}/b.html", "name": "Web pages",
                                          "annotation": "treetagger", "depth": 0}, headers=H)
    assert r.status_code == 200, r.text
    j = wait(c, r.json())
    assert j["status"] == "done", j["log"]
    assert "2 web pages" in j["title"]
    info = c.get("/api/info?corpus=web-pages").json()
    assert info["docs"] == 2
    assert (data / "corpora" / "web-pages" / "index" / "sources" / "urls.txt").read_text() == f"{s.base}/\n{s.base}/b.html\n"
