# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-annotating a corpus (reannotate.py, annotation/reconstruct.py, /api/manage/reannotate):
the text rebuilt from an index, the detokeniser for indexes without spacing, the round trip
through the same annotation, and the job on the Corpora page."""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
FAKE = Path(__file__).resolve().parent / "fake_tools"
sys.path.insert(0, str(ROOT))
from annotation import reconstruct  # noqa: E402
from annotation.reconstruct import WS_NEWLINE, WS_NONE, WS_SPACE, IndexText, detokenise, spacing_of  # noqa: E402
from annotation.vertical import VerticalReader  # noqa: E402

H = {"X-Corpus-App": "1"}
HAS_EN = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("en_core_web_sm") is not None
HAS_FR = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("fr_core_news_sm") is not None
POSIX = pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
ATTRS = ["word", "lc", "lemma", "tag", "pos"]


def join(words: str, lang="en") -> str:
    w = words.split()
    return "".join(t + ("" if s == WS_NONE else " ") for t, s in zip(w, detokenise(w, lang))).strip()


def import_vertical_text(tmp_path, text, name="v", meta_extra=None, vert_dir=None) -> Path:
    """Index a vertical text as import_vertical.py does into tmp_path/name; returns that folder."""
    p = (vert_dir or tmp_path) / f"{name}.vert"
    p.write_text(text, encoding="utf-8")
    reader = VerticalReader(["word", "tag", "lemma"], "tt-en")
    b = reader.build([p])
    meta = {"name": name, "annotation": "vertical", "language": "en", "model": "vertical import (tt-en)",
            "spacing": "glue" if reader.report.glue else "none", **(meta_extra or {})}
    b.write(tmp_path / name / "index", meta, inverted_index=False)
    return tmp_path / name


def index_columns(index_dir: Path) -> dict:
    """Every column of an index as strings, plus ws, sentence ids and document starts."""
    out = {}
    for a in ATTRS:
        lex = json.loads((index_dir / f"{a}.lex.json").read_text(encoding="utf-8"))
        out[a] = [lex[i] for i in np.load(index_dir / f"{a}.npy").tolist()]
    for k in ("ws", "sent", "doc_starts"):
        out[k] = np.load(index_dir / f"{k}.npy").tolist()
    out["docs"] = json.loads((index_dir / "docs.json").read_text(encoding="utf-8"))
    return out


# ------------------------------------------------------------------------------- detokeniser
def test_detokenise_english():
    assert join('He said , " we do n\'t know " ( really ) . It \'s $ 5 , the nation \'s . Presidents \' wives')\
        == 'He said, "we don\'t know" (really). It\'s $5, the nation\'s. Presidents\' wives'
    assert join("Wait ... “ Yes ” ; [ 3 ] 50 % ! Why ?") == "Wait... “Yes”; [3] 50%! Why?"
    assert join('" One " and " two "') == '"One" and "two"'
    assert detokenise([], "en") == [] and detokenise(["a"], "en") == [WS_SPACE]


def test_detokenise_french():
    assert join("L' homme a -t-il dit : « oui » ? C' est ça ! Qu' en dit -on ; jusqu' ici .", "fr") \
        == "L'homme a-t-il dit : « oui » ? C'est ça ! Qu'en dit-on ; jusqu'ici."
    # an English clitic rule must not apply to French and vice versa
    assert join("it 's", "fr") == "it 's" and join("l' homme", "en") == "l' homme"


# ------------------------------------------------------------------------------- spacing status
def test_spacing_of():
    glued = np.array([WS_SPACE, WS_NONE, WS_NEWLINE], np.uint8)
    spaced = np.array([WS_SPACE, WS_SPACE, WS_NEWLINE], np.uint8)
    assert spacing_of({"model": "en_core_web_sm"}, spaced) == "exact"          # built from text files
    assert spacing_of({"annotation": "treetagger"}, spaced) == "exact"
    assert spacing_of({"annotation": "vertical", "spacing": "glue"}, spaced) == "exact"
    assert spacing_of({"annotation": "vertical", "spacing": "none"}, glued) == "unknown"
    assert spacing_of({"annotation": "vertical"}, glued) == "exact"            # imported before `spacing`
    assert spacing_of({"annotation": "vertical"}, spaced) == "unknown"


# ------------------------------------------------------------------------------- rebuilt text
VERT_GLUE = """<doc filename="a.txt" speaker="A">
<p>
<s>
Friends\tNNS\tfriend
<g/>
,\t,\t,
it\tPP\tit
<g/>
's\tVBZ\tbe
our\tPPZ\tour
Nation's\tNNZ\tnation
"\t``\t"
<g/>
idea\tNN\tidea
<g/>
"\t''\t"
<g/>
.\tSENT\t.
</s>
</p>
<p>
<s>
Thank\tVVP\tthank
you\tPP\tyou
<g/>
!\tSENT\t!
</s>
</p>
</doc>
<doc filename="b.txt" speaker="B">
</doc>
<doc filename="c.txt" speaker="B">
<s>
One\tCD\tone
<g/>
.\tSENT\t.
</s>
<s>
Two\tCD\ttwo
<g/>
.\tSENT\t.
</s>
</doc>
"""


def test_text_of_a_vertical_import_with_glue(tmp_path):
    d = import_vertical_text(tmp_path, VERT_GLUE)
    it = IndexText(d / "index")
    assert it.spacing == "exact" and it.n_docs == 3 and it.language == "en"
    assert it.paragraphs(0) == ['Friends, it\'s our Nation\'s "idea".', "Thank you!"]
    assert it.paragraphs(1) == []                                  # an empty document stays empty
    assert it.paragraphs(2) == ["One. Two."]                       # no <p>: one paragraph
    p = reconstruct.preview(d / "index")
    assert p["spacing"] == "exact" and p["text"].startswith("Friends, it's") and p["first_doc"] == "a.txt"


def test_text_of_a_vertical_import_without_glue(tmp_path):
    text = re.sub(r"<g/>\n", "", VERT_GLUE)
    d = import_vertical_text(tmp_path, text)
    meta = json.loads((d / "index" / "meta.json").read_text(encoding="utf-8"))
    assert meta["spacing"] == "none"
    it = IndexText(d / "index")
    assert it.spacing == "unknown"
    # the detokeniser gets everything right here except the straight quotes ("idea" is preceded by
    # `` / '' in the file, which are plain " in this text, so it rebuilds them as a pair)
    assert it.paragraphs(0) == ['Friends, it\'s our Nation\'s "idea".', "Thank you!"]
    assert it.paragraphs(2) == ["One. Two."]
    # an older import (no `spacing` in meta.json) is recognised by its separators
    del meta["spacing"]
    (d / "index" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    assert IndexText(d / "index").spacing == "unknown"


def _spacy_like_index(tmp_path) -> Path:
    """An index as build_corpus.py writes it for 'We\\tfear nothing.  Really.' + 'New line.': the
    tab is a space token spaCy drops (WS_NEWLINE on 'We'), the double space before 'Really' too."""
    docs = [{"file": "a.txt", "sents": [[("We", "we", "PRP", "PRON"), ("fear", "fear", "VBP", "VERB"),
                                         ("nothing", "nothing", "NN", "NOUN"), (".", ".", ".", "PUNCT")],
                                        [("Really", "really", "RB", "ADV"), (".", ".", ".", "PUNCT")],
                                        [("New", "new", "JJ", "ADJ"), ("line", "line", "NN", "NOUN"),
                                         (".", ".", ".", "PUNCT")]]}]
    d = write_index(tmp_path / "sp", docs)
    ws = np.array([WS_NEWLINE, WS_SPACE, WS_NONE, WS_NEWLINE, WS_NONE, WS_NEWLINE, WS_SPACE, WS_NONE, WS_NEWLINE],
                  np.uint8)
    np.save(d / "index" / "ws.npy", ws)
    return d


def test_white_space_inside_a_line(tmp_path):
    # a line break inside a sentence was other white space: two spaces; one before a sentence is a
    # paragraph end (build_corpus.py starts a sentence at each paragraph)
    it = IndexText(_spacy_like_index(tmp_path) / "index")
    assert it.paragraphs(0) == ["We  fear nothing.", "Really.", "New line."]


def test_long_paragraphs_are_cut_at_sentence_ends(tmp_path, monkeypatch):
    sents = [[(f"w{i}{k}", "w", "NN", "NOUN") for k in range(5)] + [(".", ".", ".", "PUNCT")] for i in range(40)]
    d = write_index(tmp_path / "long", [{"file": "a.txt", "sents": sents}])
    ws = np.load(d / "index" / "ws.npy")
    ws[:-1] = WS_SPACE
    np.save(d / "index" / "ws.npy", ws)
    monkeypatch.setattr(reconstruct, "MAX_PARAGRAPH", 100)
    paras = IndexText(d / "index").paragraphs(0)
    assert len(paras) > 5 and all(p.endswith(" .") for p in paras)
    assert " ".join(paras).split() == [w for s in sents for w, *_ in s]


# ------------------------------------------------------------------------------- round trips
@POSIX
def test_treetagger_round_trip(tmp_path):
    """Text files -> unitok + TreeTagger -> rebuilt text: the text is the same (single spaces,
    one paragraph per line); annotating it again gives the same index."""
    src = tmp_path / "texts"
    src.mkdir()
    texts = {"2009_a.txt": "It's America's idea. We have seen an idea!\n\nChildren's dream, taxpayers' dream.\n",
             "2010_b.txt": "",
             "2011_c.txt": "We would lead 2 <nations> & do n't know (really).\n"}
    for name, t in texts.items():
        (src / name).write_text(t, encoding="utf-8")
    first = tmp_path / "data" / "corpora" / "tt" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(first),
                        "--name", "TT", "--pipeline", "treetagger", "--language", "en",
                        "--treetagger", str(FAKE / "treetagger"), "--unitok", str(FAKE / "unitok")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    it = IndexText(first)
    assert it.spacing == "exact"
    for d, name in enumerate(sorted(texts)):
        assert it.paragraphs(d) == [ln.strip() for ln in texts[name].splitlines() if ln.strip()]
    second = tmp_path / "again" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(first.parent),
                        "--output", str(second), "--name", "TT again", "--pipeline", "treetagger",
                        "--treetagger", str(FAKE / "treetagger"), "--unitok", str(FAKE / "unitok")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    assert index_columns(first) == index_columns(second)
    meta = json.loads((second / "meta.json").read_text(encoding="utf-8"))
    assert meta["reannotated_from"]["id"] == "tt" and meta["reannotated_from"]["text"] == "exact"
    assert meta["annotation"] == "treetagger" and meta["language"] == "en" and meta["name"] == "TT again"
    assert "Tokens: " in r.stdout and "(+0, +0.00%)" in r.stdout


SPACY_TEXTS = {
    "a/2001_one.txt": "  We\tfear nothing, said the  God-fearing people.\n\n\nIt's  the nation's idea! Isn't it?\n",
    "a/2002_two.txt": "",
    "b/2003_three.txt": "Mr. Smith went to Washington (D.C.) on Jan. 5, 2003.\n“Quotes” and \"quotes\" — dashes.\n",
}


def _build_spacy(tmp_path, lang="en", texts=None) -> Path:
    src = tmp_path / "texts"
    for rel, t in (texts or SPACY_TEXTS).items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(t, encoding="utf-8")
    out = tmp_path / "data" / "corpora" / "sp" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--name", "SP", "--model", {"en": "en_core_web_sm", "fr": "fr_core_news_sm"}[lang],
                        "--no-inverted-index"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    return out


@pytest.mark.skipif(not HAS_EN, reason="spaCy or en_core_web_sm not installed")
def test_spacy_round_trip(tmp_path):
    """Text files -> spaCy -> rebuilt text -> spaCy: the same index, column by column. The rebuilt
    text is the text spaCy saw, except that white space other than one space inside a line is
    rebuilt as two spaces."""
    first = _build_spacy(tmp_path)
    it = IndexText(first)
    assert it.spacing == "exact"
    expected = [[re.sub(r"\s{2,}|\t", "  ", ln.strip()) for ln in SPACY_TEXTS[k].splitlines() if ln.strip()]
                for k in sorted(SPACY_TEXTS)]
    assert [it.paragraphs(d) for d in range(it.n_docs)] == expected
    second = tmp_path / "again" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(first.parent),
                        "--output", str(second), "--name", "SP again", "--pipeline", "spacy", "--no-inverted-index"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    assert index_columns(first) == index_columns(second)
    m1 = json.loads((first / "meta.json").read_text(encoding="utf-8"))
    m2 = json.loads((second / "meta.json").read_text(encoding="utf-8"))
    for k in ("n_tokens", "n_docs", "n_sentences", "model", "language", "hyphenated_words"):
        assert m1[k] == m2[k], k


@pytest.mark.skipif(not HAS_FR, reason="spaCy or fr_core_news_sm not installed")
def test_spacy_round_trip_french(tmp_path):
    texts = {"a.txt": "Le président a-t-il peur ? C'est l'homme du Nord-Est.\n« Aujourd'hui », dit-elle.\n"}
    first = _build_spacy(tmp_path, "fr", texts)
    assert IndexText(first).paragraphs(0) == [ln for ln in texts["a.txt"].splitlines()]
    second = tmp_path / "again" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(first.parent),
                        "--output", str(second), "--name", "FR", "--pipeline", "spacy", "--no-inverted-index"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    assert index_columns(first) == index_columns(second)


def test_reannotate_refuses_bad_input(tmp_path):
    d = write_index(tmp_path / "rand", random_docs()[:3])
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(d), "--output",
                        str(tmp_path / "o" / "index"), "--name", "x", "--pipeline", "treetagger"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "language" in r.stderr          # the test corpus has no language
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(d), "--output",
                        str(d / "index"), "--name", "x", "--pipeline", "spacy", "--language", "en"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "must not replace" in r.stderr
    r = subprocess.run([sys.executable, str(ROOT / "reannotate.py"), "--source", str(tmp_path / "none"),
                        "--output", str(tmp_path / "o" / "index"), "--name", "x", "--pipeline", "spacy"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "No corpus index" in r.stderr


# ------------------------------------------------------------------------------- Corpora page
def _env(**kw):
    for k in ("CORPUS_JOBS", "CORPUS_DESKTOP", "CORPUS_CONFIG", "CORPUS_PASSWORD"):
        os.environ.pop(k, None)
    os.environ.update(kw)
    import app.main as main
    return importlib.reload(main)


@pytest.fixture()
def env(tmp_path):
    data, cfg = tmp_path / "data", tmp_path / "config"
    src = import_vertical_text(data / "corpora", VERT_GLUE, name="ske", vert_dir=tmp_path)
    (src / "schema.json").write_text(json.dumps({"attributes": {"speaker": {"label": "Speaker"}}, "levels": [],
                                                 "version": 1}), encoding="utf-8")
    (src / "subcorpora.json").write_text(json.dumps([{"id": "s1", "name": "speaker: B",
                                                      "filters": {"speaker": ["B"]}, "ranges": {}},
                                                     {"id": "s2", "name": "hand-picked", "docs": ["a.txt", "c.txt"]}]),
                                         encoding="utf-8")
    (src / "excluded.json").write_text(json.dumps({"files": {"c.txt": "duplicate"}}), encoding="utf-8")
    (src / "coding").mkdir()
    (src / "coding" / "p1.json").write_text("{}", encoding="utf-8")
    write_index(data / "corpora" / "rand", random_docs()[:3], "Random corpus")
    main = _env(CORPUS_DATA=str(data), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1")
    with TestClient(main.app) as c:
        yield c, data, tmp_path
    _env()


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
    raise AssertionError(f"job {job['id']} did not finish")


def test_preview(env):
    c, data, tmp = env
    p = ok(c.get("/api/manage/reannotate?corpus=ske"))
    assert p["spacing"] == "exact" and p["current"] == "vertical" and p["suggested"] == "spacy"
    assert p["suggested_name"] == "ske (spaCy)" and p["coding_projects"] == 1 and p["n_docs"] == 3
    assert p["text"].startswith("Friends, it's our Nation's")
    assert c.get("/api/manage/reannotate?corpus=nope").status_code == 404


def _check_copy(c, data, j, new_id):
    assert j["status"] == "done", j["log"]
    new = data / "corpora" / new_id
    src = data / "corpora" / "ske"
    for f in ("schema.json", "subcorpora.json", "excluded.json"):
        assert (new / f).read_bytes() == (src / f).read_bytes(), f
    assert not (new / "coding").exists()
    assert (new / "index" / "docs.json").read_text(encoding="utf-8") == (src / "index" / "docs.json").read_text(encoding="utf-8")
    assert j["result"]["old"] == {"n_tokens": 17, "n_sentences": 4, "n_docs": 3}
    assert j["result"]["new"]["n_docs"] == 3 and j["result"]["text"] == "exact"
    assert j["result"]["copied"] == ["schema.json", "subcorpora.json", "excluded.json"]
    info = ok(c.get(f"/api/info?corpus={new_id}"))
    subc = {s["name"]: s for s in info["subcorpora"]}
    assert list(subc) == ["speaker: B", "hand-picked"] and info["excluded"]["docs"] == 1
    # a rule (metadata) and a list of documents select the same documents in both corpora
    before = {s["name"]: s for s in ok(c.get("/api/info?corpus=ske"))["subcorpora"]}
    for name in subc:
        assert subc[name]["docs"] == before[name]["docs"] and subc[name]["kind"] == before[name]["kind"], name
    assert subc["hand-picked"]["docs"] == 1 and not subc["hand-picked"]["missing_docs"]   # c.txt is excluded
    assert ok(c.get("/api/info?corpus=ske"))["model"] == "vertical import (tt-en)"   # source unchanged


@POSIX
def test_reannotate_job_treetagger(env):
    c, data, tmp = env
    ok(c.put("/api/manage/settings", json={"treetagger": str(FAKE / "treetagger"), "unitok": str(FAKE / "unitok")},
             headers=H))
    j = wait(c, ok(c.post("/api/manage/reannotate", json={"corpus": "ske", "name": "SkE TT",
                                                          "annotation": "treetagger"}, headers=H)))
    _check_copy(c, data, j, "ske-tt")
    meta = json.loads((data / "corpora" / "ske-tt" / "index" / "meta.json").read_text(encoding="utf-8"))
    assert meta["annotation"] == "treetagger" and meta["reannotated_from"]["id"] == "ske"
    k = ok(c.post("/api/kwic", json={"corpus": "ske-tt", "query": "Nation's", "qtype": "word"}))
    assert k["total"] == 1


@pytest.mark.skipif(not HAS_EN, reason="spaCy or en_core_web_sm not installed")
def test_reannotate_job_spacy(env):
    c, data, tmp = env
    j = wait(c, ok(c.post("/api/manage/reannotate", json={"corpus": "ske", "name": "SkE spaCy",
                                                          "annotation": "spacy"}, headers=H)))
    _check_copy(c, data, j, "ske-spacy")
    info = ok(c.get("/api/info?corpus=ske-spacy"))
    assert info["model"] == "en_core_web_sm" and info["language"] == "en"
    words = index_columns(data / "corpora" / "ske-spacy" / "index")["word"]
    assert words[:4] == ["Friends", ",", "it", "'s"] and "Nation" in words      # spaCy splits Nation 's


def test_reannotate_validation(env):
    c, data, tmp = env
    post = lambda body: c.post("/api/manage/reannotate", json=body, headers=H)  # noqa: E731
    assert post({"corpus": "nope", "name": "x", "annotation": "spacy"}).status_code == 404
    r = post({"corpus": "ske", "name": "rand", "annotation": "spacy"})
    assert r.status_code == 409 and r.json()["detail"]["exists"] == "rand"
    r = post({"corpus": "ske", "name": "SKE", "annotation": "spacy"})
    assert r.status_code == 409                                              # the source's own folder
    r = post({"corpus": "rand", "name": "new", "annotation": "spacy"})
    assert r.status_code == 400 and "language" in r.text                     # unknown language
    r = post({"corpus": "ske", "name": "new", "annotation": "treetagger"})
    assert r.status_code == 400 and "TreeTagger is not set up" in r.text
    assert c.post("/api/manage/reannotate", json={"corpus": "ske", "name": "x", "annotation": "spacy"}).status_code == 403
    assert not (data / "corpora" / "new").exists()


def test_source_is_busy_while_the_job_runs(env):
    c, data, tmp = env
    import app.main as main
    jobs = main.manage_router.jobs
    job = jobs.submit("reannotate", "slow", [sys.executable, "-c", "import time; time.sleep(30)"],
                      corpus="slow-new", source="ske")
    try:
        t = time.time()
        while job.status != "running" and time.time() - t < 10:
            time.sleep(0.05)
        assert {"ske", "slow-new"} <= set(ok(c.get("/api/manage"))["busy"])
        r = c.delete("/api/manage/corpora/ske", headers=H)
        assert r.status_code == 409 and (data / "corpora" / "ske").exists()
    finally:
        jobs.cancel(job.id)
    t = time.time()
    while job.status == "running" and time.time() - t < 10:
        time.sleep(0.05)
    assert job.status == "cancelled" and "ske" not in jobs.busy_corpora()
