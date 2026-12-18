#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Compare a corpus index with a reference annotation of the same texts, token by token: e.g. an
index built with --pipeline treetagger against the Sketch Engine export of the same files.

The reference is a vertical file (imported on the fly, as import_vertical.py does) or another
index folder. Documents are matched by file name (the last part of the `file` attribute), so the
two corpora may list them in different orders or folders. Within each pair of documents the two
token sequences are aligned with difflib.SequenceMatcher (Ratcliff/Obershelp matching blocks).

Reported, over all matched documents:
  tokens       share of reference tokens found identical (same form, aligned)
  tag, lemma   agreement on aligned tokens (exact string match)
  sentences    boundaries in common (a sentence start on an aligned token in both);
               precision = common / ours, recall = common / reference
and the most frequent differences of each kind.

Example:
  python compare_indexes.py data/corpora/corpus-tt corpus.vert
"""
from __future__ import annotations

import argparse
import difflib
import sys
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath


def load(path: Path, tmp: Path):
    from app.corpus import Corpus
    path = Path(path)
    if path.is_file():
        import import_vertical
        import_vertical.main(["--input", str(path), "--output", str(tmp / "ref" / "index"), "--name", "reference"])
        return Corpus(tmp / "ref")
    return Corpus(path.parent if path.name == "index" else path)


def doc_tokens(c, d):
    a, b = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
    out = {}
    for attr in ("word", "tag", "lemma"):
        lex = c._lex[attr]
        out[attr] = [lex[i] for i in c._cols[attr][a:b]]
    s = c.sent[a:b]
    out["starts"] = {i for i in range(b - a) if i == 0 or s[i] != s[i - 1]}
    return out


def key(meta):
    return PurePosixPath(meta.get("file", "").replace("\\", "/")).name


def compare(ours, ref, top=15):
    ref_by = {}
    for d, m in enumerate(ref.docs):
        ref_by.setdefault(key(m), []).append(d)
    r = Counter()
    tok_diff, tag_diff, lem_diff, extra_s, missing_s = Counter(), Counter(), Counter(), Counter(), Counter()
    unmatched = []
    for d, m in enumerate(ours.docs):
        cands = ref_by.get(key(m))
        if not cands:
            unmatched.append(key(m))
            continue
        rd = cands.pop(0)
        o, g = doc_tokens(ours, d), doc_tokens(ref, rd)
        r["docs"] += 1
        r["ref_tokens"] += len(g["word"])
        r["our_tokens"] += len(o["word"])
        sm = difflib.SequenceMatcher(None, g["word"], o["word"], autojunk=False)
        g2o = {}
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for k in range(i2 - i1):
                    g2o[i1 + k] = j1 + k
            else:
                tok_diff[(" ".join(g["word"][i1:i2]), " ".join(o["word"][j1:j2]))] += 1
        for i, j in g2o.items():
            r["aligned"] += 1
            t_ok = g["tag"][i] == o["tag"][j]
            l_ok = g["lemma"][i] == o["lemma"][j]
            r["tag_ok"] += t_ok
            r["lemma_ok"] += l_ok
            r["both_ok"] += t_ok and l_ok
            if not t_ok:
                tag_diff[(g["tag"][i], o["tag"][j])] += 1
            if not l_ok:
                lem_diff[(g["word"][i], g["lemma"][i], o["lemma"][j])] += 1
        ref_starts = {g2o[i] for i in g["starts"] if i in g2o}
        r["ref_sents"] += len(g["starts"])
        r["our_sents"] += len(o["starts"])
        r["common_sents"] += len(ref_starts & o["starts"])
        for j in o["starts"] - ref_starts:
            extra_s[(o["word"][j - 1] if j else "", o["word"][j])] += 1
        for j in ref_starts - o["starts"]:
            missing_s[(o["word"][j - 1] if j else "", o["word"][j])] += 1
    return {"counts": r, "unmatched": unmatched, "tokens": tok_diff.most_common(top), "tags": tag_diff.most_common(top),
            "lemmas": lem_diff.most_common(top), "sent_extra": extra_s.most_common(top),
            "sent_missing": missing_s.most_common(top)}


def pct(a, b):
    return f"{a / b:.2%}" if b else "-"


def report(res, out=sys.stdout):
    r = res["counts"]
    p = lambda *a: print(*a, file=out)  # noqa: E731
    p(f"Documents matched: {r['docs']}" + (f"; not found in the reference: {len(res['unmatched'])}" if res["unmatched"] else ""))
    p(f"Tokens: reference {r['ref_tokens']:,}, ours {r['our_tokens']:,}; identical and aligned "
      f"{r['aligned']:,} ({pct(r['aligned'], r['ref_tokens'])} of the reference)")
    p(f"On aligned tokens: tag {pct(r['tag_ok'], r['aligned'])}, lemma {pct(r['lemma_ok'], r['aligned'])}, "
      f"both {pct(r['both_ok'], r['aligned'])}")
    p(f"Sentences: reference {r['ref_sents']:,}, ours {r['our_sents']:,}; common boundaries {r['common_sents']:,} "
      f"(precision {pct(r['common_sents'], r['our_sents'])}, recall {pct(r['common_sents'], r['ref_sents'])})")
    for title, rows, fmt in (
            ("Token differences (reference -> ours)", res["tokens"], lambda k: f"{k[0]!r} -> {k[1]!r}"),
            ("Tag differences (reference, ours)", res["tags"], lambda k: f"{k[0]} -> {k[1]}"),
            ("Lemma differences (word: reference -> ours)", res["lemmas"], lambda k: f"{k[0]}: {k[1]} -> {k[2]}"),
            ("Sentence starts only in ours (previous token | token)", res["sent_extra"], lambda k: f"{k[0]} | {k[1]}"),
            ("Sentence starts only in the reference", res["sent_missing"], lambda k: f"{k[0]} | {k[1]}")):
        if rows:
            p(f"\n{title}:")
            for k, n in rows:
                p(f"  {n:>7,}  {fmt(k)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ours", type=Path, help="corpus folder (data/corpora/<id>) or its index/ folder")
    ap.add_argument("reference", type=Path, help="vertical file (e.g. a Sketch Engine export) or corpus folder")
    ap.add_argument("--top", type=int, default=15, help="differences listed per kind (default 15)")
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        ours = load(a.ours, Path(tmp))
        ref = load(a.reference, Path(tmp))
        res = compare(ours, ref, a.top)
    if not res["counts"]["docs"]:
        sys.exit("No document of the first corpus has a file name found in the reference")
    report(res)
    return res


if __name__ == "__main__":
    main()
