# SPDX-License-Identifier: GPL-3.0-or-later
"""USAS semantic tags (annotation/usas.py): tag descriptions, the tagging of an index with PyMUSAS
(when installed), its faster multi-word matching (same results as PyMUSAS's own), and the sem
attribute in the app: CQL, word list, keywords (key semantic domains), endpoints, jobs."""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import subprocess
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from corpus_factory import HAND_DOCS, random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
FAKE = Path(__file__).resolve().parent / "fake_tools"
sys.path.insert(0, str(ROOT))
from annotation import usas  # noqa: E402

H = {"X-Corpus-App": "1"}
HAS_EN = usas.model_status()["en"][0]
HAS_FR = usas.model_status()["fr"][0]
needs_en = pytest.mark.skipif(not HAS_EN, reason="PyMUSAS or en_dual_none_contextual not installed")
warnings.filterwarnings("ignore", message="Overwritten the spaCy Token extension")


# --------------------------------------------------------------------------- tag descriptions
def test_tagset_file():
    t = usas.tagset()
    assert len(t) == 453
    assert t["M1"] == "Moving, coming and going" and t["Z99"] == "Unmatched" and t["E5-"] == "Fear/shock"
    assert t["K6"] == "Children’s games and toys"           # the source file was Windows-1252


@pytest.mark.parametrize("tag, desc", [
    ("E5-", "Fear/shock"),
    ("A1.7+++", "Constraint (+++)"),                         # superlative not listed: the + entry, marked
    ("A5.1++", "Evaluation: Good (++)"),
    ("Z1mf", "Personal names [male, female]"),
    ("W3/M4", "Geographical terms / Sailing, swimming, etc."),
    ("S3.1/S2mf", "Personal relationship: General / People [male, female]"),
    ("PUNCT", "Punctuation"),
    ("Df", "Df (not in the USAS tagset)"),
    ("Q2.2i", "Speech acts [semantic idiom]"),
])
def test_describe(tag, desc):
    assert usas.describe(tag) == desc


# --------------------------------------------------------------------------- a sem column for app tests
def with_sem(corpus_dir: Path, tag_of) -> Path:
    """Add a sem column computed from each token's lemma (no PyMUSAS needed)."""
    idx = corpus_dir / "index"
    lem = np.load(idx / "lemma.npy")
    llex = json.loads((idx / "lemma.lex.json").read_text(encoding="utf-8"))
    tags = [tag_of(llex[i]) for i in lem]
    lex = sorted(set(tags))
    np.save(idx / "sem.npy", np.array([lex.index(t) for t in tags], np.int32))
    (idx / "sem.lex.json").write_text(json.dumps(lex), encoding="utf-8")
    meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
    meta["attrs"].append("sem")
    meta["semantic_tags"] = {"tagger": "test", "model": "test"}
    (idx / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return corpus_dir


SEM = {"fear": "E5-", "hope": "X2.6+", "war": "G3", "peace": "G3-", "nation": "G1.1c", "people": "S2mf", ".": "PUNCT"}


def sem_of(lemma):
    return SEM.get(lemma, "Z99")


@pytest.fixture()
def client(tmp_path):
    for k in ("CORPUS_DESKTOP", "CORPUS_PASSWORD", "CORPUS_JOBS", "CORPUS_CONFIG"):
        os.environ.pop(k, None)
    data = tmp_path / "data"
    with_sem(write_index(data / "corpora" / "rand", random_docs(), "Random corpus"), sem_of)
    write_index(data / "corpora" / "plain", random_docs(seed=3), "Plain corpus")
    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(tmp_path / "cfg"), CORPUS_JOBS="1")
    import app.main as m
    m = importlib.reload(m)
    with TestClient(m.app) as c:
        yield c, data, m
    for k in ("CORPUS_JOBS", "CORPUS_CONFIG"):
        os.environ.pop(k, None)


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_sem_in_the_app(client):
    c, data, m = client
    info = ok(c.get("/api/info?corpus=rand"))
    assert "sem" in info["attrs"] and info["semantic_tags"]["model"] == "test"
    assert ok(c.get("/api/info?corpus=plain"))["semantic_tags"] is None
    labels = ok(c.get("/api/semtags?corpus=rand"))
    assert labels["E5-"] == "Fear/shock" and labels["Z99"] == "Unmatched" and set(labels) == set(SEM.values()) | {"Z99"}
    assert ok(c.get("/api/semtags?corpus=plain")) == {}
    # CQL on sem; concordance tokens carry the tag
    corpus = m.registry.get("rand")
    lem = [corpus.lexicon("lemma")[i] for i in corpus._cols["lemma"]]
    r = ok(c.post("/api/kwic", json={"corpus": "rand", "query": '[sem="E5-"]', "qtype": "cql", "page_size": 5}))
    assert r["total"] == lem.count("fear")
    tok = r["lines"][0]["node"][0]
    assert len(tok) == 6 and tok[4] == "E5-"                            # word, lemma, tag, pos, sem, ws
    assert len(ok(c.post("/api/kwic", json={"corpus": "plain", "query": "fear"}))["lines"][0]["node"][0]) == 5
    r = ok(c.post("/api/kwic", json={"corpus": "rand", "query": '[sem="G3.*"]', "qtype": "cql"}))
    assert r["total"] == lem.count("war") + lem.count("peace")
    # word list of semantic tags
    wl = ok(c.post("/api/wordlist", json={"corpus": "rand", "attr": "sem", "unit": "tokens"}))
    got = {row["item"]: row["f"] for row in wl["rows"]}
    assert got["E5-"] == lem.count("fear") and got["PUNCT"] == lem.count(".")
    # key semantic domains: a subcorpus against the rest
    sid = ok(c.post("/api/subcorpora", json={"corpus": "rand", "name": "A", "filters": {"speaker": ["A"]}}))["id"]
    kw = ok(c.post("/api/keywords", json={"corpus": "rand", "focus": sid, "ref_type": "rest", "attr": "sem",
                                          "p_max": 1, "min_freq": 1}))
    assert kw["rows"] and all(r["item"] in labels for r in kw["rows"])
    # frequency by node
    fr = ok(c.post("/api/frequency", json={"corpus": "rand", "query": '[pos="NOUN"]', "qtype": "cql", "by": "node", "attr": "sem"}))
    assert {r["value"] for r in fr["rows"]} <= set(labels)


def test_sem_export(client):
    c, data, m = client
    v = c.get("/api/export", params={"corpus": "rand", "format": "vert"}).text
    tok = [x for x in v.splitlines() if not x.startswith("<")]
    assert all(len(x.split("\t")) == 5 for x in tok) and "fear\tNN\tfear\tNOUN\tE5-" in tok


def test_semtags_job_refusals(client):
    c, data, m = client
    meta_p = data / "corpora" / "plain" / "index" / "meta.json"
    r = c.post("/api/manage/semtags", json={"corpus": "plain"}, headers=H)
    assert r.status_code == 400 and "language is not known" in r.json()["detail"]
    meta = json.loads(meta_p.read_text())
    meta["language"] = "de"
    meta_p.write_text(json.dumps(meta))
    r = c.post("/api/manage/semtags", json={"corpus": "plain"}, headers=H)
    assert r.status_code == 400 and "English and French" in r.json()["detail"]
    rows = {x["id"]: x for x in ok(c.get("/api/corpora"))["corpora"]}
    assert rows["rand"]["semantic_tags"] and not rows["plain"]["semantic_tags"]


# --------------------------------------------------------------------------- PyMUSAS
def hand_index(tmp_path, lang="en"):
    d = write_index(tmp_path / "h", HAND_DOCS, "Hand")
    p = d / "index" / "meta.json"
    meta = json.loads(p.read_text())
    meta["language"] = lang
    p.write_text(json.dumps(meta))
    return d / "index"


def sem_tokens(idx):
    s = np.load(idx / "sem.npy")
    lex = json.loads((idx / "sem.lex.json").read_text(encoding="utf-8"))
    return [lex[i] for i in s]


@needs_en
def test_tag_index(tmp_path):
    idx = hand_index(tmp_path)
    st = usas.tag_index(idx, log=lambda m: None)
    tags = sem_tokens(idx)
    words = [json.loads((idx / "word.lex.json").read_text())[i] for i in np.load(idx / "word.npy")]
    assert len(tags) == len(words) == st["tokens"] == 41
    t = {}
    for w, x in zip(words, tags):
        t.setdefault(w, x)                                    # first occurrence
    assert t["fear"] == "E5-" and t["afraid"] == "E5-" and t["war"] == "G3" and t["."] == "PUNCT" and t[","] == "PUNCT"
    assert t["very"] == "A13.3" and t["God-fearing"] == "Z99"
    meta = json.loads((idx / "meta.json").read_text())
    assert meta["attrs"][-1] == "sem" and meta["semantic_tags"]["model"] == "en_dual_none_contextual 0.3.3"
    assert meta["semantic_tags"]["unmatched"] == pytest.approx(tags.count("Z99") / 41)
    # tagging again replaces the column and keeps one sem attribute
    usas.tag_index(idx, log=lambda m: None)
    assert json.loads((idx / "meta.json").read_text())["attrs"].count("sem") == 1
    from app.corpus import Corpus
    c = Corpus(idx.parent)
    assert c.kwic('[sem="E5-"]')["total"] == tags.count("E5-") >= 6


@needs_en
def test_processes_give_the_same_tags(tmp_path):
    a = write_index(tmp_path / "a", random_docs(n_docs=30), "A") / "index"
    b = write_index(tmp_path / "b", random_docs(n_docs=30), "B") / "index"
    for idx in (a, b):
        p = idx / "meta.json"
        meta = json.loads(p.read_text())
        meta["language"] = "en"
        p.write_text(json.dumps(meta))
    usas.tag_index(a, log=lambda m: None, processes=1, batch_tokens=50)
    usas.tag_index(b, log=lambda m: None, processes=2, batch_tokens=50)
    assert sem_tokens(a) == sem_tokens(b)


@needs_en
def test_speed_up_gives_pymusas_results():
    """The faster wildcard multi-word matching returns what PyMUSAS returns, on n-grams that
    match wildcard templates (and on many that do not)."""
    from spacy.tokens import Doc
    text = ("The people of Japan and the people of France met in front of the Indian Ocean . "
            "She was so like - minded , a long - term friend of the stock market and of the world . "
            "Northeastern Africa is far ; the 10-acre farm , a 5% rise and the 1990s were good .").split()
    plain_nlp, plain = usas.load_tagger("en")
    fast_nlp, fast = usas.load_tagger("en")
    assert usas.speed_up(fast)
    import spacy
    lemmatiser = spacy.blank("en")
    docs = []
    for nlp, tagger in ((plain_nlp, plain), (fast_nlp, fast)):
        upos = ["PROPN" if w[0].isupper() and i else "PUNCT" if not w[0].isalnum() else "NOUN" for i, w in enumerate(text)]
        d = tagger(Doc(nlp.vocab, words=text, lemmas=[w.lower() for w in text], pos=upos))
        docs.append([(tuple(t._.pymusas_tags), tuple(map(tuple, t._.pymusas_mwe_indexes))) for t in d])
    assert docs[0] == docs[1]
    assert any(len(m) and m[0][1] - m[0][0] > 1 for _, m in docs[0])       # multi-word expressions found
    coll = next(r.mwe_lexicon_collection for r in fast.rules if hasattr(r, "mwe_lexicon_collection"))
    orig = next(r.mwe_lexicon_collection for r in plain.rules if hasattr(r, "mwe_lexicon_collection"))
    from pymusas.lexicon_collection import LexiconType
    for tpl in ["people_NOUN of_ADP Japan_PROPN", "Indian_PROPN Ocean_PROPN", "like_ADJ -_PUNCT minded_ADJ",
                "10-acre_NOUN farm_NOUN", "x_X y_Y", "5%_NOUN rise_NOUN"]:
        for t in (LexiconType.MWE_WILDCARD, LexiconType.MWE_NON_SPECIAL):
            assert coll.mwe_match(tpl, t) == orig.mwe_match(tpl, t), tpl


@needs_en
def test_cli_and_inverted_index(tmp_path):
    idx = hand_index(tmp_path)
    from app import invindex
    invindex.build(idx, quiet=True)
    r = subprocess.run([sys.executable, "-m", "annotation.usas", str(idx)], cwd=ROOT, capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr
    assert (idx / "sem.inv.npy").exists() and "distinct tags" in r.stdout
    from app.corpus import Corpus
    c = Corpus(idx.parent)
    assert "sem" in c.inv.attrs and c.kwic('[sem="G3"]')["total"] == 1


@pytest.mark.skipif(not HAS_FR, reason="PyMUSAS or fr_single_upos2usas_contextual not installed")
def test_french(tmp_path):
    from corpus_factory import T
    d = write_index(tmp_path / "fr", [{"file": "a.txt", "sents": [
        T("La/le/DET/DET guerre/guerre/NOUN/NOUN fait/faire/VERB/VERB peur/peur/NOUN/NOUN ./././PUNCT")]}], "FR")
    p = d / "index" / "meta.json"
    meta = json.loads(p.read_text())
    meta["language"] = "fr"
    p.write_text(json.dumps(meta))
    usas.tag_index(d / "index", log=lambda m: None)
    tags = sem_tokens(d / "index")
    assert tags[1].startswith("G3") and tags[3].startswith("E5") and tags[4] == "PUNCT"


def test_language_refused(tmp_path):
    idx = hand_index(tmp_path, lang="de")
    with pytest.raises(ValueError, match="English and French"):
        usas.tag_index(idx, log=lambda m: None)


@needs_en
@pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
def test_build_with_semantic_tags(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("We fear war. Peace is good.\n", encoding="utf-8")
    out = tmp_path / "c" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--pipeline", "treetagger", "--language", "en", "--treetagger", str(FAKE / "treetagger"),
                        "--unitok", str(FAKE / "unitok"), "--semantic-tags"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    meta = json.loads((out / "meta.json").read_text())
    assert "sem" in meta["attrs"] and (out / "sem.inv.npy").exists()
    assert "Semantic tags:" in r.stdout


@needs_en
def test_semtags_job(client):
    c, data, m = client
    meta_p = data / "corpora" / "plain" / "index" / "meta.json"
    meta = json.loads(meta_p.read_text())
    meta["language"] = "en"
    meta_p.write_text(json.dumps(meta))
    m.registry.get("plain")                                     # loaded before the job
    job = ok(c.post("/api/manage/semtags", json={"corpus": "plain"}, headers=H))
    t = time.time()
    while time.time() - t < 300:
        j = ok(c.get(f"/api/manage/jobs/{job['id']}"))
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert j["status"] == "done", j["log"]
    assert j["progress"] == 1.0
    info = ok(c.get("/api/info?corpus=plain"))                  # reloaded with the new attribute
    assert "sem" in info["attrs"] and info["semantic_tags"]["tokens"] == info["tokens"]


# --------------------------------------------------------------------------- departures from PyMUSAS
ADJUST_SENTENCES = [
    # word, lemma, UPOS (as spaCy gives them)
    [("the", "the", "DET"), ("jobs", "job", "NOUN"), ("that", "that", "PRON"), ("we", "we", "PRON"),
     ("do", "do", "AUX"), ("not", "not", "PART"), ("want", "want", "VERB")],
    [("more", "more", "ADJ"), ("jobs", "job", "NOUN"), ("and", "and", "CCONJ"), ("that", "that", "SCONJ"),
     ("is", "be", "AUX"), ("that", "that", "ADV"), ("big", "big", "ADJ")],
    [("we", "we", "PRON"), ("protect", "protect", "VERB"), ("our", "our", "PRON"), ("people", "people", "NOUN")],
    [("we", "we", "PRON"), ("will", "will", "AUX"), ("make", "make", "VERB"), ("it", "it", "PRON")],
    [("peace", "peace", "NOUN"), ("in", "in", "ADP"), ("the", "the", "DET"), ("Middle", "Middle", "PROPN"),
     ("East", "East", "PROPN"), ("and", "and", "CCONJ"), ("Social", "Social", "PROPN"),
     ("Security", "Security", "PROPN")],
]


def _tag(sentences):
    usas._init_worker("en")
    tags, _ = usas._tag_batch([tuple(map(list, zip(*s))) for s in sentences])
    out, i = [], 0
    for s in sentences:
        out.append(tags[i:i + len(s)])
        i += len(s)
    return out


@needs_en
def test_adjustments_to_pymusas():
    rel, more, protect, make, names = _tag(ADJUST_SENTENCES)
    # POS backoff: relative "that" (PRON) and auxiliary "do" take the DET and VERB entries, not the
    # POS-free ones of "that|ADV" (A13.3) and "do|NOUN" (S1.1.3+, a party); "more" (ADJ) the DET one
    assert rel[2] == "Z5" and rel[4] == "A1.1.1"
    assert more[0] == "N5++"
    # a word with an entry for its own POS keeps it
    assert more[3] == "Z5" and more[5] == "A13.3" and more[4] == "A3+"
    # "any verb + any pronoun" = A5.4+ is excluded; lexically specified templates still apply
    assert protect[1:3] != ["A5.4+", "A5.4+"] and protect[2] == "Z8"
    assert make[2:] == ["X9.2+", "X9.2+"]
    # ties between "Middle_* East_*" and "*_PROPN *_PROPN" go to the template that gives words
    assert names[3:5] == ["Z2", "Z2"] and names[6:] == ["I1.1/G1.1", "I1.1/G1.1"]
    assert usas._adjustments("en") == ["deterministic", "pos_backoff", "excluded_templates"]
    assert usas._adjustments("fr") == ["deterministic"]


@needs_en
def test_tags_do_not_depend_on_the_hash_seed():
    """PyMUSAS breaks ties between equally ranked matches by set order, which follows Python's hash
    seed (stock PyMUSAS gave Z2 or Z1mf to "Middle East" from one run to the next)."""
    code = ("import sys, json; sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']; "
            "import test_usas as t; print(json.dumps(t._tag(t.ADJUST_SENTENCES)))")
    runs = set()
    for seed in ("1", "2", "3", "5"):
        r = subprocess.run([sys.executable, "-c", code, str(ROOT)], capture_output=True, text=True,
                           env={**os.environ, "PYTHONHASHSEED": seed}, cwd=ROOT)
        assert r.returncode == 0, r.stderr
        runs.add(r.stdout.strip().splitlines()[-1])
    assert len(runs) == 1


def test_specificity_order():
    from types import SimpleNamespace as N
    a = N(lexicon_entry_match="*_PROPN *_PROPN", semantic_tags=("Z1mf",))
    b = N(lexicon_entry_match="Middle_* East_*", semantic_tags=("Z2",))
    c = N(lexicon_entry_match="mak*_* it_PRON", semantic_tags=("X9.2+",))
    d = N(lexicon_entry_match="*_VERB it_PRON", semantic_tags=("A1",))
    assert sorted([a, b, c, d], key=usas._specificity) == [b, c, d, a]
