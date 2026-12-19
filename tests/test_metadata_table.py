# SPDX-License-Identifier: GPL-3.0-or-later
"""Matching a metadata table (CSV with a `file` column) to documents: Unicode normalisation,
and the report of documents without a row and rows without a document (meta.json, Corpus info)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FAKE = Path(__file__).resolve().parent / "fake_tools"
sys.path.insert(0, str(ROOT))
from annotation.metadata import enrich, load_metadata_csv, match_report, row_for  # noqa: E402

POSIX = pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
NFC = unicodedata.normalize("NFC", "c_celephaïs")
NFD = unicodedata.normalize("NFD", "c_celephaïs")
TT = ["--pipeline", "treetagger", "--language", "en", "--treetagger", FAKE / "treetagger", "--unitok", FAKE / "unitok",
      "--no-inverted-index"]


def _csv(tmp_path, text):
    p = tmp_path / "meta.csv"
    p.write_text(text, encoding="utf-8")
    return load_metadata_csv(p)


def test_nfc_and_nfd_names_match(tmp_path):
    assert NFC != NFD
    t = _csv(tmp_path, f"file,title\n{NFC},Celephais\n")
    assert row_for(NFD + ".txt", t) == {"title": "Celephais"}
    assert row_for("sub/" + NFD + ".txt", t) == {"title": "Celephais"}
    t = _csv(tmp_path, f"file,title\n{NFD}.txt,Celephais\n")
    assert row_for(NFC, t) == {"title": "Celephais"}


def test_paths_with_either_separator_match(tmp_path):
    t = _csv(tmp_path, "file,a\nsub\\x.txt,1\nother/y.txt,2\n")
    assert row_for("sub/x.txt", t) == {"a": "1"} and row_for("other\\y.txt", t) == {"a": "2"}


def test_no_tolerance_beyond_normalisation(tmp_path):
    t = _csv(tmp_path, "file,a\npm_pickman_s_model,1\nAbc,2\n")
    assert row_for("pm_pickmans_model.txt", t) is None and row_for("abc.txt", t) is None


def test_match_report_names_both_sides(tmp_path):
    t = _csv(tmp_path, "file,title\na_the_alchemist,The Alchemist\nmc_medusa_s_coil,Medusa's Coil\n"
                       f"{NFC},Celephais\nb.txt,B\n")
    docs = [enrich({"file": f}, None, t) for f in ("a_the_alchemist.txt", "mc_medusas_coil.txt", NFD + ".txt", "b.txt")]
    assert docs[0]["title"] == "The Alchemist" and docs[2]["title"] == "Celephais" and "title" not in docs[1]
    rep = match_report(docs, t)
    assert rep == {"name": "meta.csv", "rows": 4, "documents_without_row": ["mc_medusas_coil.txt"],
                   "rows_without_document": ["mc_medusa_s_coil"]}


def test_a_row_matching_several_documents_is_used(tmp_path):
    t = _csv(tmp_path, "file,a\nx,1\n")
    docs = [enrich({"file": f}, None, t) for f in ("one/x.txt", "two/x.txt")]
    assert match_report(docs, t)["rows_without_document"] == [] and all(d["a"] == "1" for d in docs)


@POSIX
def test_build_reports_unmatched_names(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for name in ("a_the_alchemist", "mc_medusas_coil", NFD):
        (src / f"{name}.txt").write_text("The cat sat on the mat.\n", encoding="utf-8")
    meta_csv = tmp_path / "meta.csv"
    meta_csv.write_text(f"file,title\na_the_alchemist,The Alchemist\nmc_medusa_s_coil,Medusa's Coil\n{NFC},Celephais\n",
                        encoding="utf-8")
    out = tmp_path / "c" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--metadata", str(meta_csv), *map(str, TT)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "1 document(s) have no row in meta.csv: mc_medusas_coil.txt" in r.stderr
    assert "1 row(s) of meta.csv match no document: mc_medusa_s_coil" in r.stderr
    docs = {unicodedata.normalize("NFC", d["file"]): d for d in json.loads((out / "docs.json").read_text(encoding="utf-8"))}
    assert docs[NFC + ".txt"]["title"] == "Celephais" and "title" not in docs["mc_medusas_coil.txt"]
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["metadata_table"]["documents_without_row"] == ["mc_medusas_coil.txt"]
    from app.corpus import Corpus
    info = Corpus(out.parent).info()
    assert info["metadata_table"]["rows_without_document"] == ["mc_medusa_s_coil"]


@POSIX
def test_build_with_all_names_matched_reports_nothing(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("The cat sat.\n", encoding="utf-8")
    (tmp_path / "m.csv").write_text("file,title\na,A\n", encoding="utf-8")
    out = tmp_path / "c" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--metadata", str(tmp_path / "m.csv"), *map(str, TT)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "no row" not in r.stderr and "match no document" not in r.stderr
    rep = json.loads((out / "meta.json").read_text(encoding="utf-8"))["metadata_table"]
    assert rep["documents_without_row"] == [] and rep["rows_without_document"] == []


def test_vertical_import_reports_unmatched_names(tmp_path, capsys):
    import import_vertical
    vert = tmp_path / "x.vert"
    vert.write_text('<doc filename="one.txt">\n<s>\nHi\tUH\thi\n</s>\n</doc>\n'
                    '<doc filename="two.txt">\n<s>\nYo\tUH\tyo\n</s>\n</doc>\n', encoding="utf-8")
    (tmp_path / "m.csv").write_text("file,k\none,1\nthree,3\n", encoding="utf-8")
    out = tmp_path / "corpus" / "index"
    meta = import_vertical.main(["--input", str(vert), "--output", str(out), "--name", "T",
                                 "--metadata", str(tmp_path / "m.csv"), "--tagset", "tt-en", "--no-inverted-index"])
    assert meta["metadata_table"] == {"name": "m.csv", "rows": 2, "documents_without_row": ["two.txt"],
                                      "rows_without_document": ["three"]}
    err = capsys.readouterr().err
    assert "no row in m.csv: two.txt" in err and "match no document: three" in err


@POSIX
def test_reannotation_keeps_the_report(tmp_path):
    """Re-annotate keeps the documents' metadata, so it keeps the report on the table too."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("The cat sat.\n", encoding="utf-8")
    (tmp_path / "m.csv").write_text("file,title\nb,B\n", encoding="utf-8")
    first = tmp_path / "data" / "corpora" / "one" / "index"
    tools = ["--pipeline", "treetagger", "--treetagger", str(FAKE / "treetagger"), "--unitok", str(FAKE / "unitok"),
             "--no-inverted-index"]
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(first),
                        "--language", "en", "--metadata", str(tmp_path / "m.csv"), *tools],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    second = tmp_path / "again" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(first.parent),
                        "--output", str(second), "--name", "again", *tools], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    rep = json.loads((second / "meta.json").read_text(encoding="utf-8"))["metadata_table"]
    assert rep["documents_without_row"] == ["a.txt"] and rep["rows_without_document"] == ["b"]
