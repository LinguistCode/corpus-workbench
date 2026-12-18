# SPDX-License-Identifier: GPL-3.0-or-later
"""Sketch Engine vertical import, Universal POS mapping and the unitok + TreeTagger pipeline.

The vertical fixtures copy the layout of real Sketch Engine exports (English TreeTagger
pipeline: word, tag, lempos; French FreeLing pipeline: 8 columns; <archive_file> inside <doc>
for uploaded .zip files). The TreeTagger tests use stand-ins for unitok and TreeTagger
(tests/fake_tools), so they check the plumbing and the post-processing, not the tools."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
FAKE = Path(__file__).resolve().parent / "fake_tools"

from annotation import tagsets  # noqa: E402
from annotation.tagsets import detect_tagset, to_upos  # noqa: E402
from annotation.treetagger import _split_token, ske_postprocess  # noqa: E402
from annotation.vertical import VerticalReader, parse_columns, sniff  # noqa: E402

EN_VERT = """<doc id="file1" filename="Trump/2016/T - 2016-07-21 - Address.txt" parent_folder="Trump.zip">
<s>
Friends\tNNS\tfriend-n
<g/>
,\t,\t,-x
America\tNP\tAmerica-n
<g/>
's\tVBZ\tbe-v
great\tJJ\tgreat-j
<g/>
.\tSENT\t.-x
</s>
<s>
We\tPP\twe-d
have\tVHP\thave-v
not\tRB\tnot-a
seen\tVVN\tsee-v
the\tDT\tthe-x
Nation's\tNNZ\tnation-n
plan\tNN\tplan-n
to\tTO\tto-x
lead\tVV\tlead-v
<g/>
.\tSENT\t.-x
</s>
<s>
I\tPP\tI-d
have\tVHP\thave-v
2\tCD\t[number]-m
small-business\tNN\tsmall-business-n
ideas\tNNS\tidea-n
that\tIN/that\tthat-x
work\tVVP\twork-v
</s>
</doc>
<doc id="file2" filename="Obama-2009.zip" parent_folder="upload">
<archive_file filename="2009/O - 2009-03-02 - Remarks.txt">
<s>
Hello\tUH\thello-x
<g/>
!\tSENT\t!-x
</s>
</archive_file>
<archive_file filename="2009/O - 2009-07-11 - Address.txt">
<s>
This\tDT\tthis-x
is\tVBZ\tbe-v
&\tSYM\t&-x
</archive_file>
<archive_file filename="2009/O - 2009-07-12 - Next.txt">
it\tPP\tit-d
</s>
</archive_file>
</doc>
<doc id="file3" filename="empty.txt" parent_folder="upload">
</doc>
"""

FR_VERT = """<doc id="file9" filename="Discours Macron 13 Juillet.pdf" parent_folder="upload">
<s>
L'\tDA0CS0\tle-x\tl'\tDA0CS0\tle\tF\tS
<g/>
homme\tNCMS000\thomme-n\thomme\tNCMS000\thomme\tM\tS
a\tVAIP3S0\tavoir-v\ta\tVAIP3S0\tavoir\t0\t0
mangé\tVMP00SM\tmanger-v\tmangé\tVMP00SM\tmanger\tM\tS
du\tSP+D\tde+le-i\tde+le\tSP,DA0MS0\tde,le\tM\tS
pain\tNCMS000\tpain-n\tpain\tNCMS000\tpain\tM\tS
<g/>
.\tFp\t.-x\t.\tFp\t.\t0\t0
</s>
<s>
Il\tPP3MSN0\til-d\til\tPP3MSN0\til\tM\tS
a\tVAIP3S0\tavoir-v\ta\tVAIP3S0\tavoir\t0\t0
un\tDI0MS0\tun-x\tun\tDI0MS0\tun\tM\tS
rôle\tNCMS000\trôle-n\trôle\tNCMS000\trôle\tM\tS
et\tCC\tet-c\tet\tCC\tet\t0\t0
il\tPP3MSN0\til-d\til\tPP3MSN0\til\tM\tS
est\tVSIP3S0\têtre-v\test\tVSIP3S0\têtre\t0\t0
là\tRG\tlà-a\tlà\tRG\tlà\t0\t0
<g/>
,\tFc\t,-x\t,\tFc\t,\t0\t0
27ème\tZ\t27ème-m\t27ème\tZ\t27ème\t0\t0
<g/>
.\tFp\t.-x\t.\tFp\t.\t0\t0
</s>
</doc>
"""


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _import(tmp_path, text, name="x.vert", extra=()):
    import import_vertical
    src = _write(tmp_path, name, text)
    out = tmp_path / "corpus" / "index"
    meta = import_vertical.main(["--input", str(src), "--output", str(out), "--name", "T", *extra])
    from app.corpus import Corpus
    return Corpus(out.parent), meta


def _tokens(c, attr="word"):
    lex = c._lex[attr]
    return [lex[i] for i in c._cols[attr]]


# ----------------------------------------------------------------------------- tagset mapping
SKE_EN_TAGS = ["``", "''", "(", ")", ",", "$", "#", ":", "CC", "CD", "CDZ", "DT", "EX", "FW", "IN", "IN/that",
               "JJ", "JJR", "JJS", "LS", "MD", "NN", "NNS", "NNSZ", "NNZ", "NP", "NPS", "NPSZ", "NPZ", "PDT", "PP",
               "PPZ", "RB", "RBR", "RBS", "RP", "SENT", "SYM", "TO", "UH", "VB", "VBD", "VBG", "VBN", "VBP", "VBZ",
               "VH", "VHD", "VHG", "VHN", "VHP", "VHZ", "VV", "VVD", "VVG", "VVN", "VVP", "VVZ", "WDT", "WP", "WPZ",
               "WRB", "Z"]


def test_every_ske_english_tag_has_a_upos():
    """All tags of Sketch Engine's English TreeTagger tagset page; only FW and LS map to X."""
    upos = dict(zip(SKE_EN_TAGS, to_upos("tt-en", SKE_EN_TAGS, [""] * len(SKE_EN_TAGS))))
    assert [t for t, u in upos.items() if u == "X"] == ["FW", "LS"]
    assert {upos[t] for t in ("``", "''", "(", ")", ",", ":", "SENT")} == {"PUNCT"}
    assert upos["$"] == upos["#"] == upos["SYM"] == "SYM"
    assert upos["IN/that"] == "SCONJ" and upos["IN"] == "ADP"
    assert {upos[t] for t in ("NNZ", "NNSZ")} == {"NOUN"} and {upos[t] for t in ("NPZ", "NPSZ")} == {"PROPN"}
    assert upos["MD"] == "AUX" and upos["VBZ"] == "AUX" and upos["VVZ"] == "VERB"
    assert upos["Z"] == "PART" and upos["TO"] == "PART" and upos["CDZ"] == "NUM"


@pytest.mark.parametrize("tags,expected", [
    (["PP", "VHP", "VVN"], ["PRON", "AUX", "VERB"]),                 # we have seen
    (["PP", "VHP", "RB", "VBN"], ["PRON", "AUX", "ADV", "AUX"]),     # we have not been
    (["VHZ", "PP", "VVN"], ["AUX", "PRON", "VERB"]),                 # has he seen
    (["PP", "VHP", "DT", "NN"], ["PRON", "VERB", "DET", "NOUN"]),    # I have a message
    (["PP", "VHP", "TO", "VV"], ["PRON", "VERB", "PART", "VERB"]),   # we have to go
    (["VHP"], ["VERB"]),
])
def test_english_have_auxiliary(tags, expected):
    assert to_upos("tt-en", tags, [""] * len(tags)) == expected


def test_french_treetagger_mapping():
    tags = ["PRO:PER", "VER:pres", "VER:pper", "KON", "PRO:PER", "VER:pres", "ADV", "KON", "DET:ART", "NOM",
            "PRP:det", "NAM", "SENT", "VER:pres", "DET:ART", "NOM"]
    lem = ["il", "avoir", "manger", "et", "il", "être", "là", "que", "le", "pain", "du", "Paris", ".", "avoir",
           "un", "rôle"]
    assert to_upos("tt-fr", tags, lem) == [
        "PRON", "AUX", "VERB", "CCONJ", "PRON", "AUX", "ADV", "SCONJ", "DET", "NOUN", "ADP", "PROPN", "PUNCT",
        "VERB", "DET", "NOUN"]


def test_freeling_mapping():
    tags = ["DA0CS0", "NCMS000", "VAIP3S0", "VMP00SM", "SP+D", "NPMS000", "Fp", "VAIP3S0", "DI0MS0", "NCMS000",
            "CC", "CS", "VSIP3S0", "RG", "RN", "Z", "W", "I", "Fz", "Ft", "Fc", "AQ0MS00", "PP3MSN0", "VSP00NC"]
    assert to_upos("freeling-fr", tags, [""] * len(tags)) == [
        "DET", "NOUN", "AUX", "VERB", "ADP", "PROPN", "PUNCT", "VERB", "DET", "NOUN",
        "CCONJ", "SCONJ", "AUX", "ADV", "ADV", "NUM", "NUM", "INTJ", "SYM", "SYM", "PUNCT", "ADJ", "PRON", "AUX"]


def test_detect_tagset():
    assert detect_tagset({"NN", "SENT", "VVZ", "DT"}) == "tt-en"
    assert detect_tagset({"NOM", "VER:pres", "DET:ART"}) == "tt-fr"
    assert detect_tagset({"NCMS000", "VMIP3S0", "Fc", "SP", "DA0FS0"}) == "freeling-fr"
    assert detect_tagset({"foo", "bar"}) is None
    with pytest.raises(ValueError):
        to_upos("nope", ["NN"], ["x"])


# ----------------------------------------------------------------------------- vertical import (English)
def test_sniff_sketch_engine_layout(tmp_path):
    p = _write(tmp_path, "en.vert", EN_VERT)
    sn = sniff([p])
    assert parse_columns(None, sn) == ["word", "tag", "lempos"] and sn["tagset"] == "tt-en"
    p = _write(tmp_path, "fr.vert", FR_VERT)
    sn = sniff([p])
    assert parse_columns(None, sn) == ["word", "tag", "lempos", "_", "_", "_", "_", "_"]
    assert sn["tagset"] == "freeling-fr"


def test_import_english_tokens_kept_verbatim(tmp_path):
    c, meta = _import(tmp_path, EN_VERT)
    words = _tokens(c)
    assert words[:7] == ["Friends", ",", "America", "'s", "great", ".", "We"]
    assert "Nation's" in words                      # Sketch Engine's possessive token stays whole
    i = words.index("Nation's")
    assert _tokens(c, "tag")[i] == "NNZ" and _tokens(c, "lemma")[i] == "nation" and _tokens(c, "pos")[i] == "NOUN"
    assert _tokens(c, "lemma")[words.index("2")] == "[number]"
    assert _tokens(c, "lemma")[words.index("small-business")] == "small-business"   # only the -x suffix removed
    assert _tokens(c, "lc")[0] == "friends"
    assert meta["n_tokens"] == 29 and meta["tagset"] == "tt-en" and meta["language"] == "en"
    assert meta["columns"] == ["word", "tag", "lempos"]


def test_import_glue_sentences_and_documents(tmp_path):
    c, meta = _import(tmp_path, EN_VERT)
    words = _tokens(c)
    # glue: no space before "," and "'s"; newline at the end of each document
    assert c.ws[words.index("Friends")] == 0 and c.ws[words.index("America")] == 0 and c.ws[words.index("'s")] == 1
    # documents: <archive_file> inside <doc> are the documents; the empty <doc> is kept
    assert c.n_docs == 5
    assert [d["file"] for d in c.docs] == ["Trump/2016/T - 2016-07-21 - Address.txt",
                                           "2009/O - 2009-03-02 - Remarks.txt", "2009/O - 2009-07-11 - Address.txt",
                                           "2009/O - 2009-07-12 - Next.txt", "empty.txt"]
    assert c.docs[1]["doc.filename"] == "Obama-2009.zip" and c.docs[1]["date"] == "2009-03-02"
    assert c.docs[0]["year"] == "2016" and c.docs[0]["parent_folder"] == "Trump.zip"
    assert list(c.doc_len) == [23, 2, 3, 1, 0]
    assert all(c.ws[e - 1] == 2 for e in c.doc_starts[1:] if e > 0)
    # sentences: three <s> in doc 1; an <s> cut by an </archive_file> is split at the document boundary
    assert meta["n_sentences"] == 6
    assert list(c.sent[:23]) == [0] * 6 + [1] * 10 + [2] * 7
    assert c.sent[27] != c.sent[28]   # "&" (end of one file) and "it" (start of the next)


def test_import_queries_in_the_app(tmp_path):
    c, _ = _import(tmp_path, EN_VERT)
    assert len(c.hits('[tag="NNZ"]')[0]) == 1
    assert len(c.hits('[lemma="have" & pos="AUX"]')[0]) == 1     # have seen
    assert len(c.hits('[lemma="have" & pos="VERB"]')[0]) == 1    # have 2 ... ideas
    assert len(c.hits('[pos="PUNCT"]')[0]) == 4
    assert c.info()["tagset"] == "tt-en" and c.info()["language"] == "en"
    assert c.info()["words"] == 29 - 5    # punctuation (4) and the symbol & are not words
    r = c.pattern_profile("plan", min_freq=1)
    assert r["rows"][0]["pattern"] == "N to-inf"
    assert len(c.hits(r["rows"][0]["cql"])[0]) == 1
    r = c.pattern_profile("idea", min_freq=1)
    assert r["rows"][0]["pattern"] == "N that"
    assert len(c.hits(r["rows"][0]["cql"])[0]) == 1
    rows = {x["pattern"]: x["n"] for x in c.shell_patterns(["idea", "plan"])["rows"] if x["noun"] == "plan"}
    assert rows["N-cl (to)"] == 1


def test_import_metadata_csv_and_folder_attrs(tmp_path):
    csv = _write(tmp_path, "m.csv", "file,president\nT - 2016-07-21 - Address.txt,Trump\n")
    c, _ = _import(tmp_path, EN_VERT, extra=["--metadata", str(csv), "--folder-attr", "speaker,year"])
    assert c.docs[0]["president"] == "Trump" and c.docs[0]["speaker"] == "Trump"
    assert c.docs[1]["speaker"] == "2009"


def test_import_without_s_or_doc_structures(tmp_path):
    text = "The\tDT\tthe\ncat\tNN\tcat\n.\tSENT\t.\nIt\tPP\tit\nsat\tVVD\tsit\n.\tSENT\t.\n"
    c, meta = _import(tmp_path, text, name="plain.vert")
    assert meta["columns"] == ["word", "tag", "lemma"] and meta["n_sentences"] == 2 and c.n_docs == 1
    assert c.docs[0]["file"] == "plain.vert" and _tokens(c, "lemma")[-2] == "sit"


def test_import_several_tags_on_one_line(tmp_path):
    # "</s><s>" (or "</p> <p>") on one line: read as structures, never as a token of the text
    from annotation.vertical import split_tags
    assert split_tags("</s><s>") == ["</s>", "<s>"]
    assert split_tags('</p> <p id="2">') == ["</p>", '<p id="2">']
    assert split_tags("<s>") == ["<s>"]
    assert split_tags("<\tNN\t<-x") == ["<\tNN\t<-x"]           # a token "<"
    assert split_tags("<3<3") == ["<3<3"] and split_tags("a<b>c<d>") == ["a<b>c<d>"]
    text = ("<doc id=\"1\">\n<s>\nThe\tDT\tthe-x\ncat\tNN\tcat-n\n.\tSENT\t.-x\n</s><s>\nIt\tPP\tit-d\n"
            "sat\tVVD\tsit-v\n.\tSENT\t.-x\n</s></doc>\n<doc id=\"2\"><s>\nYes\tUH\tyes-u\n</s>\n</doc>\n")
    c, meta = _import(tmp_path, text)
    assert _tokens(c) == ["The", "cat", ".", "It", "sat", ".", "Yes"]
    assert meta["n_sentences"] == 3 and c.n_docs == 2 and list(c.doc_len) == [6, 1]


def test_import_bad_lines_reported(tmp_path):
    reader = VerticalReader(["word", "tag", "lempos"], "tt-en")
    p = _write(tmp_path, "bad.vert", "<s>\nok\tNN\tok-n\nshort\n\tNN\tx-n\nodd\tNN\todd\n</s>\n")
    b = reader.build([p])
    assert b.n_tokens == 3 and reader.report.bad_lines == 2 and reader.report.lempos_unsplit == 2   # "short" (padded) and "odd"


def test_import_unknown_tagset_stops(tmp_path):
    import import_vertical
    src = _write(tmp_path, "u.vert", "a\tfoo\ta\nb\tbar\tb\n")
    with pytest.raises(SystemExit):
        import_vertical.main(["--input", str(src), "--output", str(tmp_path / "o" / "index")])
    meta = import_vertical.main(["--input", str(src), "--output", str(tmp_path / "o" / "index"),
                                 "--tagset", "tt-en"])
    assert meta["n_tokens"] == 2


# ----------------------------------------------------------------------------- vertical import (French)
def test_import_french_freeling(tmp_path):
    c, meta = _import(tmp_path, FR_VERT)
    assert meta["tagset"] == "freeling-fr" and meta["language"] == "fr"
    words, pos, lem = _tokens(c), _tokens(c, "pos"), _tokens(c, "lemma")
    assert words[:3] == ["L'", "homme", "a"] and c.ws[0] == 0
    assert lem[words.index("du")] == "de+le" and pos[words.index("du")] == "ADP"
    a1, a2 = [i for i, w in enumerate(words) if w == "a"]
    assert pos[a1] == "AUX" and pos[a2] == "VERB"           # a mangé / a un rôle
    assert pos[words.index("est")] == "AUX"
    assert len(c.hits('[lemma=="de+le"]')[0]) == 1
    with pytest.raises(ValueError, match="English only"):
        c.pattern_profile("homme")
    with pytest.raises(ValueError, match="English only"):
        c.shell_patterns(["homme"])


# ----------------------------------------------------------------------------- TreeTagger pipeline
def test_clitic_split():
    assert _split_token("it's", "en") == ["it", "'s"]
    assert _split_token("don't", "en") == ["do", "n't"]
    assert _split_token("can't", "en") == ["ca", "n't"]
    assert _split_token("taxpayers'", "en") == ["taxpayers", "'"]
    assert _split_token("people'", "en") == ["people'"]
    assert _split_token("rock'n'roll", "en") == ["rock'n'roll"]
    assert _split_token("'s", "en") == ["'s"]
    assert _split_token("l'homme", "fr") == ["l'", "homme"]
    assert _split_token("qu’il", "fr") == ["qu’", "il"]
    assert _split_token("aujourd'hui", "fr") == ["aujourd'hui"]


def test_ske_postprocess_english():
    lines = ["<s>", "America\tNP\tAmerica", "<g/>", "'s\tPOS\t's", "our\tPP$\tour", "an\tDT\tan", "An\tDT\tan",
             "would\tMD\twill", "'d\tMD\twill", "2\tCD\t@card@", "V\tCD\t@card@", "Xyz\tNN\t<unknown>",
             "left\tVVD\tleave|left", "whose\tWP$\twhose", "it\tPP\tit", "<g/>", "'s\tPOS\t's", "–\t:\t–", "</s>"]
    assert ske_postprocess(lines, "en") == [
        "<s>", "America's\tNPZ\tAmerica", "our\tPPZ\tour", "an\tDT\ta", "An\tDT\tan", "would\tMD\twould",
        "'d\tMD\twould", "2\tCD\t[number]", "V\tCD\t@card@", "Xyz\tNN\tXyz", "left\tVVD\tleave",
        "whose\tWPZ\twhose", "it\tPP\tit", "<g/>", "'s\tZ\t's", "–\t:\t-", "</s>"]


def test_ske_postprocess_possessive_needs_glue():
    lines = ["people\tNNS\tpeople", "'\tPOS\t'"]
    assert ske_postprocess(lines, "en") == ["people\tNNS\tpeople", "'\tZ\t'"]


@pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
def test_treetagger_pipeline_end_to_end(tmp_path):
    src = tmp_path / "texts" / "obama"
    src.mkdir(parents=True)
    (src / "2009-01-20_a.txt").write_text("It's America's idea. We have seen an idea!\n\n"
                                          "Children's dream, taxpayers' dream.\n", encoding="utf-8")
    (src / "2010-05-01_b.txt").write_text("", encoding="utf-8")
    (src / "2011-02-03_c.txt").write_text("We would lead 2 <nations> & do n't know.\n", encoding="utf-8")
    out = tmp_path / "data"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(tmp_path / "texts"),
                        "--data", str(out), "--name", "TT test", "--folder-attr", "president",
                        "--pipeline", "treetagger", "--language", "en",
                        "--treetagger", str(FAKE / "treetagger"), "--unitok", str(FAKE / "unitok")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    from app.corpus import Corpus
    c = Corpus(out / "corpora" / "tt-test")
    words, tags, lem = _tokens(c), _tokens(c, "tag"), _tokens(c, "lemma")
    assert words[:6] == ["It", "'s", "America's", "idea", ".", "We"]
    assert tags[:3] == ["PP", "VBZ", "NPZ"] and lem[2] == "America"
    assert tags[words.index("Children's")] == "NNSZ" and lem[words.index("Children's")] == "child"
    assert tags[words.index("taxpayers'")] == "NNSZ"
    assert lem[words.index("an")] == "a" and lem[words.index("would")] == "would" and lem[words.index("2")] == "[number]"
    assert "<" in words and ">" in words and "&" in words
    assert c.n_docs == 3 and list(c.doc_len)[1] == 0
    assert [d["president"] for d in c.docs] == ["obama"] * 3 and c.docs[0]["date"] == "2009-01-20"
    meta = json.loads((out / "corpora" / "tt-test" / "index" / "meta.json").read_text())
    assert meta["tagset"] == "tt-en" and meta["annotation"] == "treetagger" and meta["language"] == "en"
    # sentences end after SENT and at paragraph ends; paragraphs end with a newline
    a = c.doc_starts[1]
    assert np.unique(c.sent[:a]).size == 3
    assert c.ws[words.index("!")] == 2
    # spaces: "It's" was one word in the text
    assert c.ws[0] == 0 and c.ws[1] == 1 and c.ws[words.index("idea")] == 0


@pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
def test_treetagger_pipeline_french(tmp_path):
    src = tmp_path / "t"
    src.mkdir()
    (src / "a.txt").write_text("L'homme a mangé et que l'homme est un rôle.\n", encoding="utf-8")
    out = tmp_path / "o" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--pipeline", "treetagger", "--language", "fr",
                        "--treetagger", str(FAKE / "treetagger"), "--unitok", str(FAKE / "unitok")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    assert "using other.py" in r.stderr          # no French config in the stand-in unitok
    from app.corpus import Corpus
    c = Corpus(out.parent)
    words, pos = _tokens(c), _tokens(c, "pos")
    assert words[:4] == ["L'", "homme", "a", "mangé"] and c.ws[0] == 0
    assert pos[:4] == ["DET", "NOUN", "AUX", "VERB"]
    assert pos[words.index("et")] == "CCONJ" and pos[words.index("que")] == "SCONJ" and pos[words.index("est")] == "AUX"


def test_treetagger_pipeline_requires_tools(tmp_path):
    src = tmp_path / "t"
    src.mkdir()
    (src / "a.txt").write_text("x\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src),
                        "--output", str(tmp_path / "o" / "index"), "--pipeline", "treetagger"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "--treetagger" in r.stderr
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src),
                        "--output", str(tmp_path / "o" / "index"), "--pipeline", "treetagger",
                        "--treetagger", str(tmp_path), "--unitok", str(FAKE / "unitok")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode != 0 and "TreeTagger not found" in r.stderr


def test_tagsets_module_constants():
    assert set(tagsets.TAGSETS) == set(tagsets.LANGUAGE)


# ----------------------------------------------------------------------------- real unitok (optional)
REAL_UNITOK = os.environ.get("CORPUS_TEST_UNITOK")


@pytest.mark.skipif(not REAL_UNITOK or os.name == "nt",
                    reason="set CORPUS_TEST_UNITOK to an unpacked unitok-4.0 folder to run")
@pytest.mark.parametrize("lang,text,expected", [
    ("en", "It's America's idea. We don't know.",
     ["It", "'s", "America's", "idea", ".", "We", "do", "n't", "know", "."]),
    ("fr", "Aujourd'hui, l'homme est-il « là » ?",
     ["Aujourd'hui", ",", "l'", "homme", "est", "-il", '"', "là", '"', "?"]),
])
def test_real_unitok(tmp_path, lang, text, expected):
    """Real unitok 4.0 (uninorm + language config) with the TreeTagger stand-in."""
    src = tmp_path / "t"
    src.mkdir()
    (src / "a.txt").write_text(text + "\n", encoding="utf-8")
    out = tmp_path / "o" / "index"
    r = subprocess.run([sys.executable, str(ROOT / "build_corpus.py"), "--input", str(src), "--output", str(out),
                        "--pipeline", "treetagger", "--language", lang,
                        "--treetagger", str(FAKE / "treetagger"), "--unitok", REAL_UNITOK],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr + r.stdout
    from app.corpus import Corpus
    assert _tokens(Corpus(out.parent)) == expected


# ----------------------------------------------------------------------------- pipe robustness
def test_pipe_forces_utf8_in_children(tmp_path, monkeypatch):
    """Emulates Windows, where a child Python's stdin/stdout default to the ANSI code page:
    uninorm crashed on U+0303 (combining tilde) with cp1252 before the fix."""
    from annotation.treetagger import run_pipeline
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    monkeypatch.setenv("PYTHONUTF8", "0")
    text = "Ã̃ œuvre – “là” ̃ 中\n"
    src, dst = tmp_path / "in.txt", tmp_path / "out.txt"
    src.write_text(text, encoding="utf-8")
    echo = [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"]
    run_pipeline([echo, echo], src, dst)
    assert dst.read_text(encoding="utf-8") == text


def test_pipe_failure_stops_every_process(tmp_path):
    """When one command fails, the others are stopped and waited for before the error, so no
    process still holds the output file (on Windows the temporary folder could not be removed)."""
    import time
    from annotation.treetagger import run_pipeline
    src, dst = tmp_path / "in.txt", tmp_path / "out.txt"
    src.write_text("x\n", encoding="utf-8")
    fail = [sys.executable, "-c", "import sys; sys.exit(3)"]
    slow = [sys.executable, "-c", "import time; time.sleep(60)"]
    t0 = time.time()
    with pytest.raises(SystemExit, match="exit code 3"):
        run_pipeline([slow, fail, slow], src, dst)
    assert time.time() - t0 < 30
    dst.unlink()        # nothing holds it


def test_build_failure_cleans_temporary_folder(tmp_path, monkeypatch):
    """A failing tokeniser gives a one-line error, and the temporary folder is removed."""
    from annotation import treetagger
    monkeypatch.setattr(treetagger.tempfile, "tempdir", str(tmp_path))
    bad = [[sys.executable, "-c", "import sys; sys.exit(1)"]]
    with pytest.raises(SystemExit, match="failed with exit code 1"):
        treetagger.build([["a b"]], [{"file": "a.txt"}], "en", FAKE / "treetagger", None, tokenizer_cmd=bad)
    assert not list(tmp_path.glob("tt-*"))


# ----------------------------------------------------------------------------- sentence ends without <s>
def test_sentence_end_keeps_glued_closing_quote(tmp_path):
    """Without <s>, a closing quote or bracket glued to the final mark stays in the sentence, as do
    the dots of a spaced ellipsis; an unglued token after the mark starts a new sentence."""
    text = ("He\tPP\the\nsaid\tVVD\tsay\n\"\t``\t\"\n<g/>\nGo\tVV\tgo\n<g/>\n.\tSENT\t.\n<g/>\n\"\t''\t\"\n"
            "And\tCC\tand\nso\tRB\tso\n.\tSENT\t.\n.\tSENT\t.\n.\tSENT\t.\n"
            "Yes\tUH\tyes\n.\tSENT\t.\n\"\t``\t\"\nNo\tUH\tno\n")
    c, meta = _import(tmp_path, text, name="q.vert")
    words = _tokens(c)
    assert meta["n_sentences"] == 4
    starts = [words[i] for i in range(c.N) if i == 0 or c.sent[i] != c.sent[i - 1]]
    assert starts == ["He", "And", "Yes", '"']


def test_compare_indexes(tmp_path, capsys):
    import compare_indexes
    ref = _write(tmp_path, "ref.vert",
                 '<doc filename="a/one.txt">\n<s>\nThe\tDT\tthe-x\nNation\'s\tNNZ\tnation-n\nruns\tVVZ\trun-v\n'
                 '<g/>\n.\tSENT\t.-x\n</s>\n<s>\nGo\tVV\tgo-v\n</s>\n</doc>\n'
                 '<doc filename="two.txt">\n<s>\nHi\tUH\thi-x\n</s>\n</doc>\n')
    ours = _write(tmp_path, "ours.vert",
                  '<doc filename="b/one.txt">\nThe\tDT\tthe\nNation\tNN\tnation\n<g/>\n\'s\tZ\t\'s\nruns\tVVZ\trun\n'
                  '<g/>\n.\tSENT\t.\nGo\tVVP\tgo\n</doc>\n<doc filename="three.txt">\nX\tNN\tx\n</doc>\n')
    import import_vertical
    import_vertical.main(["--input", str(ours), "--output", str(tmp_path / "o" / "index")])
    res = compare_indexes.main([str(tmp_path / "o"), str(ref)])
    r = res["counts"]
    assert r["docs"] == 1 and res["unmatched"] == ["three.txt"]
    assert (r["ref_tokens"], r["our_tokens"], r["aligned"]) == (5, 6, 4)
    assert (r["tag_ok"], r["lemma_ok"]) == (3, 4)
    assert (r["ref_sents"], r["our_sents"], r["common_sents"]) == (2, 2, 2)
    assert res["tokens"] == [(("Nation's", "Nation 's"), 1)]
    assert res["tags"] == [(("VV", "VVP"), 1)]
    assert "Documents matched: 1" in capsys.readouterr().out
