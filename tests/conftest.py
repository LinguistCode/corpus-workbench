# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from corpus_factory import HAND_DOCS, random_docs, write_index  # noqa: E402


@pytest.fixture(scope="session")
def hand_corpus(tmp_path_factory):
    from app.corpus import Corpus
    d = write_index(tmp_path_factory.mktemp("hand") / "hand", HAND_DOCS, "Hand corpus")
    return Corpus(d)


@pytest.fixture(scope="session")
def random_corpus(tmp_path_factory):
    from app.corpus import Corpus
    d = write_index(tmp_path_factory.mktemp("rand") / "rand", random_docs(), "Random corpus")
    return Corpus(d)
