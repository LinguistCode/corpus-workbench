# SPDX-License-Identifier: GPL-3.0-or-later
"""Progression of queries along the selection (Corpus.progression, POST /api/progression): the
positions and cumulative counts against a brute-force recount, Silverman's bandwidth against R's
bw.nrd0, and the reflected kernel estimate against a direct sum over the reflections."""
from __future__ import annotations

import importlib
import os

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import stats
from corpus_factory import random_docs, write_index


# ------------------------------------------------------------------------------------ statistics
def test_bandwidth_matches_r():
    # R 4.3.3: bw.nrd0(c(3, 17, 17, 18, 40, 41, 41, 42, 300, 512, 999)); bw.nrd0(c(5, 5, 5, 9)); bw.nrd0(c(7, 7))
    assert stats.bw_silverman([3, 17, 17, 18, 40, 41, 41, 42, 300, 512, 999]) == pytest.approx(63.821580330203922, rel=1e-14)
    assert stats.bw_silverman([5, 5, 5, 9]) == pytest.approx(0.50900929472364109, rel=1e-14)    # IQR = 0: s
    assert stats.bw_silverman([7, 7]) == pytest.approx(5.484468548765582, rel=1e-14)            # s = 0: |x1|
    assert stats.bw_silverman([4]) is None


def _direct(x, length, h, m, images=40):
    """Sum of the Gaussian kernel over the points and all their reflections at 0 and length."""
    grid = (np.arange(m) + 0.5) * length / m
    out = np.zeros(m)
    for k in range(-images, images + 1):
        for img in (x + 2 * k * length, -x + 2 * k * length):
            out += np.exp(-0.5 * ((grid[:, None] - img[None, :]) / h) ** 2).sum(1)
    return out / (h * np.sqrt(2 * np.pi))


@pytest.mark.parametrize("h", [3.0, 15.0, 120.0, 900.0, 5000.0])
def test_reflected_kde(h):
    rng = np.random.default_rng(3)
    length, m = 1000.0, 1000
    x = np.concatenate([rng.uniform(0, length, 60), np.clip(rng.normal(30, 15, 40), 0, length - 1e-9),
                        [0.0, length]])
    est = stats.kde_reflected(x, length, h, m)
    ref = _direct(x, length, h, m)
    # linear binning on a grid of step 1: error below 1% of the maximum when h >= 3 steps
    assert np.abs(est - ref).max() <= 1e-2 * ref.max()
    assert est.sum() * length / m == pytest.approx(len(x), rel=1e-12)      # no mass lost at the ends
    assert est.min() >= -1e-9


def test_reflected_kde_flat_for_large_bandwidth():
    est = stats.kde_reflected(np.array([10.0, 20.0, 900.0]), 1000.0, 1e6, 500)
    assert np.allclose(est, 3 / 1000.0, rtol=1e-9)     # all reflections: the uniform rate n / length


# ------------------------------------------------------------------------------------ corpus
def brute_positions(c, cql, dm, unit, flt=None):
    s, e = c.hits(cql)
    if flt:
        s, e = c._apply_filter(s, e, flt)
    keep = dm[c.doc_id] & (np.ones(c.N, bool) if c.unit_masks[unit] is None else c.unit_masks[unit])
    out = []
    for t in s:
        if dm[c.doc_id[t]]:
            out.append(max(int(keep[:t + 1].sum()) - 1, 0))     # kept tokens before, or the previous kept one
    return sorted(out), int(keep.sum())


@pytest.fixture(scope="module")
def corp(tmp_path_factory):
    from app.corpus import Corpus
    c = Corpus(write_index(tmp_path_factory.mktemp("prog") / "rand", random_docs(seed=4), "Random"))
    c.save_subcorpus("B and C", filters={"speaker": ["B", "C"]})
    return c


@pytest.mark.parametrize("unit", ["tokens", "words", "nopunctnum"])
def test_positions_and_cumulative(corp, unit, monkeypatch):
    c = corp
    sid = next(s["id"] for s in c.subcorpora if s["name"] == "B and C")
    flt = {"mode": "pos", "attr": "lemma", "value": "war|peace", "left": 3, "right": 3}
    for sel in (None, sid):
        dm = c.doc_mask(sel)
        r = c.progression(['[lemma="fear"]', '[lemma="hope"]', '[word="nothing-matches"]'], sel, flt=flt, unit=unit)
        assert r["docs"] == int(dm.sum()) and r["unit_size"] == int(c.udoc(unit)[dm].sum())
        for k, (cql, s) in enumerate(zip(['[lemma="fear"]', '[lemma="hope"]', '[word="nothing-matches"]'], r["series"])):
            want, n_pos = brute_positions(c, cql, dm, unit, flt if k == 0 else None)
            assert r["size"] == n_pos
            assert s["positions"] == want and s["hits"] == len(want)
            assert s["pm"] == pytest.approx(len(want) / r["unit_size"] * 1e6)
            if len(want) >= 2:
                d = s["density"]
                assert d["rule"] == "silverman" and d["bandwidth"] == pytest.approx(stats.bw_silverman(np.array(want) + 0.5))
                assert np.mean(d["values"]) == pytest.approx(s["pm"], rel=1e-6)   # the mean is the relative frequency
                # one grid point per token: the estimate is the exact sum over the reflections
                g = r["grid"]
                xs = (np.arange(g) + 0.5) * n_pos / g
                direct = np.zeros(g)
                for k2 in range(-3, 4):
                    for img in (np.array(want) + 0.5 + 2 * k2 * n_pos, -(np.array(want) + 0.5) + 2 * k2 * n_pos):
                        direct += np.exp(-0.5 * ((xs[:, None] - img[None, :]) / d["bandwidth"]) ** 2).sum(1)
                direct *= 1e6 / (d["bandwidth"] * np.sqrt(2 * np.pi)) * n_pos / r["unit_size"]
                assert np.abs(np.array(d["values"]) - direct).max() <= 1e-4 * direct.max()
            else:
                assert s["density"] is None
        # document starts: the number of kept tokens before each selected document
        keep = dm[c.doc_id] & (np.ones(c.N, bool) if c.unit_masks[unit] is None else c.unit_masks[unit])
        starts = sorted({int(keep[:c.doc_starts[i]].sum()) for i in np.flatnonzero(dm)[1:]})
        assert r["doc_starts"] == starts
    # above PROG_EXACT hits: F on the grid, exact at its points
    monkeypatch.setattr(type(c), "PROG_EXACT", 10)
    r = c.progression(['[lemma="fear"]'], unit=unit)
    s = r["series"][0]
    want, n_pos = brute_positions(c, '[lemma="fear"]', np.ones(c.n_docs, bool), unit)
    assert "positions" not in s and len(s["cumulative"]) == r["grid"] + 1
    grid = np.arange(r["grid"] + 1) * n_pos / r["grid"]
    assert s["cumulative"] == [int(np.sum(np.array(want) < x)) for x in grid]
    assert s["cumulative"][-1] == s["hits"]


def test_bandwidth_options_and_errors(corp, monkeypatch):
    c = corp
    r = c.progression(['[lemma="fear"]', '[lemma="war"]'], bandwidth=250)
    assert {s["density"]["bandwidth"] for s in r["series"]} == {250.0}
    assert all(s["density"]["rule"] == "fixed" and not s["density"]["clamped"] for s in r["series"])
    monkeypatch.setattr(type(c), "PROG_KDE_GRID", 16)
    r = c.progression(['[lemma="fear"]'], bandwidth=3)
    d = r["series"][0]["density"]
    assert r["kde_grid"] == 16 and d["clamped"] and d["requested"] == 3 and d["bandwidth"] == pytest.approx(3 * r["size"] / 16)
    with pytest.raises(ValueError, match="At most 8"):
        c.progression(['[lemma="fear"]'] * 9)
    from app.cql import CQLError
    with pytest.raises(CQLError, match=r"Query 2"):
        c.progression(['[lemma="fear"]', '[lemma="fear"'])


# ------------------------------------------------------------------------------------ API
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    os.environ["CORPUS_DATA"] = str(data)
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def test_progression_endpoint(client):
    r = client.post("/api/progression", json={"query": "fear", "qtype": "simple", "queries": ["hope", " ", "war"],
                                              "unit": "words"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert [s["query"] for s in j["series"]] == ["fear", "hope", "war"] and j["unit"] == "words"
    freq = client.post("/api/frequency", json={"query": "fear", "qtype": "simple", "by": "doc", "unit": "words"}).json()
    assert j["series"][0]["hits"] == freq["summary"]["total"]
    assert j["series"][0]["pm"] == pytest.approx(freq["summary"]["pm"])
    bad = client.post("/api/progression", json={"query": '[lemma="fear"]', "qtype": "cql", "queries": ['[lemma="x"']})
    assert bad.status_code == 400 and "Query 2" in bad.json()["detail"]
    assert client.post("/api/progression", json={"query": "fear", "queries": ["a"] * 8}).status_code == 422
    assert client.post("/api/progression", json={"query": "fear", "bandwidth": 0}).status_code == 422
