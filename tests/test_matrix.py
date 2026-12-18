# SPDX-License-Identifier: GPL-3.0-or-later
"""Export of lexical matrices (app/matrix.py, POST /api/export/matrix)."""
import csv
import io
import json
import zipfile

import numpy as np
import pytest

from app import matrix


def _export(corpus, **kw):
    b = io.BytesIO()
    params = matrix.write_zip(corpus, b, **kw)
    z = zipfile.ZipFile(b)
    return params, z


def _table(z, name, sep=","):
    return list(csv.reader(io.StringIO(z.read(name).decode("utf-8")), delimiter=sep))


def test_counts_by_hand(hand_corpus):
    params, z = _export(hand_corpus, attr="lemma", unit="words", group_attr="speaker")
    assert sorted(z.namelist()) == ["README.txt", "matrix.csv", "matrix_long.csv", "parameters.json", "parts.csv"]
    wide = _table(z, "matrix.csv")
    assert wide[0] == ["item", "A", "B", "C"]
    rows = {r[0]: [int(x) for x in r[1:]] for r in wide[1:]}
    assert rows["fear"] == [3, 3, 1] and rows["of"] == [2, 1, 1] and rows["terror"] == [0, 1, 1]
    assert "." not in rows and "," not in rows                    # punctuation is not a word
    assert [r[0] for r in wide[1:3]] == ["fear", "be"]             # most frequent first
    parts = _table(z, "parts.csv")
    assert parts[0] == ["part", "documents", "size"]
    sizes = {r[0]: int(r[2]) for r in parts[1:]}
    # every word is counted once: the columns of the full table sum to the sizes of the parts
    assert {k: sum(v[i] for v in rows.values()) for i, k in enumerate(["A", "B", "C"])} == sizes
    p = json.loads(z.read("parameters.json"))
    assert p == params and p["n_items"] == len(rows) and p["total_in_matrix"] == sum(sizes.values())
    assert p["columns"] == "values of speaker" and p["counted"] == "words" and not p["overlapping_parts"]
    readme = z.read("README.txt").decode()
    assert "f_ij / N_j x 1,000,000" in readme and "read.delim" in readme


def test_long_table_and_relative_frequencies(random_corpus):
    c = random_corpus
    _, z = _export(c, attr="lc", unit="nopunctnum", group_attr="year", values="relative", base=10_000)
    _, zr = _export(c, attr="lc", unit="nopunctnum", group_attr="year")
    raw = _table(zr, "matrix.csv")
    rel = _table(z, "matrix.csv")
    sizes = {r[0]: int(r[2]) for r in _table(z, "parts.csv")[1:]}
    head = raw[0][1:]
    assert rel[0] == raw[0]
    for rr, rl in zip(raw[1:], rel[1:]):
        assert rr[0] == rl[0]
        for part, f, v in zip(head, rr[1:], rl[1:]):
            assert float(v) == pytest.approx(int(f) / sizes[part] * 10_000, rel=1e-9)
    long = _table(z, "matrix_long.csv")
    assert long[0] == ["item", "part", "f", "part_size", "relative"]
    cells = {(r[0], r[1]): r for r in long[1:]}
    nonzero = {(r[0], p): int(f) for r in raw[1:] for p, f in zip(head, r[1:]) if int(f)}
    assert {k: int(v[2]) for k, v in cells.items()} == nonzero          # zero cells are left out
    for (item, part), r in cells.items():
        assert int(r[3]) == sizes[part]
        assert float(r[4]) == pytest.approx(int(r[2]) / sizes[part] * 10_000, rel=1e-9)
    # brute force on the index
    col, lc = c.attr("lc"), c.lexicon("lc")
    year = [d["year"] for d in c.docs]
    t = next(i for i in range(c.N) if not (c.is_punct[i] or c.is_num[i]))
    item, part = lc[col[t]], year[c.doc_id[t]]
    n = sum(1 for i in range(c.N) if col[i] == col[t] and year[c.doc_id[i]] == part and not (c.is_punct[i] or c.is_num[i]))
    assert int(cells[(item, part)][2]) == n


def test_filters_and_order(random_corpus):
    c = random_corpus
    full = matrix.select(c, attr="lemma", group_attr="year")
    ct, rows, n = full
    M = ct["matrix"]
    f = np.asarray(M.sum(axis=1)).ravel()
    rng = np.asarray((M > 0).sum(axis=1)).ravel()
    _, rows2, n2 = matrix.select(c, attr="lemma", group_attr="year", min_freq=100, min_range=19, max_rows=5)
    expect = [i for i in rows if f[i] >= 100 and rng[i] >= 19]
    assert list(rows2) == expect[:5] and n2 == len(expect)
    assert list(f[rows]) == sorted(f[rows], reverse=True)
    _, rows3, _ = matrix.select(c, attr="lemma", group_attr="year", item_regex="[a-z]{2}")
    assert sorted(c.lexicon("lemma")[i] for i in rows3) == sorted(l for l in (c.lexicon("lemma")[i] for i in rows) if len(l) == 2 and l.islower())
    with pytest.raises(ValueError, match="lower the thresholds"):
        matrix.select(c, attr="lemma", group_attr="year", min_freq=10 ** 9)


def test_transpose_tsv_and_documents(random_corpus):
    c = random_corpus
    _, a = _export(c, attr="pos", unit="tokens", by_doc=True, min_freq=1)
    _, b = _export(c, attr="pos", unit="tokens", by_doc=True, layout="parts_items", fmt="tsv")
    assert sorted(b.namelist()) == ["README.txt", "matrix.tsv", "matrix_long.tsv", "parameters.json", "parts.tsv"]
    wa, wb = _table(a, "matrix.csv"), _table(b, "matrix.tsv", "\t")
    assert wb[0][0] == "part" and wb[0][1:] == [r[0] for r in wa[1:]]
    assert [r[0] for r in wb[1:]] == wa[0][1:]
    assert np.array_equal(np.array([r[1:] for r in wa[1:]], int).T, np.array([r[1:] for r in wb[1:]], int))
    parts = _table(b, "parts.tsv", "\t")
    assert parts[0][:4] == ["part", "documents", "size", "file"] and {"speaker", "year", "date"} <= set(parts[0])
    assert len(parts) - 1 == c.n_docs and len({r[0] for r in parts[1:]}) == c.n_docs   # unique labels
    files = [r[3] for r in parts[1:]]
    assert files == [d["file"] for d in c.docs]
    # with all tokens and every POS, each document's column sums to its length
    tot = np.array([r[1:] for r in wa[1:]], int).sum(axis=0)
    assert tot.tolist() == c.doc_len.tolist() == [int(r[2]) for r in parts[1:]]


def test_quoting_of_awkward_items(hand_corpus):
    """Items with commas or quotes survive the round trip through the csv module."""
    _, z = _export(hand_corpus, attr="word", unit="tokens", group_attr="speaker")
    items = [r[0] for r in _table(z, "matrix.csv")[1:]]
    assert "," in items and "." in items and "U.S." in items


def test_overlap_and_errors(random_corpus):
    c = random_corpus
    sids = [c.save_subcorpus("mx-A", filters={"speaker": ["A"]})["id"],
            c.save_subcorpus("mx-AB", filters={"speaker": ["A", "B"]})["id"]]
    try:
        p, z = _export(c, attr="lemma", group_subcorpora=sids)
        assert p["overlapping_parts"] and p["columns"] == "subcorpora"
        assert "they overlap" in z.read("README.txt").decode()
    finally:
        for s in sids:
            c.delete_subcorpus(s)
    for kw in ({"layout": "x"}, {"values": "x"}, {"base": 7}, {"fmt": "xlsx"}):
        with pytest.raises(ValueError):
            matrix.write_zip(c, io.BytesIO(), group_attr="speaker", **kw)


def test_api_export_matrix(tmp_path, monkeypatch):
    from corpus_factory import random_docs, write_index
    write_index(tmp_path / "corpora" / "rand", random_docs(), "Random corpus")
    monkeypatch.setenv("CORPUS_DATA", str(tmp_path))
    import importlib
    import app.main as main
    main = importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as cl:
        r = cl.post("/api/export/matrix", json={"group_attr": "speaker", "attr": "lc", "values": "relative", "fmt": "tsv"})
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == "application/zip"
        assert 'filename="random-corpus-lc-matrix.zip"' in r.headers["content-disposition"]
        z = zipfile.ZipFile(io.BytesIO(r.content))
        assert json.loads(z.read("parameters.json"))["values_in_wide_table"] == "relative"
        assert cl.post("/api/export/matrix", json={"group_attr": "speaker", "base": 3}).status_code == 400
        assert cl.post("/api/export/matrix", json={"group_attr": "nope"}).status_code == 400
        assert cl.post("/api/export/matrix", json={"group_attr": "speaker", "min_freq": 0}).status_code == 422
