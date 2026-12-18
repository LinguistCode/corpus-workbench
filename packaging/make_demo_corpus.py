#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Cut the demo corpus shipped with the Windows app out of the full corpus of 3,326 presidential
speeches (data/corpora/21st-century-presidents, kept locally: it is not in the public repository),
without re-annotating anything.

Selection (reproducible): for every president and year of his presidency, PER_YEAR speeches
drawn at random without replacement (numpy.random.default_rng(SEED)), or all of them when that
year has fewer:
    George W. Bush  2001-2008
    Barack Obama    2009-2017   (January 2017: 3 speeches, all kept)
The one Obama document filed under 2008 (before his presidency) and all Trump speeches are left
out. With the defaults (5 per year, seed 2026) this gives 83 speeches.

Tokens, lemmas, tags, sentences and document metadata are copied unchanged; lexicon ids are
renumbered over the selected documents. The metadata settings (schema.json) are copied and the
subcorpora Bush and Obama kept.

  python packaging/make_demo_corpus.py OUT_DIR [--source data/corpora/21st-century-presidents]

The result is committed as data/corpora/us-presidents-demo (without the inverted index, which
the Windows build adds): the full corpus is not part of the public repository.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TERMS = {"Bush": range(2001, 2009), "Obama": range(2009, 2018)}
PER_YEAR = 5
SEED = 2026
NAME = "US presidential speeches (demo: Bush & Obama)"


def select(docs: list[dict], per_year: int = PER_YEAR, seed: int = SEED) -> list[int]:
    """Indices (ascending) of the documents in the demo corpus."""
    rng = np.random.default_rng(seed)
    chosen = []
    for president, years in TERMS.items():          # fixed order: the draws do not depend on dict order
        for year in years:
            group = [i for i, d in enumerate(docs) if d.get("president") == president and d.get("year") == str(year)]
            if len(group) <= per_year:
                chosen += group
            else:
                chosen += sorted(rng.choice(group, size=per_year, replace=False).tolist())
    return sorted(chosen)


def cut(src: Path, out: Path, keep: list[int], name: str = NAME, rule: str = "", inverted_index: bool = True) -> dict:
    sidx, oidx = src / "index", out / "index"
    meta = json.loads((sidx / "meta.json").read_text(encoding="utf-8"))
    docs = json.loads((sidx / "docs.json").read_text(encoding="utf-8"))
    starts = np.load(sidx / "doc_starts.npy").astype(np.int64)
    spans = [(int(starts[d]), int(starts[d + 1])) for d in keep]
    take = np.concatenate([np.arange(a, b) for a, b in spans])
    oidx.mkdir(parents=True, exist_ok=True)
    for attr in meta["attrs"]:
        lex = json.loads((sidx / f"{attr}.lex.json").read_text(encoding="utf-8"))
        col = np.load(sidx / f"{attr}.npy")[take]
        used, new = np.unique(col, return_inverse=True)
        np.save(oidx / f"{attr}.npy", new.astype(np.int32))
        (oidx / f"{attr}.lex.json").write_text(json.dumps([lex[i] for i in used], ensure_ascii=False), encoding="utf-8")
    np.save(oidx / "ws.npy", np.load(sidx / "ws.npy")[take])
    sent = np.load(sidx / "sent.npy")[take]
    new_sent = np.concatenate([[0], np.cumsum(sent[1:] != sent[:-1])]).astype(np.int32)
    # a sentence never spans two documents in the source; keep it so after the cut
    first = np.cumsum([0] + [b - a for a, b in spans])[:-1]
    for k in first[1:]:
        if new_sent[k] == new_sent[k - 1]:
            new_sent[k:] += 1
    np.save(oidx / "sent.npy", new_sent)
    np.save(oidx / "doc_starts.npy", np.concatenate([[0], np.cumsum([b - a for a, b in spans])]).astype(np.int64))
    (oidx / "docs.json").write_text(json.dumps([docs[d] for d in keep], ensure_ascii=False), encoding="utf-8")
    out_meta = {**meta, "name": name, "n_tokens": int(len(take)), "n_docs": len(keep),
                "n_sentences": int(new_sent[-1]) + 1 if len(new_sent) else 0, "language": meta.get("language", "en"),
                "built": meta.get("built"),
                "sample": {"source": meta.get("name"), "source_docs": len(docs), "rule": rule}}
    (oidx / "meta.json").write_text(json.dumps(out_meta, indent=2), encoding="utf-8")
    if (src / "schema.json").exists():
        (out / "schema.json").write_text((src / "schema.json").read_text(encoding="utf-8"), encoding="utf-8")
    if (src / "subcorpora.json").exists():
        values = {d.get("president") for d in (docs[i] for i in keep)}
        subs = [s for s in json.loads((src / "subcorpora.json").read_text(encoding="utf-8"))
                if set(s.get("filters", {}).get("president", [])) <= values and not s.get("ranges")]
        (out / "subcorpora.json").write_text(json.dumps(subs, indent=1, ensure_ascii=False), encoding="utf-8")
    if inverted_index:
        from app.invindex import build as build_inverted_index
        build_inverted_index(out, quiet=True)
    return out_meta


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path, help="corpus folder to create, e.g. build/data/corpora/us-presidents-demo")
    p.add_argument("--source", type=Path, default=ROOT / "data" / "corpora" / "21st-century-presidents")
    p.add_argument("--per-year", type=int, default=PER_YEAR)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--no-inverted-index", action="store_true")
    a = p.parse_args(argv)
    docs = json.loads((a.source / "index" / "docs.json").read_text(encoding="utf-8"))
    keep = select(docs, a.per_year, a.seed)
    rule = (f"{a.per_year} speeches per president and year drawn with numpy default_rng({a.seed}) "
            "(all when fewer): Bush 2001-2008, Obama 2009-2017")
    m = cut(a.source, a.out, keep, rule=rule, inverted_index=not a.no_inverted_index)
    print(f"{m['n_docs']} documents, {m['n_tokens']:,} tokens, {m['n_sentences']:,} sentences -> {a.out}")


if __name__ == "__main__":
    main()
