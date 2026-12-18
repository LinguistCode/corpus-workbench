# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpora in the wrong place after the data folder was changed (app/relocate.py and
/api/manage/relocate): the layouts users end up with, moving them into place without overwriting
anything, and the desktop flow (setting saved, app restarted)."""
import errno
import importlib
import json
import os

import pytest
from corpus_factory import random_docs, write_index
from fastapi.testclient import TestClient

from app import relocate
from app.relocate import find_misplaced, move_item

H = {"X-Corpus-App": "1"}


def corpus(d, name=None):
    write_index(d, random_docs(n_docs=4, seed=1), name or d.name)
    return d


# ------------------------------------------------------------------------------------ detection
def test_nothing_misplaced(tmp_path):
    data = tmp_path / "data"
    corpus(data / "corpora" / "a")
    (data / "lexicons").mkdir()
    (data / "lexicons" / "l.json").write_text("{}", encoding="utf-8")
    assert find_misplaced(data) == []
    assert find_misplaced(tmp_path / "missing") == []


def test_old_data_folder_moved_inside_the_new_one(tmp_path):
    """The most natural move: <new>/data/corpora/<id>, with lexicons and reference lists beside."""
    new = tmp_path / "new"
    corpus(new / "data" / "corpora" / "speeches", "My speeches")
    (new / "data" / "lexicons").mkdir(parents=True)
    (new / "data" / "lexicons" / "emo.json").write_text("{}", encoding="utf-8")
    (new / "data" / "reference").mkdir()
    (new / "data" / "reference" / "bnc.csv").write_text("w,f\n", encoding="utf-8")
    items = find_misplaced(new)
    assert [(i["kind"], i["path"]) for i in items] == [
        ("corpus", str(new / "data" / "corpora" / "speeches")),
        ("lexicons", str(new / "data" / "lexicons")),
        ("reference", str(new / "data" / "reference"))]
    c = items[0]
    assert c["name"] == "My speeches" and c["target"] == str(new / "corpora" / "speeches")
    assert c["blocked"] is None and c["where"] == "data"


@pytest.mark.parametrize("rel", ["speeches", "x/speeches", "corpora/corpora/speeches", "a/b/c/speeches"])
def test_other_layouts(tmp_path, rel):
    data = tmp_path / "data"
    corpus(data / rel)
    corpus(data / "corpora" / "ok")                   # in place: not reported
    items = find_misplaced(data)
    assert [(i["kind"], i["path"]) for i in items] == [("corpus", str(data / rel))]


def test_scan_limits(tmp_path):
    data = tmp_path / "data"
    corpus(data / "a" / "b" / "c" / "d" / "too-deep")
    corpus(data / ".trash" / "deleted")               # deleted corpora stay deleted
    corpus(data / "corpora" / "ok" / "index.partial" / "x")
    corpus(data / "nested-in-a-corpus-is-ignored")
    corpus(data / "nested-in-a-corpus-is-ignored" / "inner")
    items = find_misplaced(data)
    assert [i["path"] for i in items] == [str(data / "nested-in-a-corpus-is-ignored")]


def test_legacy_index_at_the_top_is_not_misplaced(tmp_path):
    data = tmp_path / "data"
    write_index(data, random_docs(n_docs=4), "Old")    # <data>/index: listed as "main"
    assert find_misplaced(data) == []


def test_name_taken_is_blocked(tmp_path):
    data = tmp_path / "data"
    corpus(data / "corpora" / "speeches")
    corpus(data / "data" / "corpora" / "speeches")
    (it,) = find_misplaced(data)
    assert "already in" in it["blocked"]
    with pytest.raises(ValueError, match="cannot be moved"):
        move_item(it, data)
    assert (data / "data" / "corpora" / "speeches" / "index" / "meta.json").exists()


def test_corpora_left_in_the_old_folder(tmp_path):
    old, new = tmp_path / "cfg" / "data", tmp_path / "new"
    corpus(old / "corpora" / "demo")
    (old / "lexicons").mkdir(parents=True)
    (old / "lexicons" / "l.json").write_text("{}", encoding="utf-8")
    new.mkdir()
    items = find_misplaced(new, old)
    assert [(i["kind"], i["where"]) for i in items] == [("corpus", "old"), ("lexicons", "old")]
    assert find_misplaced(old, old) == []              # the old folder is the one in use
    # the old folder inside the new one is reported once
    inner = tmp_path / "cfg"
    assert [i["kind"] for i in find_misplaced(inner, old)] == ["corpus", "lexicons"]


def test_side_folders_alone_are_not_reported(tmp_path):
    data = tmp_path / "data"
    (data / "data" / "lexicons").mkdir(parents=True)
    (data / "data" / "lexicons" / "l.json").write_text("{}", encoding="utf-8")
    assert find_misplaced(data) == []


# ------------------------------------------------------------------------------------ moving
def test_move_everything_into_place(tmp_path):
    new = tmp_path / "new"
    src = corpus(new / "data" / "corpora" / "speeches")
    (src / "subcorpora.json").write_text('{"x": 1}', encoding="utf-8")
    (new / "data" / "lexicons").mkdir(parents=True)
    (new / "data" / "lexicons" / "emo.json").write_text('{"old": 1}', encoding="utf-8")
    (new / "data" / "lexicons" / "fresh.json").write_text("{}", encoding="utf-8")
    (new / "lexicons").mkdir()
    (new / "lexicons" / "emo.json").write_text('{"new": 1}', encoding="utf-8")   # same name: kept as is
    meta = (src / "index" / "meta.json").read_bytes()
    for it in find_misplaced(new):
        res = move_item(it, new)
        if it["kind"] == "lexicons":
            assert res == {"moved": ["fresh.json"], "kept": [str(new / "data" / "lexicons" / "emo.json")]}
    dst = new / "corpora" / "speeches"
    assert (dst / "index" / "meta.json").read_bytes() == meta and (dst / "subcorpora.json").exists()
    assert json.loads((new / "lexicons" / "emo.json").read_text(encoding="utf-8")) == {"new": 1}
    assert (new / "lexicons" / "fresh.json").exists()
    assert not (new / "data" / "corpora").exists()        # emptied folders are removed...
    assert (new / "data" / "lexicons" / "emo.json").exists()   # ...not those still holding a file
    assert find_misplaced(new) == []
    assert not (new / relocate.MOVING).exists()


def test_move_across_drives(tmp_path, monkeypatch):
    """os.replace fails across drives: copy into a hidden folder, rename, remove the source."""
    new = tmp_path / "new"
    src = corpus(new / "x" / "speeches")
    real = os.replace
    calls = []

    def replace(a, b):
        calls.append((str(a), str(b)))
        if str(a) == str(src):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real(a, b)

    monkeypatch.setattr(relocate.os, "replace", replace)
    (it,) = find_misplaced(new)
    move_item(it, new)
    assert (new / "corpora" / "speeches" / "index" / "meta.json").exists() and not src.exists()
    assert calls[-1] == (str(new / relocate.MOVING / "speeches"), str(new / "corpora" / "speeches"))
    assert not (new / relocate.MOVING).exists()


def test_other_errors_are_not_hidden(tmp_path, monkeypatch):
    new = tmp_path / "new"
    corpus(new / "x" / "speeches")

    def replace(a, b):
        raise OSError(errno.EACCES, "Access is denied")

    monkeypatch.setattr(relocate.os, "replace", replace)
    (it,) = find_misplaced(new)
    with pytest.raises(OSError, match="denied"):
        move_item(it, new)
    assert (new / "x" / "speeches" / "index" / "meta.json").exists()


# ------------------------------------------------------------------------------------ API
def _env(**kw):
    for k in ("CORPUS_JOBS", "CORPUS_DESKTOP", "CORPUS_CONFIG", "CORPUS_PASSWORD", "CORPUS_DATA"):
        os.environ.pop(k, None)
    os.environ.update(kw)
    import app.main as main
    return importlib.reload(main)


@pytest.fixture()
def desktop(tmp_path):
    cfg, new = tmp_path / "cfg", tmp_path / "new"
    corpus(cfg / "data" / "corpora" / "demo", "Demo")                  # still in the default folder
    corpus(new / "data" / "corpora" / "speeches", "My speeches")       # old data folder moved inside
    corpus(new / "data" / "corpora" / "taken", "Taken (moved)")
    corpus(new / "corpora" / "taken", "Taken")
    main = _env(CORPUS_DATA=str(new), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1", CORPUS_DESKTOP="1")
    with TestClient(main.app, base_url="http://127.0.0.1:8765") as c:
        yield c, cfg, new
    _env()


def test_api_reports_and_moves(desktop):
    c, cfg, new = desktop
    st = c.get("/api/manage").json()
    got = [(i["kind"], i["where"], i["name"], bool(i["blocked"])) for i in st["misplaced"]]
    assert got == [("corpus", "data", "My speeches", False), ("corpus", "data", "Taken (moved)", True),
                   ("corpus", "old", "Demo", False)]
    assert [r["id"] for r in c.get("/api/corpora").json()["corpora"]] == ["taken"]
    # the app's header is required; only listed folders can be moved
    assert c.post("/api/manage/relocate", json={}).status_code == 403
    r = c.post("/api/manage/relocate", json={"path": str(new / "corpora" / "taken")}, headers=H)
    assert r.status_code == 404
    # one item
    r = c.post("/api/manage/relocate", json={"path": str(new / "data" / "corpora" / "speeches")}, headers=H)
    assert r.status_code == 200 and r.json()["moved"] == ["My speeches"]
    assert sorted(x["id"] for x in r.json()["corpora"]) == ["speeches", "taken"]
    # all the rest: the blocked one is reported and stays
    r = c.post("/api/manage/relocate", json={}, headers=H).json()
    assert r["moved"] == ["Demo"] and len(r["errors"]) == 1 and "Taken (moved)" in r["errors"][0]
    assert sorted(x["id"] for x in r["corpora"]) == ["demo", "speeches", "taken"]
    assert [i["name"] for i in r["misplaced"]] == ["Taken (moved)"]
    assert not (cfg / "data" / "corpora" / "demo").exists()
    # the moved corpora load
    assert c.get("/api/info?corpus=speeches").json()["name"] == "My speeches"


def test_not_desktop_ignores_the_config_folder(tmp_path):
    cfg, data = tmp_path / "cfg", tmp_path / "data"
    corpus(cfg / "data" / "corpora" / "demo")
    data.mkdir()
    main = _env(CORPUS_DATA=str(data), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1")
    with TestClient(main.app) as c:
        assert c.get("/api/manage").json()["misplaced"] == []
    _env()
    main = _env(CORPUS_DATA=str(data))                 # corpus management off: no scan
    with TestClient(main.app) as c:
        assert c.get("/api/manage").json()["misplaced"] == []
    _env()
