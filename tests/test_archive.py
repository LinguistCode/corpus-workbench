# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable corpus archives (app/archive.py, corpus_archive.py, the Corpora page's import and the
export endpoint): exact round trip, and refusal of unsafe or damaged archives before anything
is written."""
from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import archive  # noqa: E402
from app.archive import ArchiveError  # noqa: E402

H = {"X-Corpus-App": "1"}


def corpus(tmp_path) -> Path:
    d = write_index(tmp_path / "src" / "rand", random_docs(12), "Random ü")
    (d / "schema.json").write_text(json.dumps({"attributes": {"speaker": {"label": "Speaker"}}, "version": 1}), "utf-8")
    (d / "subcorpora.json").write_text(json.dumps([{"id": "s1", "name": "A", "filters": {"speaker": ["A"]}}]), "utf-8")
    (d / "excluded.json").write_text(json.dumps({"files": {"A/2000_000.txt": "duplicate"}}), "utf-8")
    (d / "coding").mkdir()
    (d / "coding" / "abc123.json").write_text(json.dumps({"id": "abc123", "lines": []}), "utf-8")
    (d / "coding" / "notes.txt").write_text("not a project", "utf-8")
    from app.invindex import build
    build(d / "index", quiet=True)
    (d / "index" / "sources").mkdir()
    (d / "index" / "sources" / "x.txt").write_text("kept beside the index, not archived", "utf-8")
    return d


def export(d: Path) -> bytes:
    buf = io.BytesIO()
    archive.write_archive(d, buf)
    return buf.getvalue()


def members(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


def make_zip(path: Path, files: dict[str, bytes], manifest: dict | None = None, extra: list | None = None,
             manifest_name: str = archive.MANIFEST, **mf) -> Path:
    """An archive holding `files`, with a manifest listing them (or `manifest`); `extra` adds
    (ZipInfo, bytes) members that the manifest does not list."""
    if manifest is None:
        manifest = {"archive_format": 1, "index_format": 1, "app_version": "test", "corpus": {"name": "x"},
                    "files": [{"path": n, "size": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                              for n, b in files.items()], **mf}
    with zipfile.ZipFile(path, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
        for info, b in extra or []:
            z.writestr(info, b)
        z.writestr(manifest_name, json.dumps(manifest))
    return path


def valid_files(tmp_path) -> dict[str, bytes]:
    m = members(export(corpus(tmp_path)))
    return {n: b for n, b in m.items() if n not in (archive.MANIFEST, archive.README)}


def refused(tmp_path, zpath, match):
    idx, extras = tmp_path / "out" / "index", tmp_path / "out" / "extras"
    with pytest.raises(ArchiveError, match=match):
        archive.import_archive(zpath, idx, extras)
    assert not idx.exists(), "the index folder must be removed"
    assert not extras.exists() or not any(p.is_file() for p in extras.rglob("*"))
    assert not (tmp_path / "evil.json").exists() and not (tmp_path / "out" / "evil.json").exists()


# ------------------------------------------------------------------------------------ export
def test_archive_contents(tmp_path):
    d = corpus(tmp_path)
    data = export(d)
    m = members(data)
    attrs = json.loads((d / "index" / "meta.json").read_text("utf-8"))["attrs"]
    want = {"index/meta.json", "index/docs.json", "index/ws.npy", "index/sent.npy", "index/doc_starts.npy",
            *(f"index/{a}.npy" for a in attrs), *(f"index/{a}.lex.json" for a in attrs),
            "schema.json", "subcorpora.json", "excluded.json", "coding/abc123.json", archive.MANIFEST, archive.README}
    assert set(m) == want          # no inverted index, no sources/, no stray file in coding/
    man = json.loads(m[archive.MANIFEST])
    assert man["archive_format"] == archive.ARCHIVE_FORMAT and man["index_format"] == 1
    assert man["corpus"]["name"] == "Random ü" and man["corpus"]["n_docs"] == 13
    for f in man["files"]:
        assert f["size"] == len(m[f["path"]]) and f["sha256"] == hashlib.sha256(m[f["path"]]).hexdigest()
        assert m[f["path"]] == (d / f["path"]).read_bytes()
    assert {f["path"] for f in man["files"]} == want - {archive.MANIFEST, archive.README}
    assert "Random ü" in m[archive.README].decode("utf-8")


def test_round_trip(tmp_path):
    d = corpus(tmp_path)
    z = tmp_path / "a.zip"
    z.write_bytes(export(d))
    info = archive.inspect_archive(z)
    assert info["name"] == "Random ü" and info["n_docs"] == 13 and info["coding_projects"] == 1
    assert info["subcorpora"] and info["schema"] and info["excluded"]
    out = tmp_path / "dst" / "copy"
    meta = archive.import_archive(z, out / "index", out, name="Copy")
    assert meta["name"] == "Copy" and meta["archive"]["name"] == "Random ü" and meta["archive"]["file"] == "a.zip"
    for p in (d / "index").iterdir():
        if p.suffix == ".npy" and ".inv" not in p.name or p.name.endswith(".lex.json") or p.name == "docs.json":
            assert (out / "index" / p.name).read_bytes() == p.read_bytes(), p.name
    for n in ("schema.json", "subcorpora.json", "excluded.json", "coding/abc123.json"):
        assert (out / n).read_bytes() == (d / n).read_bytes()
    src_meta = json.loads((d / "index" / "meta.json").read_text("utf-8"))
    assert {k: v for k, v in meta.items() if k not in ("name", "archive")} == {k: v for k, v in src_meta.items() if k != "name"}
    from app.corpus import Corpus
    a, b = Corpus(d), Corpus(out)
    assert a.N == b.N and a.docs == b.docs and a.excluded.tolist() == b.excluded.tolist()
    assert [s["name"] for s in b.subcorpora] == ["A"]
    with pytest.raises(ArchiveError, match="not empty"):
        archive.import_archive(z, out / "index", out)


def test_archive_written_before_the_rename(tmp_path):
    """Archives written by version 1.3.1 or earlier hold corpus-workbench.json: still imported."""
    z = make_zip(tmp_path / "old.zip", valid_files(tmp_path), manifest_name=archive.LEGACY_MANIFEST)
    assert archive.MANIFEST not in zipfile.ZipFile(z).namelist()
    out = tmp_path / "out"
    meta = archive.import_archive(z, out / "index", out)
    assert meta["n_docs"] == 13 and (out / "index" / "meta.json").exists()


def test_cli_round_trip(tmp_path):
    d = corpus(tmp_path)
    z = tmp_path / "c.zip"
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "corpus_archive.py"), *map(str, a)],  # noqa: E731
                                    capture_output=True, text=True, timeout=300)
    r = run("export", d, z)
    assert r.returncode == 0, r.stderr
    assert z.is_file() and not z.with_name("c.zip.part").exists()
    r = run("import", z, "--output", tmp_path / "x" / "index")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "x" / "subcorpora.json").is_file() and (tmp_path / "x" / "index" / "word.inv.npy").is_file()
    assert json.loads((tmp_path / "x" / "index" / "meta.json").read_text("utf-8"))["name"] == "Random ü"
    bad = make_zip(tmp_path / "bad.zip", {"../evil.json": b"{}"})
    r = run("import", bad, "--output", tmp_path / "y" / "index")
    assert r.returncode != 0 and "Refused" in r.stderr and not (tmp_path / "y" / "index").exists()


# ------------------------------------------------------------------------------------ refusals
@pytest.mark.parametrize("name", ["../evil.json", "index/../../evil.json", "/tmp/evil.json", "C:/evil.json",
                                  "index\\..\\..\\evil.json", "index//word.npy", "./index/word.npy",
                                  "index/sub/word.npy", "evil.json", "index/word.exe", "coding/ABC.json",
                                  "index/con.json", "index/LPT1.npy"])
def test_unsafe_names(tmp_path, name):
    files = valid_files(tmp_path)
    files[name] = b"{}"
    refused(tmp_path, make_zip(tmp_path / "z.zip", files), "Refused")


def test_member_not_in_manifest_or_missing(tmp_path):
    files = valid_files(tmp_path)
    good = make_zip(tmp_path / "ok.zip", files)
    man = json.loads(members(good.read_bytes())[archive.MANIFEST])
    refused(tmp_path, make_zip(tmp_path / "a.zip", {**files, "coding/zzz999.json": b"{}"}, manifest=man),
            "not listed")
    less = dict(files)
    del less["index/ws.npy"]
    refused(tmp_path, make_zip(tmp_path / "b.zip", less, manifest=man), "incomplete: index/ws.npy")
    no_meta = {k: v for k, v in files.items() if k != "index/meta.json"}
    refused(tmp_path, make_zip(tmp_path / "c.zip", no_meta), "no index")


def test_symlink_and_encrypted_members(tmp_path):
    files = valid_files(tmp_path)
    for flag, match in (("link", "symbolic link"), ("crypt", "encrypted")):
        info = zipfile.ZipInfo("coding/aaa111.json")
        if flag == "link":
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
        target = b"/etc/passwd"
        mf = {"path": "coding/aaa111.json", "size": len(target), "sha256": hashlib.sha256(target).hexdigest()}
        man = {"archive_format": 1, "index_format": 1, "files": [
            *({"path": n, "size": len(b), "sha256": hashlib.sha256(b).hexdigest()} for n, b in files.items()), mf]}
        z = make_zip(tmp_path / f"{flag}.zip", files, manifest=man, extra=[(info, target)])
        if flag == "crypt":     # zipfile cannot write encrypted members: set the flag in both headers
            raw = bytearray(z.read_bytes())
            name = info.filename.encode()
            for sig, flag_at, name_at in ((b"PK\x03\x04", 6, 30), (b"PK\x01\x02", 8, 46)):
                k = raw.find(sig + b"")
                while k >= 0 and raw[k + name_at:k + name_at + len(name)] != name:
                    k = raw.find(sig, k + 1)
                raw[k + flag_at] |= 0x1
            z.write_bytes(bytes(raw))
        refused(tmp_path, z, match)


def test_duplicates(tmp_path):
    files = valid_files(tmp_path)
    with pytest.warns(UserWarning):
        z = make_zip(tmp_path / "d.zip", files, extra=[(zipfile.ZipInfo("index/ws.npy"), files["index/ws.npy"])])
    refused(tmp_path, z, "twice")
    man = json.loads(members(make_zip(tmp_path / "ok.zip", files).read_bytes())[archive.MANIFEST])
    first = next(f for f in man["files"] if f["path"] == "index/word.npy")
    man["files"].append({**first, "path": "index/Word.npy"})     # the same file on Windows
    refused(tmp_path, make_zip(tmp_path / "e.zip", files, manifest=man), "twice")


@pytest.mark.parametrize("key", ["archive_format", "index_format"])
def test_newer_format_refused(tmp_path, key):
    files = valid_files(tmp_path)
    z = make_zip(tmp_path / "n.zip", files, **{key: 2, "app_version": "9.0.0"})
    with pytest.raises(ArchiveError, match=r"written by Lexidion Lab 9\.0\.0 .* Update Lexidion Lab"):
        archive.inspect_archive(z)
    refused(tmp_path, z, "Update Lexidion Lab")
    refused(tmp_path, make_zip(tmp_path / "m.zip", files, **{key: "1"}), "not a positive integer")


def test_damaged_and_lying_members(tmp_path, monkeypatch):
    files = valid_files(tmp_path)
    man = json.loads(members(make_zip(tmp_path / "ok.zip", files).read_bytes())[archive.MANIFEST])
    bad = json.loads(json.dumps(man))
    next(f for f in bad["files"] if f["path"] == "index/word.npy")["sha256"] = "0" * 64
    refused(tmp_path, make_zip(tmp_path / "sha.zip", files, manifest=bad), "damaged")
    small = json.loads(json.dumps(man))
    next(f for f in small["files"] if f["path"] == "index/word.npy")["size"] -= 10
    z = make_zip(tmp_path / "size.zip", files, manifest=small)
    refused(tmp_path, z, "differs from the manifest")
    # a member whose header lies about its size is still read no further than the manifest says
    real = archive.check_members
    monkeypatch.setattr(archive, "check_members", lambda zf, m: [i for i in real(zf, man)])
    refused(tmp_path, z, "more data than the manifest says")


def test_disk_space_and_not_a_zip(tmp_path, monkeypatch):
    z = make_zip(tmp_path / "ok.zip", valid_files(tmp_path))
    import shutil
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": 1000})())
    refused(tmp_path, z, "Not enough disk space")
    monkeypatch.undo()
    junk = tmp_path / "junk.zip"
    junk.write_bytes(b"PK\x03\x04 not really")
    refused(tmp_path, junk, "not a zip file")
    with zipfile.ZipFile(tmp_path / "plain.zip", "w") as zf:
        zf.writestr("index/meta.json", "{}")
    refused(tmp_path, tmp_path / "plain.zip", "Not a Lexidion Lab archive")


def test_inconsistent_index_refused(tmp_path):
    files = valid_files(tmp_path)
    n = json.loads(files["index/meta.json"])["n_tokens"]

    def npy(a):
        b = io.BytesIO()
        np.save(b, a, allow_pickle=True)
        return b.getvalue()

    cases = [
        ({"index/word.npy": npy(np.zeros(n - 1, np.int32))}, "values for"),
        ({"index/word.npy": npy(np.full(n, 10**6, np.int32))}, "missing from"),
        ({"index/word.npy": npy(np.array([{"x": 1}] * n, dtype=object))}, "not a valid numpy array"),
        ({"index/word.npy": npy(np.zeros(n, np.float64))}, "integer array"),
        ({"index/ws.npy": npy(np.full(n, 7, np.uint8))}, "ws.npy holds"),
        ({"index/doc_starts.npy": npy(np.array([0, n + 1], np.int64))}, "doc_starts"),
        ({"index/docs.json": b"[]"}, "docs.json must hold"),
        ({"index/word.lex.json": b"{not json"}, "not valid JSON"),
        ({"subcorpora.json": b"{}"}, "subcorpora.json is not a JSON list"),
        ({"index/meta.json": json.dumps({**json.loads(files["index/meta.json"]), "attrs": ["word"]}).encode()},
         "attrs must hold"),
        ({"index/meta.json": json.dumps({**json.loads(files["index/meta.json"]), "format": 2}).encode()},
         "index format 2"),
    ]
    for k, (change, match) in enumerate(cases):
        refused(tmp_path, make_zip(tmp_path / f"i{k}.zip", {**files, **change}), match)


# ------------------------------------------------------------------------------------ the app
@pytest.fixture()
def env(tmp_path):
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


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def wait(c, job, timeout=300):
    t = time.time()
    while time.time() - t < timeout:
        j = ok(c.get(f"/api/manage/jobs/{job['id']}"))
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.1)
    raise AssertionError(job)


def test_export_and_import_through_the_app(env):
    c, data, tmp = env
    q = {"corpus": "rand", "query": "fear", "qtype": "simple"}
    ok(c.post("/api/subcorpora/split", json={"corpus": "rand", "attr": "speaker"}))
    ok(c.post("/api/exclusions", json={"corpus": "rand", "add": {"B/2001_001.txt": "test"}}))
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    ok(c.post("/api/coding", json={**q, "name": "fear", "sample_size": 5, "seed": 1, "dimensions": dims}))
    r = c.get("/api/export/archive?corpus=rand")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="random-corpus-archive.zip"' in r.headers["content-disposition"]
    z = tmp / "rand.zip"
    z.write_bytes(r.content)
    info = ok(c.post("/api/manage/inspect", json={"kind": "archive", "path": str(z)}, headers=H))
    assert info["name"] == "Random corpus" and info["coding_projects"] == 1 and info["subcorpora"]
    j = wait(c, ok(c.post("/api/manage/import-archive", json={"path": str(z), "name": "Copy of rand"}, headers=H)))
    assert j["status"] == "done", j["log"]
    assert set(j["result"]["files"]) == {"subcorpora.json", "excluded.json", "coding"}
    d = data / "corpora" / "copy-of-rand"
    assert not (d / "index" / "_corpus").exists() and (d / "index" / "word.inv.npy").is_file()
    corp = {x["id"]: x for x in ok(c.get("/api/corpora"))["corpora"]}
    assert corp["copy-of-rand"]["name"] == "Copy of rand" and corp["copy-of-rand"]["inverted_index"]
    a, b = ok(c.get("/api/info?corpus=rand")), ok(c.get("/api/info?corpus=copy-of-rand"))
    assert a["docs"] == b["docs"] and a["tokens"] == b["tokens"] and a["excluded"] == b["excluded"]
    assert [s["name"] for s in a["subcorpora"]] == [s["name"] for s in b["subcorpora"]]
    ka = ok(c.post("/api/kwic", json=q))
    kb = ok(c.post("/api/kwic", json={**q, "corpus": "copy-of-rand"}))
    assert ka["total"] == kb["total"] > 0
    assert len(ok(c.get("/api/coding?corpus=copy-of-rand"))["projects"]) == 1
    # the same name again: refused before any job; a bad archive: 400 before any job
    r = c.post("/api/manage/import-archive", json={"path": str(z), "name": "Copy of rand"}, headers=H)
    assert r.status_code == 409 and "already exists" in r.json()["detail"]["message"]
    bad = make_zip(tmp / "bad.zip", {"../evil.json": b"{}"})
    r = c.post("/api/manage/import-archive", json={"path": str(bad), "name": "Evil"}, headers=H)
    assert r.status_code == 400 and "Refused" in r.json()["detail"]
    assert not (data / "corpora" / "evil").exists()
    assert c.post("/api/manage/import-archive", json={"path": str(z), "name": "No header"}).status_code == 403
    assert c.get("/api/export/archive?corpus=nope").status_code == 404
