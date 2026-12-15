"""Smoke test of every API endpoint on the random corpus: status 200 and the expected keys."""
import csv
import importlib
import io
import json
import os

import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index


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


Q = {"query": "fear", "qtype": "simple"}


def ok(resp):
    assert resp.status_code == 200, resp.text
    return resp.json() if resp.headers["content-type"].startswith("application/json") else resp.text


def test_corpus_info_and_page(client):
    assert ok(client.get("/api/corpora"))["default"] == "rand"
    assert ok(client.get("/api/info"))["tokens"] > 1000
    assert client.get("/").status_code == 200


def test_search_tools(client):
    k = ok(client.post("/api/kwic", json={**Q, "sort": "left1"}))
    assert k["total"] > 0 and k["lines"]
    assert "node" in ok(client.post("/api/kwic.csv", json=Q)).splitlines()[0]
    ok(client.post("/api/kwic", json={**Q, "sample": {"n": 10, "seed": 1, "per_doc": 1}}))
    ok(client.post("/api/context", json={"start": 5, "end": 6}))
    ok(client.post("/api/frequency", json={**Q, "attr": "speaker"}))
    ok(client.post("/api/frequency", json={**Q, "by": "doc"}))
    ok(client.post("/api/collocations", json={**Q, "min_fab": 1, "min_fb": 1}))
    ok(client.post("/api/collocations/groups", json={**Q, "group_attr": "speaker", "min_fab": 1, "min_fb": 1}))
    ok(client.post("/api/compare", json={**Q, "group_attr": "speaker", "n_boot": 100}))
    ok(client.post("/api/time", json={**Q, "time_attr": "year", "n_boot": 100}))
    ok(client.post("/api/ufa", json={**Q, "time_attr": "year", "bin_size": 4, "min_node": 2, "min_fab": 1}))
    for path, extra in (("/api/collocations", {}), ("/api/collocations/groups", {"group_attr": "speaker"}),
                        ("/api/ufa", {"time_attr": "year", "bin_size": 4, "min_node": 2})):
        res = ok(client.post(path, json={**Q, **extra, "min_fab": 1, "min_fb": 1, "expected": "span"}))
        assert res["expected"] == "span"
    assert client.post("/api/collocations", json={**Q, "expected": "bogus"}).status_code == 422


def test_cql_error_is_400(client):
    r = client.post("/api/kwic", json={"query": '[lemma="("]', "qtype": "cql"})
    assert r.status_code == 400 and "detail" in r.json()


def test_subcorpora_and_keywords(client):
    subs = ok(client.post("/api/subcorpora/split", json={"attr": "speaker"}))["subcorpora"]
    sid = {s["name"]: s["id"] for s in subs}
    a, b = sid["speaker: A"], sid["speaker: B"]
    ok(client.post("/api/keywords", json={"focus": a, "min_freq": 1}))
    ok(client.post("/api/keywords", json={"focus": a, "ref_type": "subcorpus", "ref_id": b, "min_freq": 1}))
    ok(client.post("/api/keywords", json={"focus": a, "basis": "texts", "min_freq": 1}))
    ok(client.post("/api/kwic", json={**Q, "subcorpus": a}))
    ok(client.delete(f"/api/subcorpora/{b}"))


def test_reference_list(client):
    files = {"file": ("ref.csv", "#total,1000000\nfear,100\nhope,50\nnation,10\n", "text/csv")}
    assert "ref.csv" in ok(client.post("/api/reference", files=files))["reference_lists"]
    ok(client.post("/api/keywords", json={"ref_type": "list", "ref_list": "ref.csv", "min_freq": 1}))


def test_corpus_tools(client):
    ok(client.post("/api/diversity", json={"window": 20, "group_attr": "speaker"}))
    ok(client.post("/api/patterns", json={"lemma": "fear", "group_attr": "speaker"}))
    ok(client.post("/api/shell", json={"nouns": ["fact", "idea"]}))
    d = ok(client.post("/api/duplicates", json={}))
    assert d["clusters"]
    f = d["clusters"][0]["docs"][-1]["file"]
    assert ok(client.post("/api/exclusions", json={"add": {f: "duplicate"}}))["excluded"]
    ok(client.post("/api/exclusions", json={"clear": True}))
    ok(client.get("/api/exclusions"))
    ok(client.post("/api/similar", json={"lemma": "fear", "min_freq": 2}))


def test_lexicons(client):
    lid = ok(client.post("/api/lexicons", json={"name": "emo", "text": "fear\thostile\nhope\tpositive\nwar*\thostile"}))["id"]
    files = {"file": ("nrc.txt", "fear\tfear\t1\nhope\tfear\t0\n", "text/plain")}
    ok(client.post("/api/lexicons/upload", files=files))
    ok(client.get(f"/api/lexicons/{lid}"))
    r = ok(client.post(f"/api/lexicons/{lid}/analyse", json={"category": "hostile", "group_attr": "speaker"}))
    assert r
    ok(client.post(f"/api/lexicons/{lid}/stop", json={"category": "hostile", "add": ["war"]}))
    ok(client.put(f"/api/lexicons/{lid}/category", json={"category": "calm", "words": ["peace"]}))
    ok(client.delete(f"/api/lexicons/{lid}"))
    assert ok(client.get("/api/lexicons"))["lexicons"]


def test_coding_project(client):
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    pr = ok(client.post("/api/coding", json={**Q, "name": "fear", "sample_size": 20, "seed": 3, "dimensions": dims}))
    pid = pr["id"]
    full = ok(client.get(f"/api/coding/{pid}"))
    dim = full["dimensions"][0]
    for line in range(10):
        for coder in ("A", "B"):
            if coder == "B" and line == 0:
                ok(client.put(f"/api/coding/{pid}", json={"add_coder": "B"}))
            cat = dim["categories"][(line + (coder == "B" and line % 3 == 0)) % 2]["id"]
            ok(client.post(f"/api/coding/{pid}/code", json={"coder": coder, "line": line, "dim": dim["id"],
                                                             "cat": cat}))
    ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "kind": "summary", "dim": dim["id"]}))
    ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "kind": "crosstab", "dim": dim["id"],
                                                         "by": "attr:speaker", "n_sim": 200}))
    ag = ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "coder2": "B", "kind": "agreement",
                                                              "dim": dim["id"]}))
    assert ag
    ok(client.put(f"/api/coding/{pid}", json={"sample_size": 30}))
    assert "Sense" in ok(client.get(f"/api/coding/{pid}/export.csv"))
    proj = client.get(f"/api/coding/{pid}/project.json").content
    ok(client.post("/api/coding/import", files={"file": ("p.json", proj, "application/json")}))
    assert json.loads(proj)["id"] == pid
    ok(client.delete(f"/api/coding/{pid}"))


def test_cochran_sample_endpoints(client):
    from app import sampling
    size = ok(client.post("/api/sample-size", json={**Q, "cochran": {"margin": 0.1}}))
    assert size["n"] == sampling.cochran(size["N"], margin=0.1)["n"] and size["eligible"] == size["N"]
    capped = ok(client.post("/api/sample-size", json={**Q, "per_doc": 1, "seed": 4}))
    assert capped["eligible"] <= capped["N"] and capped["margin"] == 0.05
    k = ok(client.post("/api/kwic", json={**Q, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))
    assert k["total"] == size["n"] and k["sample"]["cochran"]["n"] == size["n"]
    text = ok(client.post("/api/kwic.csv", json={**Q, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))
    first, header, *rows = list(csv.reader(io.StringIO(text)))
    first = first[0]
    assert first.startswith("# random sample") and "Cochran (1977)" in first and "seed 5" in first
    assert "node" in header and len(rows) == size["n"]
    assert f"query: {k['cql']}" in first
    assert "#" not in ok(client.post("/api/kwic.csv", json=Q)).splitlines()[0]   # no sample: unchanged
    for bad in ({"margin": 0}, {"confidence": 1.5}, {"bogus": 1}):
        r = client.post("/api/kwic", json={**Q, "sample": {"seed": 1, "cochran": bad}})
        assert r.status_code == 400, bad
        assert client.post("/api/kwic.csv", json={**Q, "sample": {"seed": 1, "cochran": bad}}).status_code == 400
        assert client.post("/api/sample-size", json={**Q, "cochran": bad}).status_code == 400
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    pr = ok(client.post("/api/coding", json={**Q, "name": "c", "seed": 5, "cochran": {"margin": 0.1},
                                             "dimensions": dims}))
    full = ok(client.get(f"/api/coding/{pr['id']}"))
    assert full["cochran"]["n"] == size["n"] == len(full["view"]) == full["sample_size"]
    # the coding project draws the same lines as the concordance sample with the same seed
    assert sorted(v["start"] for v in full["view"]) == sorted(ln["start"] for ln in ok(client.post(
        "/api/kwic", json={**Q, "page_size": 500, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))["lines"])
    assert f"Cochran (1977) n = {size['n']}" in \
        ok(client.get(f"/api/coding/{pr['id']}/export.csv")).splitlines()[0]
    ok(client.delete(f"/api/coding/{pr['id']}"))
