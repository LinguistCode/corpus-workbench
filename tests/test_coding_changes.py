# SPDX-License-Identifier: GPL-3.0-or-later
"""Coding projects: changing the query of a project (the lines still drawn keep their codes),
removing lines from the sample by hand, and the library of saved dimensions."""
import csv
import importlib
import io
import itertools
import json
import os

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy import stats as sps

from app.coding import CodingStore, DimensionLibrary, _key, merge_order
from corpus_factory import random_docs, write_index

DIMS = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]


@pytest.fixture()
def store(random_corpus, tmp_path):
    random_corpus.data_dir = tmp_path          # projects of this test only
    return CodingStore(random_corpus)


def _new(store, cql="[lc=\"fear\"]", n=20, seed=3, cap=0):
    return store.create("p", cql, None, "word", None, n, seed, cap, DIMS, "A")


def _code_all(store, pr, coder="A"):
    d = pr["dimensions"][0]
    for i in range(len(pr["lines"])):
        store.set_code(pr, coder, i, d["id"], d["categories"][i % 2]["id"], note=f"n{i}")


def _codes_by_hit(pr, coder="A"):
    return {(pr["lines"][int(k)]["s"], pr["lines"][int(k)]["e"]): v for k, v in pr["codes"][coder].items()}


# ---------------------------------------------------------------- the order of a changed query
def test_merge_order_is_uniform():
    """Starting from a uniformly random order of the old hits, every order of the new hits is
    equally likely (chi-squared goodness of fit over the 4! = 24 orders)."""
    old, new = np.array([1, 2, 3, 4]), np.array([2, 3, 5, 6])
    perms = {p: k for k, p in enumerate(itertools.permutations(new.tolist()))}
    counts = np.zeros(len(perms))
    rng = np.random.default_rng(0)
    trials = 24000
    for t in range(trials):
        prev = old[rng.permutation(len(old))]
        counts[perms[tuple(merge_order(prev, new, np.random.default_rng([7, t])).tolist())]] += 1
    assert sps.chisquare(counts).pvalue > 1e-3


def test_merge_order_keeps_old_hits_in_their_order():
    prev = np.array([9, 4, 7, 1, 3])
    out = merge_order(prev, np.array([1, 3, 4, 8, 10]), np.random.default_rng(1))
    assert sorted(out.tolist()) == [1, 3, 4, 8, 10]
    assert [x for x in out.tolist() if x in (1, 3, 4)] == [4, 1, 3]
    # a query whose hits are a subset of the old ones: the old order restricted, nothing new
    assert merge_order(prev, np.array([3, 4, 9]), np.random.default_rng(1)).tolist() == [9, 4, 3]


def test_unchanged_project_samples_like_the_concordance(store):
    pr = _new(store, n=12, seed=5, cap=2)
    s, e = store._hits(pr)
    assert np.array_equal(store._order(pr, s, e), store.c.sample_order(s, 5, 2))
    assert [ln["s"] for ln in pr["lines"]] == s[store.c.sample_order(s, 5, 2)[:12]].tolist()


def test_changed_query_is_a_simple_random_sample(store):
    """After a change to a query that overlaps the old one (neither contains the other), each hit
    of the new query is in the sample of n lines with probability n / N (over seeds)."""
    q0, q1 = '[lc="fear|hope"]', '[lc="hope|war"]'
    s1, e1 = store._hits({"cql": q1})
    n, seeds = 6, 3000
    inc = np.zeros(len(s1))
    pos = {k: i for i, k in enumerate(_key(s1, e1).tolist())}
    for seed in range(seeds):
        pr = {"seed": seed, "max_per_doc": 0, "history": [{"cql": q0}], "cql": q1}
        for i in store._order(pr, s1, e1)[:n]:
            inc[pos[_key(s1[i], e1[i]).item()]] += 1
    # each count is Binomial(seeds, n/N): no hit outside 5 standard deviations
    p = n / len(s1)
    assert np.abs(inc - seeds * p).max() < 5 * np.sqrt(seeds * p * (1 - p))


# ---------------------------------------------------------------- changing the query of a project
def test_narrower_query_keeps_the_codes_of_the_lines_still_drawn(store):
    pr = _new(store, '[lc="fear|hope"]', n=30)
    _code_all(store, pr)
    before = _codes_by_hit(pr)
    old_hits = {(ln["s"], ln["e"]) for ln in pr["lines"]}
    words = {(ln["s"], ln["e"]): ln["node"].lower() for ln in pr["lines"]}
    dry = store.requery(pr, '[lc="fear"]', None, "word", None, dry_run=True)
    assert pr["cql"] == '[lc="fear|hope"]' and "history" not in pr          # dry run: nothing changed
    res = store.requery(pr, '[lc="fear"]', None, "word", None)
    assert res == dry
    still = {h for h in old_hits if words[h] == "fear"}
    # a subset of the old hits: every old line that is still a hit stays, with its codes and note
    assert res["kept"] == len(still) == res["kept_coded"]
    assert res["dropped"] == 30 - len(still) and res["added"] == res["n"] - len(still) and res["n"] == 30
    assert _codes_by_hit(pr) == {h: before[h] for h in still}
    assert all(ln["node"].lower() == "fear" for ln in pr["lines"])
    # the kept lines come first, in their old order
    assert [(ln["s"], ln["e"]) for ln in pr["lines"][:len(still)]] == [h for h in before if h in still]
    assert pr["history"][0]["cql"] == '[lc="fear|hope"]' and pr["history"][0]["lines"] == 30
    assert pr["total_hits"] == len(store._hits(pr)[0])
    # the sample is the first n hits of the project's order (reproducible from the saved project)
    s, e = store._hits(pr)
    o = store._order(json.loads(json.dumps(pr)), s, e)
    assert [(ln["s"], ln["e"]) for ln in pr["lines"]] == list(zip(s[o[:30]].tolist(), e[o[:30]].tolist()))


def test_wider_query_then_enlarged_sample(store):
    pr = _new(store, '[lc="fear"]', n=10, seed=11)
    _code_all(store, pr)
    before = _codes_by_hit(pr)
    res = store.requery(pr, '[lc="fear|war"]', None, "word", None, sample_size=15)
    assert res["n"] == 15 and res["kept"] + res["added"] == 15 and res["kept"] + res["dropped"] == 10
    assert all(_codes_by_hit(pr)[h] == before[h] for h in _codes_by_hit(pr))
    assert len(_codes_by_hit(pr)) == res["kept"]
    lines = [(ln["s"], ln["e"]) for ln in pr["lines"]]
    store.extend(pr, 25)          # enlarging continues the same order: the first 15 lines stay
    s, e = store._hits(pr)
    o = store._order(pr, s, e)
    assert [(ln["s"], ln["e"]) for ln in pr["lines"]] == list(zip(s[o[:25]].tolist(), e[o[:25]].tolist()))
    assert [(ln["s"], ln["e"]) for ln in pr["lines"][:15]] == lines


def test_requery_with_cap_and_every_hit(store):
    pr = _new(store, '[lc="fear|hope"]', n=0, cap=2)
    res = store.requery(pr, '[lc="hope"]', None, "word", None, sample_size=0)
    s, _ = store._hits(pr)
    assert res["n"] == res["eligible"] == len(pr["lines"])
    docs = np.bincount([ln["doc"] for ln in pr["lines"]])
    assert docs.max() <= 2 and pr["max_per_doc"] == 2 and len(s) >= len(pr["lines"])
    with pytest.raises(ValueError, match="no hits"):
        store.requery(pr, '[lc="zzz"]', None, "word", None)


# ---------------------------------------------------------------- lines removed by hand
def test_removed_lines_leave_counts_and_analyses(store):
    pr = _new(store, n=12)
    _code_all(store, pr)
    full = store.analyse(pr, "A", "summary")
    store.set_removed(pr, 0, True)
    store.set_removed(pr, 1, True)
    sm = store.summary(pr)
    assert sm["n_lines"] == 10 and sm["n_removed"] == 2 and sm["progress"]["A"] == 10
    res = store.analyse(pr, "A", "summary")
    assert res["n_lines"] == 10 and res["dims"][0]["coded"] == 10 and res["notes"] == 10
    assert sum(c["n"] for c in res["dims"][0]["categories"]) == full["dims"][0]["coded"] - 2
    ct = store.analyse(pr, "A", "crosstab", pr["dimensions"][0]["id"], "attr:speaker", n_sim=0)
    assert ct["n"] == 10 and ct["n_uncoded"] == 0
    head, *rows = store.export_rows(pr)
    assert head[:3] == ["line", "removed", "file"] and [r[1] for r in rows[:3]] == ["yes", "yes", ""]
    assert pr["codes"]["A"]["0"]          # the codes of a removed line are kept
    store.set_removed(pr, 0, False)
    assert store.summary(pr)["n_lines"] == 11
    with pytest.raises(ValueError):
        store.set_removed(pr, 99, True)


def test_dimension_library(tmp_path):
    lib = DimensionLibrary(tmp_path)
    assert lib.list() == []
    lib.save("Sense", ["emotion", "other", "emotion", " "])
    lib.save("Animacy", [{"name": "human"}, {"name": "non-human"}])
    lib.save("Sense", ["emotion", "concern", "other"])          # same name: replaced
    assert [(d["name"], d["categories"]) for d in lib.list()] == [
        ("Animacy", ["human", "non-human"]), ("Sense", ["emotion", "concern", "other"])]
    for bad in (("", ["a", "b"]), ("X", ["a"])):
        with pytest.raises(ValueError):
            lib.save(*bad)
    assert [d["name"] for d in lib.delete("Sense")] == ["Animacy"]
    (tmp_path / "coding-dimensions.json").write_text("{broken", encoding="utf-8")
    assert lib.list() == []


# ---------------------------------------------------------------- API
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


def ok(r):
    assert r.status_code == 200, r.text
    return r.json() if r.headers["content-type"].startswith("application/json") else r.text


def test_api(client):
    pid = ok(client.post("/api/coding", json={"query": "\"fear|hope\"", "qtype": "cql", "default_attr": "lc",
                                             "sample_size": 15, "seed": 2, "dimensions": DIMS}))["id"]
    pr = ok(client.get(f"/api/coding/{pid}"))
    d = pr["dimensions"][0]
    for i in range(15):
        ok(client.post(f"/api/coding/{pid}/code", json={"coder": "A", "line": i, "dim": d["id"],
                                                         "cat": d["categories"][0]["id"]}))
    body = {"query": "fear", "qtype": "simple"}
    dry = ok(client.post(f"/api/coding/{pid}/requery", json={**body, "dry_run": True}))
    assert ok(client.get(f"/api/coding/{pid}"))["cql"] == pr["cql"]
    res = ok(client.post(f"/api/coding/{pid}/requery", json=body))
    assert {k: res[k] for k in dry} == dry and res["summary"]["query_changes"] == 1
    pr2 = ok(client.get(f"/api/coding/{pid}"))
    assert pr2["query_text"] == "fear" and len(pr2["view"]) == 15 and len(pr2["codes"]["A"]) == dry["kept_coded"]
    ok(client.post(f"/api/coding/{pid}/line", json={"line": 0, "removed": True}))
    pr3 = ok(client.get(f"/api/coding/{pid}"))
    assert pr3["view"][0]["removed"] and pr3["summary"]["n_removed"] == 1
    first, head, *rows = list(csv.reader(io.StringIO(ok(client.get(f"/api/coding/{pid}/export.csv")).lstrip("\ufeff"))))
    assert "query until" in first[0] and "1 lines removed" in first[0] and head[1] == "removed"
    xl = client.get(f"/api/coding/{pid}/export.xlsx")
    assert xl.status_code == 200
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(xl.content))
    assert [c.value for c in wb["Coding"][1]][:3] == ["line", "removed", "file"]
    assert any(r[0].value == "Changes" for r in wb["Parameters"].iter_rows())
    assert client.post(f"/api/coding/{pid}/line", json={"line": 999, "removed": True}).status_code == 400
    # the library of dimensions
    assert ok(client.post("/api/coding-dimensions", json={"name": "Sense", "categories": ["a", "b"]}))["dimensions"]
    assert ok(client.get("/api/coding-dimensions"))["dimensions"][0]["categories"] == ["a", "b"]
    assert client.post("/api/coding-dimensions", json={"name": "Sense", "categories": ["a"]}).status_code == 400
    assert ok(client.delete("/api/coding-dimensions", params={"name": "Sense"}))["dimensions"] == []
    ok(client.delete(f"/api/coding/{pid}"))
