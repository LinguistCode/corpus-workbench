"""
A CQL (Corpus Query Language) engine over a positional numpy index.

Supported syntax (the core of Sketch Engine / CWB CQL):

  "fear"                      bare string: regex on the default attribute
  [lemma="fear"]              attribute = regex (full match)
  [word!="the"]               negated regex
  [lc=="a.b"]                 literal comparison (no regex)
  [lemma="fear" & tag="N.*"]  boolean & | ! and parentheses inside brackets
  "terror"%c                  %c flag: case-insensitive
  []                          any token
  X? X* X+ X{2} X{1,3} X{,3} X{2,}   repetition of a token or a (group)
  ( A B | C )                 grouping and alternation of sequences
  ... within s                matches may not cross a sentence boundary
  ... within <doc president="Obama|Trump" year="201." />
                              restrict to documents whose metadata match

Matches never cross document boundaries. For each start position the longest
match is kept. Unbounded repetitions (* and +) stop after MAX_REPEAT tokens.
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

MAX_REPEAT = 25


class CQLError(ValueError):
    pass


# --------------------------------------------------------------------------- lexer
_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<flag>%[a-z]+)
  | (?P<op>!==|==|!=|[\[\](){},|&!=?*+<>/])
  | (?P<num>\d+)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_.-]*)
""", re.X)


@dataclass
class Tok:
    kind: str
    value: str
    pos: int


def lex(q: str) -> list[Tok]:
    out, i = [], 0
    while i < len(q):
        m = _TOKEN_RE.match(q, i)
        if not m:
            raise CQLError(f"Unexpected character {q[i]!r} at position {i + 1}")
        kind = m.lastgroup
        if kind != "ws":
            val = m.group(kind)
            if kind == "str":
                body = val[1:-1]
                # unescape only the quote character; keep other escapes for the regex
                val = body.replace("\\" + val[0], val[0])
            out.append(Tok(kind, val, i))
        i = m.end()
    out.append(Tok("eof", "", len(q)))
    return out


# --------------------------------------------------------------------------- AST
@dataclass
class Leaf:          # attribute test
    attr: str
    op: str          # "=", "!=", "==", "!=="
    value: str
    icase: bool = False


@dataclass
class Not:
    e: object


@dataclass
class And:
    a: object
    b: object


@dataclass
class Or:
    a: object
    b: object


@dataclass
class AnyTok:
    pass


@dataclass
class TokenNode:
    expr: object


@dataclass
class SeqNode:
    items: list


@dataclass
class AltNode:
    branches: list


@dataclass
class RepNode:
    item: object
    mn: int
    mx: int | None


@dataclass
class Query:
    root: object
    within_s: bool = False
    doc_filters: dict = field(default_factory=dict)  # attr -> regex


# --------------------------------------------------------------------------- parser
class Parser:
    def __init__(self, q: str, attrs: set[str], default_attr: str):
        self.toks = lex(q)
        self.i = 0
        self.attrs = attrs
        self.default_attr = default_attr

    @property
    def cur(self) -> Tok:
        return self.toks[self.i]

    def take(self, kind=None, value=None) -> Tok:
        t = self.cur
        if (kind and t.kind != kind) or (value is not None and t.value != value):
            want = value or kind
            got = t.value or "end of query"
            raise CQLError(f"Expected {want!r} but found {got!r} at position {t.pos + 1}")
        self.i += 1
        return t

    def accept(self, kind, value=None) -> Tok | None:
        t = self.cur
        if t.kind == kind and (value is None or t.value == value):
            self.i += 1
            return t
        return None

    def parse(self) -> Query:
        if self.cur.kind == "eof":
            raise CQLError("Empty query")
        root = self.alt()
        q = Query(root)
        while self.cur.kind == "ident" and self.cur.value == "within":
            self.take()
            self.within(q)
        if self.cur.kind != "eof":
            raise CQLError(f"Unexpected {self.cur.value!r} at position {self.cur.pos + 1}")
        return q

    def within(self, q: Query):
        if self.accept("op", "<"):
            name = self.take("ident").value
            if name == "s":
                q.within_s = True
            elif name in ("doc", "text"):
                while self.cur.kind == "ident":
                    attr = self.take("ident").value
                    self.take("op", "=")
                    q.doc_filters[attr] = self.take("str").value
            else:
                raise CQLError(f"Unknown structure <{name}>: use <s/> or <doc .../>")
            self.accept("op", "/")
            self.take("op", ">")
        else:
            name = self.take("ident").value
            if name == "s":
                q.within_s = True
            elif name not in ("doc", "text"):
                raise CQLError(f"Unknown structure {name!r}: use s or doc")

    # sequence level
    def alt(self):
        branches = [self.seq()]
        while self.accept("op", "|"):
            branches.append(self.seq())
        return branches[0] if len(branches) == 1 else AltNode(branches)

    def seq(self):
        items = []
        while self.cur.kind == "str" or (self.cur.kind == "op" and self.cur.value in "[("):
            items.append(self.repeat())
        if not items:
            got = self.cur.value or "end of query"
            raise CQLError(f"Expected a token like [lemma=\"...\"] or \"...\" but found {got!r} at position {self.cur.pos + 1}")
        return items[0] if len(items) == 1 else SeqNode(items)

    def repeat(self):
        item = self.atom()
        while True:
            if self.accept("op", "?"):
                item = RepNode(item, 0, 1)
            elif self.accept("op", "*"):
                item = RepNode(item, 0, None)
            elif self.accept("op", "+"):
                item = RepNode(item, 1, None)
            elif self.cur.kind == "op" and self.cur.value == "{":
                self.take()
                mn = int(self.take("num").value) if self.cur.kind == "num" else 0
                mx: int | None = mn
                if self.accept("op", ","):
                    mx = int(self.take("num").value) if self.cur.kind == "num" else None
                self.take("op", "}")
                if mx is not None and mx < mn:
                    raise CQLError(f"Bad repetition {{{mn},{mx}}}")
                item = RepNode(item, mn, mx)
            else:
                return item

    def atom(self):
        if self.accept("op", "("):
            node = self.alt()
            self.take("op", ")")
            return node
        if self.cur.kind == "str":
            val = self.take().value
            icase = self.flags()
            return TokenNode(Leaf(self.default_attr, "=", val, icase))
        self.take("op", "[")
        if self.accept("op", "]"):
            return TokenNode(AnyTok())
        e = self.or_expr()
        self.take("op", "]")
        return TokenNode(e)

    def flags(self) -> bool:
        icase = False
        while self.cur.kind == "flag":
            f = self.take().value
            if "c" in f:
                icase = True
        return icase

    # token level
    def or_expr(self):
        e = self.and_expr()
        while self.accept("op", "|"):
            e = Or(e, self.and_expr())
        return e

    def and_expr(self):
        e = self.not_expr()
        while self.accept("op", "&"):
            e = And(e, self.not_expr())
        return e

    def not_expr(self):
        if self.accept("op", "!"):
            return Not(self.not_expr())
        if self.accept("op", "("):
            e = self.or_expr()
            self.take("op", ")")
            return e
        t = self.take("ident")
        if t.value not in self.attrs:
            raise CQLError(f"Unknown attribute {t.value!r}; available: {', '.join(sorted(self.attrs))}")
        op = self.cur.value if self.cur.kind == "op" else ""
        if op not in ("=", "!=", "==", "!=="):
            raise CQLError(f"Expected = or != after {t.value} at position {self.cur.pos + 1}")
        self.take()
        val = self.take("str").value
        return Leaf(t.value, op, val, self.flags())


def parse(q: str, attrs: set[str], default_attr: str = "word") -> Query:
    return Parser(q, attrs, default_attr).parse()


# --------------------------------------------------------------------------- evaluation
class Matcher:
    """Evaluates a parsed Query against a Corpus (see corpus.py)."""

    TABLE_CACHE_SIZE = 512

    def __init__(self, corpus):
        self.c = corpus
        # Per-instance cache of lexicon truth tables. (functools.lru_cache on the method
        # would be shared by the class and keep every corpus alive after it is unloaded.)
        self._tables: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self._tables_lock = threading.Lock()

    def _table(self, attr: str, op: str, value: str, icase: bool) -> np.ndarray:
        key = (attr, op, value, icase)
        with self._tables_lock:
            hit = self._tables.get(key)
            if hit is not None:
                self._tables.move_to_end(key)
                return hit
        hit = self._compute_table(attr, op, value, icase)
        hit.flags.writeable = False
        with self._tables_lock:
            self._tables[key] = hit
            while len(self._tables) > self.TABLE_CACHE_SIZE:
                self._tables.popitem(last=False)
        return hit

    def _compute_table(self, attr: str, op: str, value: str, icase: bool) -> np.ndarray:
        lexicon = self.c.lexicon(attr)
        if op in ("==", "!=="):
            if icase:
                v = value.lower()
                hit = np.fromiter((s.lower() == v for s in lexicon), bool, len(lexicon))
            else:
                hit = np.zeros(len(lexicon), bool)
                idx = self.c.lex_index(attr).get(value)
                if idx is not None:
                    hit[idx] = True
        else:
            try:
                rx = re.compile(value, re.IGNORECASE if icase else 0)
            except re.error as ex:
                raise CQLError(f"Invalid regular expression {value!r}: {ex}") from None
            hit = np.fromiter((rx.fullmatch(s) is not None for s in lexicon), bool, len(lexicon))
        if op in ("!=", "!=="):
            hit = ~hit
        return hit

    def eval_expr(self, e, pos: np.ndarray) -> np.ndarray:
        if isinstance(e, Leaf):
            return self._table(e.attr, e.op, e.value, e.icase)[self.c.attr(e.attr)[pos]]
        if isinstance(e, AnyTok):
            return np.ones(len(pos), bool)
        if isinstance(e, Not):
            return ~self.eval_expr(e.e, pos)
        if isinstance(e, And):
            m = self.eval_expr(e.a, pos)
            if m.any():
                m[m] = self.eval_expr(e.b, pos[m])
            return m
        if isinstance(e, Or):
            return self.eval_expr(e.a, pos) | self.eval_expr(e.b, pos)
        raise TypeError(e)

    @staticmethod
    def _dedup(s: np.ndarray, e: np.ndarray):
        if len(s) < 2:
            return s, e
        key = np.unique(s.astype(np.int64) << 32 | e.astype(np.int64))
        return (key >> 32).astype(np.int64), (key & 0xFFFFFFFF).astype(np.int64)

    def _step(self, node, s, e, within_s):
        c = self.c
        if isinstance(node, TokenNode):
            ok = e < c.N
            s, e = s[ok], e[ok]
            m = self.eval_expr(node.expr, e)
            s, e = s[m], e[m]
            same = c.doc_id[e] == c.doc_id[s]
            if within_s:
                same &= c.sent[e] == c.sent[s]
            return s[same], e[same] + 1
        if isinstance(node, SeqNode):
            for it in node.items:
                s, e = self._step(it, s, e, within_s)
                if not len(s):
                    break
            return s, e
        if isinstance(node, AltNode):
            parts = [self._step(b, s, e, within_s) for b in node.branches]
            return self._dedup(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]))
        if isinstance(node, RepNode):
            acc_s, acc_e = [], []
            cur_s, cur_e = s, e
            k = 0
            limit = node.mx if node.mx is not None else max(node.mn, MAX_REPEAT)
            while True:
                if k >= node.mn:
                    acc_s.append(cur_s)
                    acc_e.append(cur_e)
                if k >= limit or not len(cur_s):
                    break
                cur_s, cur_e = self._dedup(*self._step(node.item, cur_s, cur_e, within_s))
                k += 1
            if not acc_s:
                return s[:0], e[:0]
            return self._dedup(np.concatenate(acc_s), np.concatenate(acc_e))
        raise TypeError(node)

    def run(self, q: Query, start_positions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        s = start_positions.astype(np.int64)
        s, e = self._step(q.root, s, s.copy(), q.within_s)
        keep = e > s
        s, e = s[keep], e[keep]
        if not len(s):
            return s, e
        order = np.lexsort((e, s))
        s, e = s[order], e[order]
        last = np.r_[s[1:] != s[:-1], True]  # longest match per start
        return s[last], e[last]
