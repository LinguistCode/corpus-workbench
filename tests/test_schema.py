# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus-agnostic metadata: schema inference and persistence, time axes of any century,
aligned bins, file-name dates and the vertical import of nested structures."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

from corpus_factory import literary_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import schema as S  # noqa: E402
from app.corpus import Corpus  # noqa: E402


@pytest.fixture()
def lit(tmp_path):
    return Corpus(write_index(tmp_path / "novels", literary_docs(), "Novels"))


# ----------------------------------------------------------------------------- dates and types
@pytest.mark.parametrize("v, out", [
    ("1862", (1862, None, None)), ("1862-04", (1862, 4, None)), ("1862-04-03", (1862, 4, 3)),
    ("0800", (800, None, None)), ("1600-02-29", (1600, 2, 29)),
    ("1700-02-29", None),            # not a leap year in the Gregorian calendar
    ("1862-13", None), ("1862-00", None), ("62", None), ("c. 1850", None), ("1850?", None),
    ("0000", None), ("", None), (None, None), ("1862-4-3", None)])
def test_parse_date(v, out):
    assert S.parse_date(v) == out


def test_date_number():
    assert S.date_number((1862, None, None)) == 1862.5
    assert S.date_number((1862, 1, None)) == pytest.approx(1862 + 1 / 24)
    # same formula as before schemas for full dates
    assert S.date_number((2009, 3, 2)) == pytest.approx(2009 + 2 / 12 + 1 / 365)


@pytest.mark.parametrize("values, typ", [
    (["1831", "1862"], "date"), (["2009-01-20", "2010-05-03"], "date"), (["1", "2", "40"], "number"),
    (["3.5", "4"], "number"), (["Hugo", "Sand"], "category"), ([str(i) + "x" for i in range(400)], "text"),
    ([], "text"), (["1862", "c. 1850"], "category")])
def test_infer_type(values, typ):
    assert S.infer_type("a", values) == typ


def test_literary_corpus_inferred(lit):
    a = {x["name"]: x for x in lit._doc_attrs}
    assert [a[k]["type"] for k in ("author", "work", "chapter", "year")] == ["category", "category", "number", "date"]
    assert a["year"]["precision"] == "year" and a["year"]["groupable"]
    assert lit.time_attrs() == ["year", "chapter"]          # a date before a number, whatever the file order
    assert lit.default_group_attr() == "author"             # first category, not the first attribute
    assert lit.info()["default_group"] == "author" and lit.info()["time_attrs"] == ["year", "chapter"]


def test_day_dates_not_groupable_and_first_on_time_axis(random_corpus):
    a = {x["name"]: x for x in random_corpus._doc_attrs}
    assert a["date"]["precision"] == "day" and not a["date"]["groupable"]
    assert random_corpus.time_attrs()[0] == "date"


# ----------------------------------------------------------------------------- persistence
def test_schema_saved_and_applied(lit):
    sch = lit.set_schema({"attributes": {"work": {"label": "Title"}, "chapter": {"type": "category"}},
                          "levels": ["author", "work"], "default_group": "work", "default_time": "year"})
    assert sch["attributes"]["work"]["label"] == "Title" and sch["levels"] == ["author", "work"]
    saved = json.loads((lit.data_dir / "schema.json").read_text())
    assert saved["levels"] == ["author", "work"]
    again = Corpus(lit.data_dir)                         # reloaded from disk
    assert again.attr_meta("work")["label"] == "Title"
    assert again.attr_meta("chapter")["type"] == "category" and again.time_attrs() == ["year"]
    assert again.default_group_attr() == "work"


@pytest.mark.parametrize("bad", [
    {"attributes": {"year": {"type": "datetime"}}}, {"levels": "author"}, {"levels": ["author", "author"]},
    {"attributes": {"year": {"label": ""}}}, {"attributes": {"year": {"bin_origin": "x"}}}, {"kwic": "author"},
    {"default_group": 3}])
def test_schema_validation(lit, bad):
    with pytest.raises(ValueError):
        lit.set_schema(bad)
    assert not (lit.data_dir / "schema.json").exists()


def test_schema_unknown_attributes_ignored(lit):
    lit.set_schema({"attributes": {"gone": {"label": "X"}}, "levels": ["gone", "work"], "default_group": "gone"})
    assert lit.schema["levels"] == ["work"] and lit.default_group_attr() == "author"


def test_forced_date_type_counts_invalid_values(tmp_path):
    docs = literary_docs()[:4]
    for d, y in zip(docs, ["1831", "c. 1850", "1862", ""]):
        d["meta"]["year"] = y
    c = Corpus(write_index(tmp_path / "c", docs, "T"))
    assert c.attr_meta("year")["type"] == "category"        # inferred: not every value is a date
    c.set_schema({"attributes": {"year": {"type": "date"}}})
    a = c.attr_meta("year")
    assert (a["n_invalid"], a["n_missing"], a["precision"]) == (1, 1, "year")
    per = c._periods("year")
    assert [p and p[1] for p in per] == ["1831", None, "1862", None]


# ----------------------------------------------------------------------------- periods and bins
def _labels(c, attr, **kw):
    return [p[1] if p else None for p in c._periods(attr, **kw)]


def test_bins_aligned_on_multiples(lit):
    years = [int(d["year"]) for d in lit.docs]
    labs = _labels(lit, "year", bin_size=10)
    assert all(lab == f"{y // 10 * 10}–{y // 10 * 10 + 9}" for lab, y in zip(labs, years))
    assert set(_labels(lit, "year", bin_size=25)) == {"1825–1849", "1850–1874", "1875–1899"}


def test_bin_origin_from_schema(lit):
    lit.set_schema({"attributes": {"year": {"bin_origin": 1831}}})
    assert set(_labels(lit, "year", bin_size=10)) == {"1831–1840", "1841–1850", "1861–1870", "1871–1880", "1881–1890"}


def test_year_precision_refuses_months(lit):
    with pytest.raises(ValueError, match="by year only"):
        lit._periods("year", granularity="month")


def test_category_cannot_be_time(lit):
    with pytest.raises(ValueError, match="not a date or a number"):
        lit._periods("author")


def test_numeric_bins(lit):
    labs = _labels(lit, "chapter", bin_size=5)
    chapters = [int(d["chapter"]) for d in lit.docs]
    assert all(lab == ("0–4" if ch < 5 else "5–9") for lab, ch in zip(labs, chapters))


def test_over_time_literary(lit):
    r = lit.over_time('[lemma="fear"]', bin_size=10, n_boot=100, cluster="documents")
    assert [x["label"] for x in r["rows"]] == ["1830–1839", "1840–1849", "1860–1869", "1870–1879", "1880–1889"]
    assert r["time_attr"] == "year" and r["excluded_no_time"] == 0
    assert sum(x["docs"] for x in r["rows"]) == lit.n_docs


def test_no_time_attribute(tmp_path):
    docs = literary_docs()[:6]
    for d in docs:
        d["meta"] = {"author": d["meta"]["author"]}
    c = Corpus(write_index(tmp_path / "c", docs, "T"))
    assert c.time_attrs() == []
    with pytest.raises(ValueError, match="no date or numeric"):
        c.over_time('[lemma="fear"]')


def test_presidents_metadata_unchanged(tmp_path):
    """The demo corpus's real metadata with its schema.json: same defaults, time axes and bins
    (4-year bins = 2001-2004, ...) as before schemas existed."""
    src = ROOT / "data" / "corpora" / "us-presidents-demo"
    meta = json.loads((src / "index" / "docs.json").read_text(encoding="utf-8"))
    tiny = [[("a", "a", "DT", "DET")]]
    docs = [{"file": m["file"], "meta": {k: v for k, v in m.items() if k != "file"}, "sents": tiny} for m in meta]
    d = write_index(tmp_path / "p", docs, "P")
    (d / "schema.json").write_text((src / "schema.json").read_text())
    c = Corpus(d)
    assert c.time_attrs() == ["date", "year"] and c.default_group_attr() == "president"
    old_date = lambda y, b: y - (y - 1) % b if b > 1 else y         # the formula before schemas
    for b in (1, 2, 4, 8):
        for p, m in zip(c._periods("date", bin_size=b), meta):
            if m.get("date"):
                y = int(m["date"][:4])
                assert p[0] == old_date(y, b)
        lo = min(int(m["year"]) for m in meta)
        for p, m in zip(c._periods("year", bin_size=b), meta):
            y = int(m["year"])
            assert p[0] == lo + (y - lo) // b * b                  # anchored at the minimum, as before


# ----------------------------------------------------------------------------- file-name dates
NAMES = ["Balzac_1835", "ch2003", "Hugo-1862-04-03-Miserables", "speech 2009_01_20", "20090120", "x2009-01-20",
         "B - 12-06-99 - Announcing", "Address 1500 troops", "1862-02-30", "1862-02-30 or 1863", "Zola Germinal",
         "2001 report 2009-01-20", "anno_1066"]


def test_filename_dates():
    from annotation.metadata import filename_date
    got = {n: filename_date(n) for n in NAMES}
    assert got["Balzac_1835"] == (None, "1835")
    assert got["ch2003"] == (None, None)                      # glued to a letter: a chapter number
    assert got["Hugo-1862-04-03-Miserables"] == ("1862-04-03", None)
    assert got["speech 2009_01_20"] == ("2009-01-20", None) and got["20090120"] == ("2009-01-20", None)
    assert got["x2009-01-20"] == (None, None)
    assert got["1862-02-30"] == (None, "1862")                 # not a calendar date: year only
    assert got["2001 report 2009-01-20"] == ("2009-01-20", None)
    assert got["anno_1066"] == (None, "1066") and got["Zola Germinal"] == (None, None)


def test_filename_rules_identical_in_both_scripts():
    import build_corpus
    from annotation import metadata
    for n in NAMES:
        assert build_corpus.filename_date(n) == metadata.filename_date(n)
    for v in ("1862", "1862-04", "1862-04-03", "1862-02-30", "c. 1850", ""):
        assert build_corpus.year_of_date(v) == metadata.year_of_date(v)


def test_enrich_year_from_csv_date_and_switch():
    from annotation.metadata import enrich
    m = enrich({"file": "Hugo/Hugo_1862.txt"}, "author", {"Hugo_1862.txt": {"date": "1862-04"}})
    assert m["author"] == "Hugo" and m["date"] == "1862-04" and m["year"] == "1862"
    m = enrich({"file": "Hugo/Hugo_1862.txt"}, None, {}, filename_dates=False)
    assert "year" not in m and "date" not in m


def test_presidents_filenames_give_the_same_dates_as_before():
    """Old rules (years 1900-2099, no guard against a preceding letter) vs new ones on the
    file names of the former 3,326-speech sample corpus. The fixture keeps their digits and
    punctuation and replaces every run of letters with `w` (3,122 distinct stems): neither rule
    depends on which letters surround a number, only on whether there is one, so the dates
    found are the same as on the original names."""
    from annotation.metadata import filename_date
    od = re.compile(r"(19\d{2}|20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])")
    oy = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
    stems = (ROOT / "tests/fixtures/sample_filename_stems.txt").read_text(encoding="utf-8").splitlines()
    assert len(stems) == 3122
    for stem in stems:
        d = od.search(stem)
        old = (f"{d.group(1)}-{d.group(2)}-{d.group(3)}", None) if d else (None, (oy.search(stem) or [None, None])[1])
        assert filename_date(stem) == old, stem


# ----------------------------------------------------------------------------- vertical import
NESTED = """<doc author="Hugo" title="Les Misérables" year="1862" id="w1">
<head>
Les\tDT\tles-x
</head>
<chapter n="1" id="w1c1">
<s>
Fear\tNN\tfear-n
came\tVVD\tcome-v
.\tSENT\t.-x
</s>
</chapter>
<chapter n="2" id="w1c2" title="Fantine">
<s>
Hope\tNN\thope-n
.\tSENT\t.-x
</s>
</chapter>
</doc>
<doc author="Sand" title="Indiana" year="1832" id="w2">
<chapter n="1" id="w2c1">
<s>
Night\tNN\tnight-n
.\tSENT\t.-x
</s>
</chapter>
</doc>
"""


def _import(tmp_path, extra):
    import import_vertical
    src = tmp_path / "n.vert"
    src.write_text(NESTED, encoding="utf-8")
    out = tmp_path / "c" / "index"
    import_vertical.main(["--input", str(src), "--output", str(out), "--name", "T", "--no-inverted-index", *extra])
    return Corpus(out.parent)


def test_vertical_doc_struct(tmp_path, capsys):
    c = _import(tmp_path, ["--doc-struct", "chapter"])
    docs = [{k: v for k, v in d.items()} for d in c.docs]
    chapters = [d for d in docs if "n" in d]
    assert [(d["author"], d["title"], d["n"], d["year"]) for d in chapters] == [
        ("Hugo", "Les Misérables", "1", "1862"), ("Hugo", "Fantine", "2", "1862"), ("Sand", "Indiana", "1", "1832")]
    assert chapters[1]["doc.title"] == "Les Misérables"     # name clash: the enclosing value is prefixed
    assert chapters[0]["doc.id"] == "w1" and chapters[0]["file"] == "w1c1"
    assert len(docs) == 4                                    # the <head> outside any chapter
    assert "outside <chapter>" in capsys.readouterr().err
    assert c.attr_meta("year")["type"] == "date"


def test_vertical_default_keeps_documents(tmp_path):
    c = _import(tmp_path, [])
    assert [d["file"] for d in c.docs] == ["w1", "w2"] and c.docs[0]["author"] == "Hugo"


def test_vertical_api_schema_roundtrip(tmp_path):
    """The schema endpoints, on a corpus served by the app."""
    import importlib
    import os
    from fastapi.testclient import TestClient
    data = tmp_path / "data"
    write_index(data / "corpora" / "novels", literary_docs(), "Novels")
    os.environ["CORPUS_DATA"] = str(data)
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as cl:
        r = cl.get("/api/schema")
        assert r.status_code == 200 and r.json()["schema"]["attributes"]["year"]["type"] == "date"
        r = cl.put("/api/schema", json={"schema": {"levels": ["author", "work"], "attributes": {"work": {"label": "Work"}}}})
        assert r.status_code == 200 and r.json()["schema"]["levels"] == ["author", "work"]
        assert cl.put("/api/schema", json={"schema": {"levels": 5}}).status_code == 400
        info = cl.get("/api/info").json()
        assert info["schema"]["levels"] == ["author", "work"] and info["default_group"] == "author"
        q = {"query": "fear", "qtype": "simple"}
        cmp = cl.post("/api/compare", json={**q, "group_attr": "author", "n_boot": 100}).json()
        assert cmp["units"]["attr"] == "work"
        cmp = cl.post("/api/compare", json={**q, "group_attr": "author", "n_boot": 100, "cluster": "documents"}).json()
        assert cmp["units"]["attr"] is None
        t = cl.post("/api/time", json={**q, "bin_size": 10, "n_boot": 100}).json()
        assert t["units"]["attr"] == "work" and t["rows"][0]["label"] == "1830–1839"
        dv = cl.post("/api/diversity", json={"group_attr": "author", "window": 20}).json()
        assert dv["units"]["attr"] == "work"
        t = cl.post("/api/time", json={**q, "bin_size": 50}).json()
        assert [x["label"] for x in t["rows"]] == ["1800–1849", "1850–1899"]
        r = cl.post("/api/time", json={**q, "bin_size": 100})
        assert r.status_code == 400 and "Fewer than two" in r.json()["detail"]
        assert cl.post("/api/time", json={**q, "bin_size": 101}).status_code == 422
