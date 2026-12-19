#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Annotate an existing corpus again, with the other pipeline (spaCy, or unitok + TreeTagger with
Sketch Engine's conventions), as a new corpus. The source corpus is not changed.

The text of each document is rebuilt from the source index (words and the spacing recorded
after each token; see annotation/reconstruct.py), then tokenised, tagged and lemmatised again.
The documents keep their order and their metadata (docs.json is copied unchanged), so the
metadata schema, the subcorpora and the excluded documents of the source apply to the new
corpus as they are; they are copied when the new corpus is written with --data (the Corpora
page copies them itself). Coding projects are not copied: their lines are token positions,
which change with the tokenisation.

Example:
  python reannotate.py --source data/corpora/my-corpus --data data --name "My corpus (TreeTagger)" \\
      --pipeline treetagger --language en --treetagger C:\\TreeTagger --unitok D:\\tools\\unitok-4.0
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from annotation.reconstruct import IndexText  # noqa: E402

SPACY_MODELS = {"en": "en_core_web_sm", "fr": "fr_core_news_sm"}
# files of a corpus folder that do not depend on the tokens (subcorpora are defined by metadata
# or by documents, excluded documents by file name); coding/ is left out on purpose
CORPUS_FILES = ("schema.json", "subcorpora.json", "excluded.json")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", required=True, type=Path, help="the corpus to re-annotate: its folder (holding index/)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--data", type=Path, help="the app's data folder: the new corpus goes to DATA/corpora/<id>, "
                                             "with the source's schema, subcorpora and excluded documents")
    g.add_argument("--output", type=Path, help="exact index folder to create (advanced; nothing else is copied)")
    p.add_argument("--id", help="folder name of the new corpus inside data/corpora (default: from --name)")
    p.add_argument("--name", required=True, help="display name of the new corpus")
    p.add_argument("--pipeline", choices=("spacy", "treetagger"), required=True)
    p.add_argument("--language", choices=("en", "fr"), help="default: the source corpus's language")
    p.add_argument("--model", help="spaCy model (default: en_core_web_sm or fr_core_news_sm)")
    p.add_argument("--n-process", type=int, default=1, help="spaCy worker processes")
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--split-hyphens", action="store_true", help="spaCy: split hyphenated words (see build_corpus.py)")
    p.add_argument("--treetagger", type=Path, help="TreeTagger folder, for --pipeline treetagger")
    p.add_argument("--unitok", type=Path, help="unitok folder, for --pipeline treetagger")
    p.add_argument("--no-inverted-index", action="store_true", help="do not write the inverted index")
    return p.parse_args(argv)


def source_index(path: Path) -> Path:
    path = Path(path)
    for d in (path / "index", path):
        if (d / "meta.json").is_file():
            return d
    sys.exit(f"No corpus index in {path}")


def copy_corpus_files(src_corpus: Path, dst_corpus: Path) -> list[str]:
    """Copy the schema, subcorpora and excluded documents of one corpus folder to another."""
    copied = []
    for name in CORPUS_FILES:
        f = Path(src_corpus) / name
        if f.is_file():
            tmp = Path(dst_corpus) / (name + ".tmp")
            shutil.copyfile(f, tmp)
            os.replace(tmp, Path(dst_corpus) / name)
            copied.append(name)
    return copied


def counts(meta: dict) -> str:
    return f"{meta['n_tokens']:,} tokens, {meta['n_sentences']:,} sentences, {meta['n_docs']:,} documents"


def change(old: int, new: int) -> str:
    d = new - old
    return f"{d:+,}" + (f", {100 * d / old:+.2f}%" if old else "")


def main(argv=None):
    a = parse_args(argv)
    src = source_index(a.source)
    src_corpus = src.parent if src.name == "index" else src
    if a.output is None:
        from build_corpus import slugify
        a.output = a.data / "corpora" / (a.id or slugify(a.name)) / "index"
    if a.output.resolve() == src.resolve():
        sys.exit("The new corpus must not replace the source corpus")
    t0 = time.time()
    print(f"Reading the source corpus {src_corpus.name} ...", flush=True)
    it = IndexText(src)
    lang = a.language or it.language
    if lang not in ("en", "fr"):
        sys.exit("The source corpus's language is not known: give --language en or fr")
    old = it.meta
    if it.spacing == "unknown":
        print("warning: the source corpus does not record where the spaces were (a vertical file without <g/>); "
              "its text is rebuilt with punctuation rules and is only an approximation", file=sys.stderr)
    origin = {
        "id": src_corpus.name, "name": old.get("name", src_corpus.name), "model": old.get("model"),
        "n_tokens": old["n_tokens"], "n_sentences": old["n_sentences"], "n_docs": old["n_docs"],
        "text": "exact" if it.spacing == "exact" else "approximate",
        "date": time.strftime("%Y-%m-%d %H:%M"),
    }
    # the documents keep their metadata, so the source's report on its metadata table still holds
    kept = {"metadata_table": old["metadata_table"]} if old.get("metadata_table") else {}
    print(f"Source: {counts(old)} ({old.get('model') or 'unknown annotation'})", flush=True)
    if a.pipeline == "spacy":
        try:
            import spacy  # noqa: F401
        except ImportError:
            sys.exit("spaCy is not installed: pip install -r requirements-build.txt")
        from build_corpus import annotate_spacy, write_spacy_index
        res = annotate_spacy(it.paragraphs, it.n_docs, a.model or SPACY_MODELS[lang], a.n_process,
                             a.batch_size, a.split_hyphens)
        meta = write_spacy_index(a.output, res, it.docs, {"name": a.name, "reannotated_from": origin, **kept},
                                 inverted_index=not a.no_inverted_index)
    else:
        if not a.treetagger or not a.unitok:
            sys.exit("--pipeline treetagger needs --treetagger DIR and --unitok DIR")
        from annotation.treetagger import build
        b, extra = build((it.paragraphs(d) for d in range(it.n_docs)), it.docs, lang, a.treetagger, a.unitok)
        meta = b.write(a.output, {"name": a.name, **extra, "reannotated_from": origin, **kept},
                       inverted_index=not a.no_inverted_index)
    if meta["n_docs"] != old["n_docs"]:
        sys.exit(f"Internal error: {meta['n_docs']} documents written for {old['n_docs']}")
    if a.data is not None:
        copied = copy_corpus_files(src_corpus, a.output.parent)
        if copied:
            print(f"Copied from the source corpus: {', '.join(copied)}")
    print(f"Corpus id: {a.output.parent.name}")
    print(f"Tokens: {old['n_tokens']:,} -> {meta['n_tokens']:,} ({change(old['n_tokens'], meta['n_tokens'])}); "
          f"sentences: {old['n_sentences']:,} -> {meta['n_sentences']:,} ({change(old['n_sentences'], meta['n_sentences'])}); "
          f"documents: {meta['n_docs']:,}")
    print(f"Done: {counts(meta)} in {time.time() - t0:.0f}s -> {a.output}")
    return meta


if __name__ == "__main__":
    main()
