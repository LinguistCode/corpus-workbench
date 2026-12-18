#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
End-to-end test of an installed Windows app (also runs on other systems against a staged or
checked-out app, with the current interpreter). Uses only the standard library.

    <app>\\python\\python.exe -E -s -X utf8 smoke_test.py --app <install folder>

It starts the app as the Start-menu shortcut does, but without a window (--server-only), with a
fresh configuration folder, and goes through what a user does on the Corpora page:
  - the demo corpus was copied on first start and can be searched;
  - spaCy builds an English corpus (2 worker processes: multiprocessing in the bundled Python)
    and a French one from text files with a metadata table;
  - a Sketch Engine vertical file is imported without the inverted index, which is then added;
  - compare_indexes runs on it, and it is re-annotated with spaCy; unitok is installed from a
    downloaded archive;
  - a failing build reports its error; rename, delete; Quit stops the app.
Exit code 0 if everything worked.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path

H = {"X-Corpus-App": "1", "Content-Type": "application/json"}
VERT = """<doc filename="Bush/2001/a.txt">
<s>
We\tPP\twe-d
fear\tVVP\tfear-v
nothing\tNN\tnothing-n
<g/>
.\tSENT\t.-x
</s>
</doc>
<doc filename="Obama/2009/b.txt">
<s>
Fear\tNN\tfear-n
is\tVBZ\tbe-v
here\tRB\there-a
<g/>
.\tSENT\t.-x
</s>
</doc>
"""


class App:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"

    def call(self, path, body=None, method=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, headers=H if headers is None else headers,
                                     method=method or ("POST" if data is not None else "GET"))
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(text)
            except ValueError:
                return e.code, {"text": text}

    def ok(self, path, body=None, method=None, **kw):
        code, res = self.call(path, body, method, **kw)
        if code != 200:
            raise AssertionError(f"{method or 'POST' if body is not None else 'GET'} {path}: {code} {res}")
        return res

    def job(self, path, body, timeout=900):
        j = self.ok(path, body)
        t = time.time()
        while time.time() - t < timeout:
            j = self.ok(f"/api/manage/jobs/{j['id']}")
            if j["status"] not in ("queued", "running"):
                return j
            time.sleep(0.5)
        raise AssertionError(f"job {j['title']} did not finish in {timeout} s")


def check(cond, what):
    if not cond:
        raise AssertionError(what)
    print(f"  ok  {what}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def multipart(files):
    boundary = uuid.uuid4().hex
    body = io.BytesIO()
    for name, data in files:
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                   "Content-Type: application/octet-stream\r\n\r\n".encode())
        body.write(data + b"\r\n")
    body.write(f"--{boundary}--\r\n".encode())
    return body.getvalue(), {"X-Corpus-App": "1", "Content-Type": f"multipart/form-data; boundary={boundary}"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True, help="installed app folder (holds Lexidion.pyw)")
    p.add_argument("--unitok", type=Path, help="a unitok folder to zip and install (tests/fake_tools/unitok)")
    a = p.parse_args()
    py = a.app / "python" / "python.exe"
    if not py.exists():
        py = Path(sys.executable)
    tmp = Path(tempfile.mkdtemp(prefix="cw-smoke-"))
    cfg = tmp / "config"
    port = free_port()
    print(f"Starting {a.app} on port {port} with {py}", flush=True)
    proc = subprocess.Popen([str(py), "-E", "-s", "-X", "utf8", str(a.app / "Lexidion.pyw"), "--server-only",
                             "--config", str(cfg), "--port", str(port)], cwd=a.app)
    app = App(port)
    try:
        t = time.time()
        while True:
            try:
                st = app.ok("/api/manage")
                break
            except (OSError, AssertionError):
                if proc.poll() is not None or time.time() - t > 120:
                    raise AssertionError("the app did not start; log:\n" + _log(cfg))
                time.sleep(0.5)
        print(f"Started in {time.time() - t:.1f} s", flush=True)
        check(st["desktop"] and st["enabled"], "desktop mode with corpus management")
        check(st["models"] == {"spacy": True, "en": True, "fr": True, "usas": {"en": True, "fr": True}},
              "spaCy, both models and the PyMUSAS models bundled")
        corpora = {c["id"]: c for c in app.ok("/api/corpora")["corpora"]}
        demo = corpora.get("us-presidents-demo")
        check(demo is not None and demo["docs"] == 83 and demo["inverted_index"], "demo corpus copied on first start")
        k = app.ok("/api/kwic", {"corpus": "us-presidents-demo", "query": "terrorism", "qtype": "simple"})
        check(k["total"] > 0, f"demo corpus searchable ({k['total']} hits for terrorism)")
        req = urllib.request.Request(app.base + "/api/kwic.xlsx", headers=H, method="POST", data=json.dumps(
            {"corpus": "us-presidents-demo", "query": "terrorism", "qtype": "simple"}).encode("utf-8"))
        with urllib.request.urlopen(req, timeout=60) as r:
            book = r.read()
        with zipfile.ZipFile(io.BytesIO(book)) as z:       # written by openpyxl, bundled with the app
            wbx, sheet1 = z.read("xl/workbook.xml").decode("utf-8"), z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        check('name="Concordance"' in wbx and 'name="Parameters"' in wbx and sheet1.count("<row ") == k["total"] + 1,
              "concordance exported as an Excel workbook")
        info = app.ok("/api/info?corpus=us-presidents-demo")
        check([s["name"] for s in info["subcorpora"]] == ["president: Bush", "president: Obama"], "demo subcorpora")

        texts = tmp / "textes"
        for rel, txt in {"Bush/2001-01-20_inaugural.txt": "The God-fearing people fear nothing. We will win.\n",
                         "Obama/2009_speech.txt": "Fear is here. “Hope” is stronger — always.\n",
                         "Obama/2010_speech.txt": "Yes, we can.\n"}.items():
            (texts / rel).parent.mkdir(parents=True, exist_ok=True)
            (texts / rel).write_text(txt, encoding="utf-8")
        meta = tmp / "métadonnées.csv"
        meta.write_text("file,party\n2001-01-20_inaugural.txt,R\n2009_speech.txt,D\n2010_speech.txt,D\n", encoding="utf-8")
        app.ok("/api/manage/settings", {"n_process": 2}, "PUT")
        j = app.job("/api/manage/build", {"source": "text", "input": str(texts), "name": "Présidents EN",
                                         "metadata": str(meta), "folder_attr": "president", "language": "en"})
        check(j["status"] == "done", f"spaCy English build with 2 processes ({j['elapsed']} s) {j['error'] or ''}")
        info = app.ok("/api/info?corpus=presidents-en")
        check(info["docs"] == 3 and info["language"] == "en" and info["name"] == "Présidents EN", "English corpus info")
        check({a["name"] for a in info["doc_attrs"]} >= {"president", "party", "year", "date"}, "metadata attributes")
        k = app.ok("/api/kwic", {"corpus": "presidents-en", "query": "God-fearing", "qtype": "word"})
        check(k["total"] == 1, "hyphenated word kept whole")
        j = app.job("/api/manage/semtags", {"corpus": "presidents-en"})
        check(j["status"] == "done", f"semantic tags with 2 processes {j['error'] or ''}")
        k = app.ok("/api/kwic", {"corpus": "presidents-en", "query": '[lc="fear" & sem="E5-"]', "qtype": "cql"})
        check(k["total"] == 2, f"semantic tags searchable ({k['total']} hits for fear as E5-: Fear/shock; "
                               "the verb in 'fear nothing' and the noun in 'Fear is here')")

        fr = tmp / "fr"
        fr.mkdir()
        (fr / "a.txt").write_text("Le président a-t-il peur ? C'est l'homme du Nord-Est.\n", encoding="utf-8")
        j = app.job("/api/manage/build", {"source": "text", "input": str(fr), "name": "Français", "language": "fr"})
        check(j["status"] == "done", f"spaCy French build {j['error'] or ''}")
        info = app.ok("/api/info?corpus=francais")
        check(info["language"] == "fr" and info["sentences"] == 2, "French corpus: language and sentences")

        vert = tmp / "export.vert"
        vert.write_text(VERT, encoding="utf-8")
        j = app.job("/api/manage/build", {"source": "vertical", "input": str(vert), "name": "SkE",
                                         "folder_attr": "president,year", "inverted_index": False})
        check(j["status"] == "done", f"vertical import {j['error'] or ''}")
        check(not {c["id"]: c for c in app.ok("/api/corpora")["corpora"]}["ske"]["inverted_index"],
              "imported without the inverted index")
        j = app.job("/api/manage/invindex", {"corpus": "ske"})
        check(j["status"] == "done", "inverted index added")
        check({c["id"]: c for c in app.ok("/api/corpora")["corpora"]}["ske"]["inverted_index"], "inverted index listed")
        j = app.job("/api/manage/compare", {"corpus": "ske", "reference": str(vert)})
        log = app.ok(f"/api/manage/jobs/{j['id']}")["log"]
        check(j["status"] == "done" and any("100.00%" in ln for ln in log), "compare_indexes")
        j = app.job("/api/manage/reannotate", {"corpus": "ske", "name": "SkE spaCy", "annotation": "spacy"})
        res = j.get("result") or {}
        check(j["status"] == "done" and res.get("old", {}).get("n_docs") == res.get("new", {}).get("n_docs"),
              f"re-annotation of the import with spaCy {j['error'] or ''}")
        check(app.ok("/api/info?corpus=ske-spacy")["model"] == "en_core_web_sm", "re-annotated corpus info")

        bad = tmp / "empty.vert"
        bad.write_text("<doc>\n</doc>\n", encoding="utf-8")
        j = app.job("/api/manage/build", {"source": "vertical", "input": str(bad), "name": "SkE", "replace": "ske"})
        check(j["status"] == "failed" and j["error"] == "No tokens found", "failed rebuild reports its error")
        check({c["id"]: c for c in app.ok("/api/corpora")["corpora"]}["ske"]["tokens"] == 8, "old index kept")

        if a.unitok:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for f in a.unitok.rglob("*"):
                    if f.is_file() and "__pycache__" not in f.parts:
                        z.write(f, "unitok-4.0/" + f.relative_to(a.unitok).as_posix())
            raw, hdr = multipart([("unitok-4.0.zip", buf.getvalue())])
            r = app.ok("/api/manage/tools", raw=raw, headers=hdr)
            check(r["unitok"]["ok"], "unitok installed from a downloaded archive")

        app.ok("/api/manage/corpora/francais", {"name": "Corpus français"}, "PUT")
        check(any(c["name"] == "Corpus français" for c in app.ok("/api/corpora")["corpora"]), "rename")
        app.ok("/api/manage/corpora/francais", method="DELETE", raw=b"", headers={"X-Corpus-App": "1"})
        check("francais" not in {c["id"] for c in app.ok("/api/corpora")["corpora"]}, "delete")
        check(not (cfg / "data" / "corpora" / "francais").exists(), "deleted folder removed")

        code, _ = app.call("/api/corpora", headers={"Host": "attacker.example"})
        check(code == 403, "requests for another host refused")
        code, _ = app.call("/api/manage/quit", raw=b"", headers={})
        check(code == 403, "quit refused without the app header")
        app.ok("/api/manage/quit", raw=b"", headers={"X-Corpus-App": "1"})
        check(proc.wait(60) == 0, "quit stops the app")
    except BaseException:
        print("---- app log ----\n" + _log(cfg), flush=True)
        raise
    finally:
        if proc.poll() is None:
            proc.kill()
    print("SMOKE TEST PASSED", flush=True)


def _log(cfg: Path) -> str:
    try:
        return (cfg / "logs" / "app.log").read_text(encoding="utf-8", errors="replace")[-20000:]
    except OSError:
        return "(no log)"


if __name__ == "__main__":
    main()
