# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading projects: coding segments of whole documents (app/reading.py) and their endpoints."""
import csv
import io

import numpy as np
import pytest

from app import reading
from app.coding import CodingStore
from app.corpus import Corpus
from corpus_factory import random_docs, write_index

DIMS = [{"name": "Stance", "categories": [{"name": "fear"}, {"name": "hope"}]},
        {"name": "Agent", "categories": [{"name": "self"}, {"name": "other"}]}]


@pytest.fixture()
def st(tmp_path):
    return CodingStore(Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus")))


def _ids(pr):
    d = pr["dimensions"]
    return d[0]["id"], [c["id"] for c in d[0]["categories"]], d[1]["id"], [c["id"] for c in d[1]["categories"]]


def test_create_all_and_random(st):
    c = st.c
    pr = reading.create(st, "All", None, "all", None, None, DIMS, "A")
    assert [x["doc"] for x in pr["documents"]] == np.flatnonzero(c.doc_len > 0).tolist()
    r1 = reading.create(st, "R", None, "random", 5, 42, DIMS, "A")
    r2 = reading.create(st, "R", None, "random", 5, 42, DIMS, "A")
    assert [x["doc"] for x in r1["documents"]] == [x["doc"] for x in r2["documents"]]   # same seed, same draw
    assert len({x["doc"] for x in r1["documents"]}) == 5                                # without replacement
    sid = c.save_subcorpus("B", {"speaker": ["B"]}, {})["id"]
    rb = reading.create(st, "B", sid, "all", None, None, DIMS, "A")
    assert {c.docs[x["doc"]]["speaker"] for x in rb["documents"]} == {"B"}
    with pytest.raises(ValueError, match="number of documents"):
        reading.create(st, "R", None, "random", None, 1, DIMS, "A")
    # listed with the other coding projects
    kinds = {p["id"]: p.get("kind") for p in st.list()}
    assert kinds[pr["id"]] == "reading"


def test_document_and_segments(st):
    c = st.c
    pr = reading.create(st, "R", None, "all", None, None, DIMS, "A")
    doc = reading.document(st, pr, 3, "A")
    d = doc["doc"]
    a, b = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
    assert doc["start"] == a and len(doc["tokens"]) == b - a
    assert doc["tokens"][0][0] == c._lex["word"][c._cols["word"][a]]
    D1, (fear, hope), D2, (self_, other) = _ids(pr)
    s1 = reading.add(st, pr, "A", "segment", d, a + 2, a + 6, {D1: fear})
    s2 = reading.add(st, pr, "A", "segment", d, a + 4, a + 9, {D1: fear, D2: other})   # overlaps s1, same category
    h = reading.add(st, pr, "A", "highlight", d, a, a + 3, note="check", color="green")
    assert s1["text"] == st._text(a + 2, a + 6)
    got = reading.document(st, pr, 3, "A")
    assert [x["id"] for x in got["segments"]] == [s1["id"], s2["id"]] and got["highlights"][0]["color"] == "green"
    # several dimensions on one segment; codes merge, None clears
    reading.update(st, pr, "A", s1["id"], codes={D2: self_})
    assert s1["codes"] == {D1: fear, D2: self_}
    reading.update(st, pr, "A", s1["id"], codes={D1: None})
    assert s1["codes"] == {D2: self_}
    reading.update(st, pr, "A", s1["id"], s=a + 1)
    assert s1["s"] == a + 1 and s1["text"] == st._text(a + 1, a + 6)
    # a highlight becomes a segment
    reading.update(st, pr, "A", h["id"], to_segment=True)
    assert not reading.coder_data(pr, "A")["highlights"] and h in reading.coder_data(pr, "A")["segments"]
    reading.delete(pr, "A", h["id"])
    assert len(reading.coder_data(pr, "A")["segments"]) == 2
    for bad in [(d, a - 1, a + 2), (d, b - 1, b + 1), (d, a + 3, a + 3)]:
        with pytest.raises(ValueError, match="one document"):
            reading.add(st, pr, "A", "segment", *bad)
    with pytest.raises(ValueError, match="Unknown category"):
        reading.add(st, pr, "A", "segment", d, a, a + 1, {D1: self_})
    assert reading.check(st, pr) == 0


def test_summary_rates_and_coverage(st):
    c = st.c
    pr = reading.create(st, "R", None, "all", None, None, DIMS, "A")
    D1, (fear, hope), D2, _ = _ids(pr)
    d0, d1 = pr["documents"][0]["doc"], pr["documents"][1]["doc"]
    a0, a1 = int(c.doc_starts[d0]), int(c.doc_starts[d1])
    reading.add(st, pr, "A", "segment", d0, a0, a0 + 4, {D1: fear})
    reading.add(st, pr, "A", "segment", d0, a0 + 2, a0 + 6, {D1: fear})      # overlap: 6 tokens covered, not 8
    reading.add(st, pr, "A", "segment", d1, a1, a1 + 3, {D1: hope})
    reading.add(st, pr, "A", "segment", d1, a1 + 5, a1 + 7)                 # no category yet
    reading.set_done(pr, "A", d0, True)
    reading.set_done(pr, "A", d1, True)
    r = reading.analyse(st, pr, "A", "summary")
    words = int(c.udoc("words")[[d0, d1]].sum())
    tokens = int(c.doc_len[[d0, d1]].sum())
    stance = r["dims"][0]
    f, h = stance["categories"]
    assert r["basis"] == "done" and r["n_docs"] == 2 and r["words"] == words and r["n_segments"] == 4
    assert f["n"] == 2 and f["tokens"] == 6 and f["docs"] == 1
    assert f["per_1000"] == pytest.approx(2 / words * 1000) and f["coverage"] == pytest.approx(6 / tokens)
    assert h["n"] == 1 and stance["uncoded"] == 1 and r["dims"][1]["uncoded"] == 4
    # no document marked as read: every document of the project is the basis
    reading.set_done(pr, "A", d0, False)
    reading.set_done(pr, "A", d1, False)
    assert reading.analyse(st, pr, "A", "summary")["basis"] == "all"


def test_groups_per_document_rates_and_kruskal(st):
    from scipy import stats as sps
    c = st.c
    pr = reading.create(st, "R", None, "all", None, None, DIMS, "A")
    D1, (fear, hope), _, _ = _ids(pr)
    rng = np.random.default_rng(1)
    docs = [x["doc"] for x in pr["documents"]]
    for d in docs:
        a, b = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
        for _ in range(int(rng.integers(0, 4)) + (2 if c.docs[d]["speaker"] == "A" else 0)):
            s = int(rng.integers(a, b - 1))
            reading.add(st, pr, "A", "segment", d, s, s + 1, {D1: fear})
        reading.set_done(pr, "A", d, True)
    r = reading.analyse(st, pr, "A", "groups", dim=D1, by="attr:speaker")
    assert [g["label"] for g in r["groups"]] == ["A", "B", "C"]
    words = c.udoc("words")
    rates = {s: [] for s in "ABC"}
    for d in docs:
        n = sum(1 for x in reading.coder_data(pr, "A")["segments"] if x["doc"] == d)
        rates[c.docs[d]["speaker"]].append(n / words[d] * 1000)
    ref = sps.kruskal(*rates.values())
    assert r["tests"][0]["h"] == pytest.approx(ref.statistic) and r["tests"][0]["p"] == pytest.approx(ref.pvalue)
    assert r["tests"][0]["p_adj"] == pytest.approx(min(1, ref.pvalue * 2))          # Bonferroni over 2 categories
    assert r["groups"][0]["categories"][0]["desc"]["mean"] == pytest.approx(np.mean(rates["A"]))


def test_agreement_token_level_alpha(st):
    c = st.c
    pr = reading.create(st, "R", None, "all", None, None, DIMS, "A")
    reading.add_coder(pr, "B")
    D1, (fear, hope), _, _ = _ids(pr)
    d = pr["documents"][0]["doc"]
    a = int(c.doc_starts[d])
    n = int(c.doc_len[d])
    reading.add(st, pr, "A", "segment", d, a, a + 10, {D1: fear})
    reading.add(st, pr, "B", "segment", d, a + 5, a + 15, {D1: fear})
    with pytest.raises(ValueError, match="read by both"):
        reading.analyse(st, pr, "A", "agreement", coder2="B")
    reading.set_done(pr, "A", d, True)
    reading.set_done(pr, "B", d, True)
    r = reading.analyse(st, pr, "A", "agreement", coder2="B")
    cat = r["dims"][0]["categories"][0]
    assert r["tokens"] == n and cat["both"] == 5 and cat["jaccard"] == pytest.approx(5 / 15)
    # Krippendorff's alpha, nominal, 2 coders, by hand: N = 2n values; o(0,1) + o(1,0) = 2 x 10 disagreeing tokens
    n1 = 10 + 10                              # values 1: 10 tokens of A + 10 of B
    n0 = 2 * n - n1
    expected = 1 - (2 * n - 1) * (2 * 10) / (2 * n0 * n1)
    assert cat["alpha"] == pytest.approx(expected)
    assert cat["agreement"] == pytest.approx((n - 10) / n)
    assert r["dims"][0]["categories"][1]["alpha"] is None      # nobody used "hope": undefined


def test_scheme_change_coders_export_import(st, tmp_path):
    c = st.c
    pr = reading.create(st, "R", None, "all", None, None, DIMS, "A")
    D1, (fear, hope), D2, _ = _ids(pr)
    d = pr["documents"][0]["doc"]
    a = int(c.doc_starts[d])
    reading.add(st, pr, "A", "segment", d, a, a + 3, {D1: hope}, note="n1")
    reading.add(st, pr, "A", "highlight", d, a + 4, a + 6)
    reading.set_done(pr, "A", d, True)
    st.save(pr)
    # removing a category removes its codes
    dims = [{**pr["dimensions"][0], "categories": [pr["dimensions"][0]["categories"][0]]}, pr["dimensions"][1]]
    reading.set_scheme(pr, dims)
    assert reading.coder_data(pr, "A")["segments"][0]["codes"] == {}
    rows = reading.export_rows(st, pr)
    head = rows[0]
    assert head[:3] == ["coder", "type", "file"] and "Stance" in head and "document read" in head
    assert [r[1] for r in rows[1:]] == ["segment", "highlight"]
    seg = dict(zip(head, rows[1]))
    assert seg["start"] == 0 and seg["end"] == 3 and seg["note"] == "n1" and seg["document read"] == "yes"
    # import: a copy with a second coder is merged
    import json
    data = json.loads(json.dumps(pr))
    data["codes"]["B"] = {"segments": [], "highlights": [], "done": []}
    st.save(pr)
    cur, how, _ = st.merge_import(data)
    assert how == "merged" and set(cur["codes"]) == {"A", "B"}


def test_endpoints(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as m
    c = Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus"))
    monkeypatch.setattr(m.registry, "get", lambda name=None: c)
    cl = TestClient(m.app)
    ok = lambda r: (r.status_code == 200 or pytest.fail(r.text)) and r.json()
    pr = ok(cl.post("/api/reading", json={"name": "Lecture", "mode": "random", "n": 4, "seed": 3, "dimensions": DIMS}))
    pid = pr["id"]
    full = ok(cl.get(f"/api/coding/{pid}"))
    assert full["kind"] == "reading" and len(full["documents"]) == 4
    D1 = full["dimensions"][0]["id"]
    fear = full["dimensions"][0]["categories"][0]["id"]
    doc = ok(cl.get(f"/api/reading/{pid}/doc/0?coder=A"))
    s = ok(cl.post(f"/api/reading/{pid}/mark", json={"coder": "A", "doc": doc["doc"], "s": doc["start"] + 1,
                                                      "e": doc["start"] + 4, "codes": {D1: fear}}))
    ok(cl.put(f"/api/reading/{pid}/mark/{s['id']}", json={"coder": "A", "note": "à revoir"}))
    ok(cl.post(f"/api/reading/{pid}/done", json={"coder": "A", "doc": doc["doc"]}))
    assert ok(cl.get(f"/api/reading/{pid}/doc/0?coder=A"))["segments"][0]["note"] == "à revoir"
    res = ok(cl.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "kind": "summary"}))
    assert res["dims"][0]["categories"][0]["n"] == 1
    ok(cl.put(f"/api/coding/{pid}", json={"add_coder": "B"}))
    text = cl.get(f"/api/coding/{pid}/export.csv").text.lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][0].startswith("# Lecture | reading project | 4 documents drawn at random")
    assert rows[2][0] == "A" and rows[2][rows[1].index("note")] == "à revoir"
    assert cl.get(f"/api/coding/{pid}/export.xlsx").status_code == 200
    assert cl.post(f"/api/coding/{pid}/code", json={"coder": "A", "line": 0}).status_code == 400
    ok(cl.delete(f"/api/reading/{pid}/mark/{s['id']}?coder=A"))
    assert ok(cl.get("/api/coding"))["projects"][0]["kind"] == "reading"


def test_passages_over_concordance_lines(tmp_path, monkeypatch):
    """A KWIC project sees the reading passages that contain the whole of a line's hit, with
    dimension and category names; partial overlaps and passages whose words changed are left out."""
    from fastapi.testclient import TestClient
    import app.main as m
    c = Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus"))
    monkeypatch.setattr(m.registry, "get", lambda name=None: c)
    cl = TestClient(m.app)
    ok = lambda r: (r.status_code == 200 or pytest.fail(r.text)) and r.json()
    kp = ok(cl.post("/api/coding", json={"query": "fear", "qtype": "simple", "name": "K", "sample_size": 10, "seed": 1,
                                         "dimensions": [{"name": "stance", "categories": [{"name": "Fear"}]}]}))["id"]
    lines = CodingStore(c).load(kp)["lines"]
    ln, other = lines[0], lines[1]
    pr = reading.create(CodingStore(c), "Lecture", None, "all", None, None, DIMS, "A")
    st = CodingStore(c)
    pr = st.load(pr["id"])
    D1, (fear, _), D2, (_, oth) = _ids(pr)
    ds = int(c.doc_starts[ln["doc"]])
    s = max(ds, ln["s"] - 3)
    reading.add(st, pr, "A", "segment", ln["doc"], s, ln["e"] + 2, {D1: fear, D2: oth}, note="n1")
    reading.add(st, pr, "A", "segment", ln["doc"], ln["s"] + 1, ln["e"] + 3, {D1: fear})   # starts inside the hit
    reading.add(st, pr, "A", "highlight", ln["doc"], s, ln["e"], color="yellow")              # highlights never count
    bad = reading.add(st, pr, "A", "segment", other["doc"], other["s"], other["e"], {D1: fear})
    bad["text"] += " changed"                                                                  # as after a rebuild
    st.save(pr)
    got = ok(cl.get(f"/api/coding/{kp}/reading-passages"))["lines"]
    assert list(got) == ["0"]
    assert got["0"] == [{"pid": pr["id"], "project": "Lecture", "coder": "A", "note": "n1",
                         "codes": [{"dim": "Stance", "cat": "fear"}, {"dim": "Agent", "cat": "other"}]}]
    rid = pr["id"]
    assert cl.get(f"/api/coding/{rid}/reading-passages").status_code == 400                   # a reading project has no lines
