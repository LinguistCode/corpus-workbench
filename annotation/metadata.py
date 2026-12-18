# SPDX-License-Identifier: GPL-3.0-or-later
"""Document metadata for imported corpora: file-name dates, folder levels and a CSV.

Same rules as build_corpus.py (kept separate so that the two scripts evolve independently):
a date in the file name gives `date` (YYYY-MM-DD) and `year`, sub-folder levels are named with
--folder-attr, and a CSV with a `file` column adds or overrides attributes.

File-name dates: years 1000-2099, not glued to a preceding letter or digit (so `ch2003` is not a
year), optionally followed by month and day (1862-04-03, 1862_04_03, 18620403); the date must
exist in the calendar. `filename_dates=False` (--no-filename-dates) turns this off.
A `date` (from the CSV or the vertical file) in the form YYYY, YYYY-MM or YYYY-MM-DD sets `year`.
"""
from __future__ import annotations

import csv
import datetime
import re
import sys
from pathlib import PurePosixPath

DATE_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
YEAR_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})(?!\d)")
DATE_VALUE_RE = re.compile(r"^(\d{4})(?:-(0[1-9]|1[0-2])(?:-(\d{2}))?)?$")


def _valid(y, m, d) -> bool:
    try:
        datetime.date(int(y), int(m), int(d))
        return True
    except ValueError:
        return False


def filename_date(stem: str):
    """(date, None) or (None, year) or (None, None) for a file name without extension."""
    for m in DATE_RE.finditer(stem):
        if _valid(*m.groups()):
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}", None
    y = YEAR_RE.search(stem)
    return None, (y.group(1) if y else None)


def year_of_date(v):
    """The year of a YYYY, YYYY-MM or YYYY-MM-DD value, else None."""
    m = DATE_VALUE_RE.match(str(v).strip())
    if not m:
        return None
    if m.group(3) and not _valid(m.group(1), m.group(2), m.group(3)):
        return None
    return m.group(1)


def load_metadata_csv(path) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "file" not in rows[0]:
        sys.exit(f"{path}: the CSV needs a header row with a `file` column")
    out = {}
    for r in rows:
        key = r.pop("file").strip()
        clean = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        p = PurePosixPath(key.replace("\\", "/"))
        for variant in {key, p.name, p.stem}:
            out[variant] = clean
    return out


def enrich(meta: dict, folder_attr: str | None, csv_meta: dict, filename_dates: bool = True) -> dict:
    """meta must hold `file` (a path with / separators). Returns meta with date/year,
    folder attributes and CSV columns added."""
    p = PurePosixPath(meta["file"].replace("\\", "/"))
    if folder_attr:
        names = [n.strip() for n in folder_attr.split(",") if n.strip()]
        for name, part in zip(names, p.parts[:-1]):
            meta.setdefault(name, part)
    if "date" not in meta and filename_dates:
        date, year = filename_date(p.stem)
        if date:
            meta["date"] = date
        elif year and "year" not in meta:
            meta["year"] = year
    for key in (meta["file"], p.name, p.stem):
        if key in csv_meta:
            meta.update({k: v for k, v in csv_meta[key].items() if v != ""})
            break
    if meta.get("date") and year_of_date(meta["date"]):
        meta["year"] = year_of_date(meta["date"])
    return meta
