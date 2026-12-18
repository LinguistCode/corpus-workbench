# SPDX-License-Identifier: GPL-3.0-or-later
"""Export of a lexical matrix (items x parts of the corpus) for R, Python or a spreadsheet.

The table is Corpus.contingency's, the one correspondence analysis uses. The zip holds:
- matrix.csv (or .tsv): the wide table, items in rows and parts in columns (or the transpose);
- matrix_long.csv: one line per non-zero cell (item, part, f, part size, relative frequency);
- parts.csv: each part with its number of documents and size (and each document's metadata when the
  parts are documents);
- parameters.json and README.txt: the settings, the definitions and how to read the files.

Relative frequency of item i in part j: f_ij / N_j x base, N_j = number of tokens of the counting
unit in part j (all of them, not only those of the exported rows).
"""
from __future__ import annotations

import csv
import io
import json
import tempfile
import zipfile

import numpy as np

from . import __version__

LAYOUTS = ("items_parts", "parts_items")
VALUES = ("raw", "relative")
BASES = (1_000_000, 100_000, 10_000, 1)
SEPS = {"csv": ",", "tsv": "\t"}
UNIT_NAMES = {"tokens": "all tokens", "words": "words (no punctuation)", "nopunctnum": "words, no numbers",
              "alpha": "letter-only words (is_alpha)"}
CELL_BLOCK = 2_000_000          # cells made dense at a time when writing the wide table


def _num(x: float) -> str:
    """A float with 10 significant digits, without a trailing exponent for ordinary values."""
    return format(float(x), ".10g")


def select(corpus, *, sid=None, attr="lemma", unit="words", group_attr=None, group_subcorpora=None, by_doc=False,
           min_freq=1, min_range=1, max_rows=0, item_regex=""):
    """The rows of the export: items with total frequency >= min_freq in at least min_range parts
    (and matching item_regex), most frequent first, at most max_rows (0 = all). Returns
    (contingency dict, row ids, number of items that passed the filters before max_rows)."""
    ct = corpus.contingency(sid, attr, unit, group_attr, group_subcorpora, by_doc, max_parts=None)
    M = ct["matrix"]
    f = np.asarray(M.sum(axis=1)).ravel()
    M.eliminate_zeros()
    rng = np.diff(M.indptr)                       # number of parts in which each item occurs
    ok = (f >= max(1, int(min_freq))) & (rng >= max(1, int(min_range)))
    rows, n = corpus.item_order(attr, f, ok, item_regex, max(0, int(max_rows)))
    if not len(rows):
        raise ValueError("No item passes the filters: lower the thresholds")
    return ct, rows, n


def write_zip(corpus, out, *, sid=None, attr="lemma", unit="words", group_attr=None, group_subcorpora=None,
              by_doc=False, min_freq=1, min_range=1, max_rows=0, item_regex="", values="raw", base=1_000_000,
              layout="items_parts", fmt="csv"):
    """Write the export zip to the binary file object `out`. Returns the parameters (dict)."""
    if layout not in LAYOUTS:
        raise ValueError(f"Unknown layout {layout}")
    if values not in VALUES:
        raise ValueError(f"Unknown values {values}")
    if int(base) not in BASES:
        raise ValueError(f"Unknown base {base}: use one of {', '.join(map(str, BASES))}")
    if fmt not in SEPS:
        raise ValueError(f"Unknown format {fmt}")
    base = int(base)
    ct, rows, n_pass = select(corpus, sid=sid, attr=attr, unit=unit, group_attr=group_attr,
                              group_subcorpora=group_subcorpora, by_doc=by_doc, min_freq=min_freq,
                              min_range=min_range, max_rows=max_rows, item_regex=item_regex)
    sep, ext = SEPS[fmt], fmt
    lex = corpus.lexicon(attr)
    items = [lex[i] for i in rows]
    labels = ct["labels"]
    sizes = np.asarray(ct["sizes"], dtype=float)
    M = ct["matrix"][rows]                       # selected items x parts (CSR)
    P = M.shape[1]
    scale = np.divide(base, sizes, out=np.full(P, np.nan), where=sizes > 0)
    columns = "documents" if by_doc else "subcorpora" if group_subcorpora else f"values of {group_attr or corpus.default_group_attr()}"
    params = {
        "corpus": corpus.meta.get("name", corpus.cid), "corpus_id": corpus.cid,
        "subcorpus": corpus.subcorpus_name(sid), "rows": attr, "columns": columns,
        "counted": unit, "counted_description": UNIT_NAMES.get(unit, unit),
        "min_freq": int(min_freq), "min_range": int(min_range), "max_rows": int(max_rows), "item_regex": item_regex,
        "values_in_wide_table": values, "relative_base": base, "layout": layout, "format": fmt,
        "n_items": len(items), "n_items_passing_filters": int(n_pass), "n_parts": P,
        "total_in_matrix": int(M.sum()), "tokens_in_parts": int(sizes.sum()),
        "overlapping_parts": bool(ct["overlap"]), "app_version": __version__,
    }

    def text(zf, name):
        return io.TextIOWrapper(zf.open(name, "w", force_zip64=True), encoding="utf-8", newline="")

    def cell(v):
        return str(int(v)) if values == "raw" else _num(v)

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        # wide table
        with text(zf, f"matrix.{ext}") as fh:
            w = csv.writer(fh, delimiter=sep, lineterminator="\n")
            if layout == "items_parts":
                w.writerow(["item", *labels])
                A, names = M, items
                mult = scale[None, :]
            else:
                w.writerow(["part", *items])
                A, names = M.T.tocsr(), labels
                mult = scale[:, None]
            step = max(1, CELL_BLOCK // max(1, A.shape[1]))
            for a in range(0, A.shape[0], step):
                block = A[a:a + step].toarray()
                if values == "relative":
                    block = block * (mult if layout == "items_parts" else mult[a:a + step])
                for name, r in zip(names[a:a + step], block.tolist()):
                    w.writerow([name, *map(cell, r)])
        # long table: non-zero cells only
        with text(zf, f"matrix_long.{ext}") as fh:
            w = csv.writer(fh, delimiter=sep, lineterminator="\n")
            w.writerow(["item", "part", "f", "part_size", "relative"])
            for i, name in enumerate(items):
                a, b = M.indptr[i], M.indptr[i + 1]
                js, fs = M.indices[a:b], M.data[a:b]
                o = np.argsort(js)
                for j, fv in zip(js[o].tolist(), fs[o].tolist()):
                    w.writerow([name, labels[j], fv, int(sizes[j]), _num(fv * scale[j])])
        # parts
        with text(zf, f"parts.{ext}") as fh:
            w = csv.writer(fh, delimiter=sep, lineterminator="\n")
            if by_doc:
                keys = []
                for d in ct["doc_ids"]:
                    for k in corpus.docs[d]:
                        if k not in keys and k != "file":
                            keys.append(k)
                w.writerow(["part", "documents", "size", "file", *keys])
                for j, d in enumerate(ct["doc_ids"]):
                    meta = corpus.docs[d]
                    w.writerow([labels[j], ct["docs"][j], ct["sizes"][j], meta.get("file", ""),
                                *[meta.get(k, "") for k in keys]])
            else:
                w.writerow(["part", "documents", "size"])
                for j, l in enumerate(labels):
                    w.writerow([l, ct["docs"][j], ct["sizes"][j]])
        zf.writestr("parameters.json", json.dumps(params, indent=2, ensure_ascii=False) + "\n")
        zf.writestr("README.txt", readme(params, ext))
    return params


def readme(p: dict, ext: str) -> str:
    base = {1_000_000: "per million", 100_000: "per 100,000", 10_000: "per 10,000", 1: "as a proportion (base 1)"}[p["relative_base"]]
    sep = "\\t" if ext == "tsv" else ","
    wide = ("items in rows (first column: item), parts in columns" if p["layout"] == "items_parts"
            else "parts in rows (first column: part), items in columns")
    return f"""Lexical matrix exported by Lexidion Lab {p["app_version"]}
Corpus: {p['corpus']} | subcorpus: {p['subcorpus']}
Rows: {p['rows']} | columns (parts): {p['columns']} | counted: {p['counted_description']}
Items: {p['n_items']} of the {p['n_items_passing_filters']} that have frequency >= {p['min_freq']} in at least {p['min_range']} part(s){f" and match the regular expression {p['item_regex']}" if p['item_regex'] else ""}{f", the {p['max_rows']} most frequent" if p['max_rows'] else ""} (ties in alphabetical order).
Parts: {p['n_parts']}{" (they overlap: a document in several parts is counted in each)" if p['overlapping_parts'] else ""}

Files (UTF-8, separator {sep}, first line = header)
- matrix.{ext}: {wide}; values = {"raw counts" if p['values_in_wide_table'] == "raw" else "relative frequencies " + base}.
- matrix_long.{ext}: one line per non-zero cell: item, part, f (raw count), part_size, relative ({base}).
  Cells with f = 0 are not listed.
- parts.{ext}: each part with its number of documents and its size (and, for documents, the file and metadata).
- parameters.json: these settings, machine-readable.

Definitions
- f_ij: occurrences of item i in part j, counting only {p['counted_description']}.
- size N_j: number of tokens of that kind in part j (all of them, not only those of the exported items).
- relative frequency: f_ij / N_j x {p['relative_base']:,}.
- Items are the values of the token attribute "{p['rows']}" as stored in the index.

Reading the files
- R:      m <- read.delim("matrix.{ext}", sep = "{sep}", row.names = 1, check.names = FALSE, na.strings = character(0), encoding = "UTF-8")
- Python: pandas.read_csv("matrix.{ext}", sep="{sep}", index_col=0, keep_default_na=False)
  (keep_default_na=False keeps items such as "NA" or "null" as text)
"""
