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

Labels and global conditions (Sketch Engine >= manatee 2.32; CWB CQP 4.1):

  1:[tag="N.*"] adj:"big"     a label (digits or a name) on a token pattern
                              stores the position of the token it matched
  ... & 1.lemma = 2.lemma     global condition, after the query (Sketch Engine)
  ... :: a.lemma = b.lemma    same, CQP spelling
  (A within <s/>) & ...       a within clause may sit in the parenthesised query
  1.tag = 2.tag   1.lc != 2.lc       label vs label: string (in)equality, no regex
  1.lemma = "be|have"         label vs string: regex (== / !== literal), %c allowed
  f(1.lemma) > 10000          corpus frequency of the value; < <= > >= = !=
  distance(1, 2) <= 3         signed distance 2 - 1 (also dist); distabs = |2 - 1|
  & | ! -> ( )                boolean operators; & binds tighter than |; -> implies
  a                           a bare label is true when the label is defined
  match, matchend             first and last token of the match, usable as labels
  [pos = a.pos]               label references inside a token pattern (CQP);
  [_.pos = "NN"]              _ is the current token; f(lemma) < 10 also works

A label on an optional pattern can be undefined; any comparison involving an
undefined label is false (CQP raises an error instead: test definedness with
`a -> ...`). A label on a repeated pattern holds the last token it matched.
Global conditions are applied before the longest match per start is chosen,
so a shorter match that satisfies them is kept.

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
  | (?P<lref>(?:\d+|[A-Za-z_][A-Za-z0-9_]*)\.[A-Za-z_][A-Za-z0-9_]*(?![A-Za-z0-9_.-]))
  | (?P<op>!==|==|!=|::|->|<=|>=|[\[\](){},|&!=?*+<>/:])
  | (?P<num>-?\d+)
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
class LabelRef:      # label.attr operand; label None = current token (_)
    label: str | None
    attr: str


@dataclass
class Str:           # string operand: regex (= !=) or literal (== !==)
    value: str
    icase: bool = False


@dataclass
class Num:
    value: int


@dataclass
class Freq:          # f(label.attr): corpus frequency of the value
    ref: LabelRef


@dataclass
class Dist:          # distance(a, b) = b - a; distabs = |b - a|
    a: str
    b: str
    absolute: bool = False


@dataclass
class Cmp:           # general comparison (label references, f(), distance())
    left: object
    op: str          # = != == !== < <= > >=
    right: object


@dataclass
class Defined:       # bare label: true when the label is set
    label: str


@dataclass
class Implies:
    a: object
    b: object


@dataclass
class TokenNode:
    expr: object
    label: int | None = None   # column of the label set by this token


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
    labels: list = field(default_factory=list)       # label names, by column
    condition: object = None                         # global condition


# --------------------------------------------------------------------------- parser
class Parser:
    SPECIAL = ("match", "matchend")

    def __init__(self, q: str, attrs: set[str], default_attr: str):
        self.toks = lex(q)
        self.i = 0
        self.attrs = attrs
        self.default_attr = default_attr
        self.q = Query(None)
        self.label_col: dict[str, int] = {}
        self.refs: list[tuple[str, Tok]] = []   # label references, checked at the end
        self.depth = 0                            # parenthesis depth (sequence level)
        self.within_group = None                  # group holding a within clause
        self.cur_label: str | None = None         # label of the token being parsed

    @property
    def cur(self) -> Tok:
        return self.toks[self.i]

    def peek(self, k=1) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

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

    def is_op(self, *values) -> bool:
        return self.cur.kind == "op" and self.cur.value in values

    def parse(self) -> Query:
        if self.cur.kind == "eof":
            raise CQLError("Empty query")
        q = self.q
        q.root = self.alt()
        if self.within_group is not None and q.root is not self.within_group:
            raise CQLError("A within clause inside parentheses must apply to the whole query: "
                           "(A within s) & …")
        while self.cur.kind == "ident" and self.cur.value == "within":
            self.take()
            self.within(q)
        if self.accept("op", "&") or self.accept("op", "::"):
            q.condition = self.g_implies()
            while self.cur.kind == "ident" and self.cur.value == "within":
                self.take()
                self.within(q)
        if self.cur.kind != "eof":
            raise CQLError(f"Unexpected {self.cur.value!r} at position {self.cur.pos + 1}")
        for name, t in self.refs:
            if name not in self.label_col and name not in self.SPECIAL:
                raise CQLError(f"Label {name!r} at position {t.pos + 1} is not set anywhere in the query")
        q.labels = list(self.label_col)
        return q

    def within(self, q: Query):
        if self.accept("op", "<"):
            name = self.take("ident").value
            if name == "s":
                q.within_s = True
            elif name in ("doc", "text"):
                while self.cur.kind in ("ident", "lref"):
                    attr = self.take().value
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
    def at_label(self) -> bool:
        return (self.cur.kind == "ident" or self.cur.kind == "num" and self.cur.value.isdigit()) and self.peek().kind == "op" and self.peek().value == ":"

    def alt(self):
        branches = [self.seq()]
        while self.accept("op", "|"):
            branches.append(self.seq())
        return branches[0] if len(branches) == 1 else AltNode(branches)

    def seq(self):
        items = []
        while self.cur.kind == "str" or self.is_op("[", "(") or self.at_label():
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
                if mn < 0 or (mx is not None and mx < mn):
                    raise CQLError(f"Bad repetition {{{mn},{mx}}}")
                item = RepNode(item, mn, mx)
            else:
                return item

    def atom(self):
        label = None
        if self.at_label():
            t = self.take()
            self.take("op", ":")
            label = t.value
            if label in self.SPECIAL or label == "_":
                raise CQLError(f"{label!r} is reserved and cannot be used as a label")
            if not (self.cur.kind == "str" or self.is_op("[")):
                raise CQLError(f"A label must be followed by a token pattern [...] or \"...\" "
                               f"(position {self.cur.pos + 1})")
            col = self.label_col.setdefault(label, len(self.label_col))
        if self.accept("op", "("):
            self.depth += 1
            node = self.alt()
            if self.cur.kind == "ident" and self.cur.value == "within":
                if self.depth != 1 or self.within_group is not None:
                    raise CQLError(f"Unexpected 'within' at position {self.cur.pos + 1}")
                while self.cur.kind == "ident" and self.cur.value == "within":
                    self.take()
                    self.within(self.q)
                self.take("op", ")")
                self.depth -= 1
                self.within_group = node
                return node
            self.take("op", ")")
            self.depth -= 1
            return node
        self.cur_label = label
        try:
            if self.cur.kind == "str":
                val = self.take().value
                icase = self.flags()
                expr = Leaf(self.default_attr, "=", val, icase)
            else:
                self.take("op", "[")
                if self.accept("op", "]"):
                    expr = AnyTok()
                else:
                    expr = self.or_expr()
                    self.take("op", "]")
        finally:
            self.cur_label = None
        return TokenNode(expr, None if label is None else col)

    def flags(self) -> bool:
        icase = False
        while self.cur.kind == "flag":
            f = self.take().value
            if "c" in f:
                icase = True
        return icase

    # operands shared by token constraints and global conditions
    def check_attr(self, attr: str, t: Tok):
        if attr not in self.attrs:
            raise CQLError(f"Unknown attribute {attr!r} at position {t.pos + 1}; "
                           f"available: {', '.join(sorted(self.attrs))}")

    def ref(self, label: str, t: Tok, in_token: bool) -> str | None:
        """Validate a label name; return None for the current token."""
        if label == "_":
            if not in_token:
                raise CQLError(f"'_' (this token) is only allowed inside [...] (position {t.pos + 1})")
            return None
        if in_token and label == self.cur_label:
            raise CQLError(f"A token cannot refer to its own label {label!r}; use _ (position {t.pos + 1})")
        if in_token and label in self.SPECIAL:
            raise CQLError(f"{label!r} can only be used in a global condition (position {t.pos + 1})")
        self.refs.append((label, t))
        return label

    def lref(self, in_token: bool) -> LabelRef:
        t = self.take("lref")
        label, attr = t.value.split(".", 1)
        self.check_attr(attr, t)
        return LabelRef(self.ref(label, t, in_token), attr)

    def label_name(self, in_token: bool) -> str | None:
        t = self.cur
        if t.kind not in ("num", "ident") or t.value.startswith("-"):
            raise CQLError(f"Expected a label but found {t.value or 'end of query'!r} at position {t.pos + 1}")
        self.take()
        return self.ref(t.value, t, in_token)

    def func(self, in_token: bool):
        """f(...), distance(...), dist(...), distabs(...); the name is the current token."""
        name = self.take("ident").value
        self.take("op", "(")
        if name == "f":
            if self.cur.kind == "ident" and in_token:          # f(lemma): current token
                t = self.take()
                self.check_attr(t.value, t)
                r = LabelRef(None, t.value)
            else:
                r = self.lref(in_token)
            self.take("op", ")")
            return Freq(r)
        a = self.label_name(in_token)
        self.take("op", ",")
        b = self.label_name(in_token)
        self.take("op", ")")
        if None in (a, b):
            raise CQLError(f"{name}() needs two labels")
        return Dist(a, b, name == "distabs")

    def at_func(self) -> bool:
        return (self.cur.kind == "ident" and self.cur.value in ("f", "distance", "dist", "distabs")
                and self.peek().kind == "op" and self.peek().value == "(")

    def operand(self, in_token: bool):
        if self.cur.kind == "str":
            v = self.take().value
            return Str(v, self.flags())
        if self.cur.kind == "num":
            return Num(int(self.take().value))
        if self.cur.kind == "lref":
            return self.lref(in_token)
        if self.at_func():
            return self.func(in_token)
        if in_token and self.cur.kind == "ident":
            t = self.take()
            self.check_attr(t.value, t)
            return LabelRef(None, t.value)
        got = self.cur.value or "end of query"
        raise CQLError(f"Expected a value but found {got!r} at position {self.cur.pos + 1}")

    def comparison(self, in_token: bool):
        start = self.cur
        left = self.operand(in_token)
        if not self.is_op("=", "!=", "==", "!==", "<", "<=", ">", ">="):
            raise CQLError(f"Expected a comparison operator at position {self.cur.pos + 1}")
        op = self.take().value
        right = self.operand(in_token)
        if isinstance(left, (Str, Num)) and not isinstance(right, (Str, Num)):
            left, right = right, left
            op = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}.get(op, op)
        numeric = (Freq, Dist, Num)
        if isinstance(left, numeric) or isinstance(right, numeric):
            if isinstance(left, Num):
                raise CQLError(f"Comparison of two constants (position {start.pos + 1})")
            if not (isinstance(left, numeric) and isinstance(right, numeric)):
                raise CQLError(f"f(), distance() and numbers compare only with numbers (position {start.pos + 1})")
            if op in ("==", "!=="):
                op = op[:-1] if op == "!==" else "="
        else:
            if op in ("<", "<=", ">", ">="):
                raise CQLError(f"{op} compares numbers only (position {start.pos + 1})")
            if not isinstance(left, LabelRef):
                raise CQLError(f"A comparison needs an attribute on one side (position {start.pos + 1})")
            if isinstance(right, Str) and left.label is None:   # fast path: [attr = "regex"]
                return Leaf(left.attr, op, right.value, right.icase)
        return Cmp(left, op, right)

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
        if self.cur.kind == "ident" and not self.at_func():
            # plain attribute test, with the historical error messages
            t = self.cur
            if t.value not in self.attrs:
                raise CQLError(f"Unknown attribute {t.value!r}; available: {', '.join(sorted(self.attrs))}")
            if not self.peek().kind == "op" or self.peek().value not in ("=", "!=", "==", "!=="):
                raise CQLError(f"Expected = or != after {t.value} at position {self.peek().pos + 1}")
        return self.comparison(in_token=True)

    # global conditions: -> lowest, then |, then &, then !
    def g_implies(self):
        a = self.g_or()
        if self.accept("op", "->"):
            return Implies(a, self.g_implies())
        return a

    def g_or(self):
        e = self.g_and()
        while self.accept("op", "|"):
            e = Or(e, self.g_and())
        return e

    def g_and(self):
        e = self.g_not()
        while self.accept("op", "&"):
            e = And(e, self.g_not())
        return e

    def g_not(self):
        if self.accept("op", "!"):
            return Not(self.g_not())
        if self.accept("op", "("):
            e = self.g_implies()
            self.take("op", ")")
            return e
        if self.cur.kind in ("num", "ident") and not self.at_func() and not (
                self.peek().kind == "op" and self.peek().value in ("=", "!=", "==", "!==", "<", "<=", ">", ">=")):
            return Defined(self.label_name(in_token=False))
        return self.comparison(in_token=False)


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
        self._freqs: dict = {}   # attr -> corpus frequency of each lexicon id, for f()
        self._xlats: dict = {}   # (src, dst) attr -> lexicon id translation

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

    # ------------------------------------------------------------ expressions
    def eval_expr(self, e, pos: np.ndarray) -> np.ndarray:
        """Evaluate a token expression at positions `pos` (no labels set)."""
        return self._eval(e, _Ctx(pos, np.empty((len(pos), 0), np.int32), {}))

    def _eval(self, e, x: "_Ctx") -> np.ndarray:
        if isinstance(e, Leaf):
            return self._table(e.attr, e.op, e.value, e.icase)[self.c.attr(e.attr)[x.pos]]
        if isinstance(e, AnyTok):
            return np.ones(x.n, bool)
        if isinstance(e, Not):
            return ~self._eval(e.e, x)
        if isinstance(e, And):
            m = self._eval(e.a, x)
            if m.any():
                m[m] = self._eval(e.b, x.sub(m))
            return m
        if isinstance(e, Or):
            return self._eval(e.a, x) | self._eval(e.b, x)
        if isinstance(e, Implies):
            m = self._eval(e.a, x)
            out = ~m
            if m.any():
                out[m] = self._eval(e.b, x.sub(m))
            return out
        if isinstance(e, Defined):
            return x.lpos(e.label) >= 0
        if isinstance(e, Cmp):
            return self._cmp(e, x)
        raise TypeError(e)

    def _values(self, r: LabelRef, x: "_Ctx"):
        """Lexicon ids of r at each row, and whether its label is defined."""
        p = x.lpos(r.label)
        ok = p >= 0
        return self.c.attr(r.attr)[np.where(ok, p, 0)], ok

    def _number(self, v, x: "_Ctx"):
        if isinstance(v, Num):
            return np.full(x.n, v.value, np.int64), np.ones(x.n, bool)
        if isinstance(v, Freq):
            ids, ok = self._values(v.ref, x)
            return self._freq(v.ref.attr)[ids], ok
        pa, pb = x.lpos(v.a), x.lpos(v.b)
        d = pb.astype(np.int64) - pa
        return (np.abs(d) if v.absolute else d), (pa >= 0) & (pb >= 0)

    def _cmp(self, e: Cmp, x: "_Ctx") -> np.ndarray:
        if isinstance(e.left, LabelRef):
            ids, ok = self._values(e.left, x)
            if isinstance(e.right, Str):
                hit = self._table(e.left.attr, e.op, e.right.value, e.right.icase)[ids]
            else:
                ids2, ok2 = self._values(e.right, x)
                if e.right.attr != e.left.attr:
                    ids2 = self._xlat(e.right.attr, e.left.attr)[ids2]
                hit = ids == ids2
                if e.op in ("!=", "!=="):
                    hit = ~hit
                ok &= ok2
            return hit & ok
        a, oka = self._number(e.left, x)
        b, okb = self._number(e.right, x)
        hit = {"=": np.equal, "!=": np.not_equal, "<": np.less, "<=": np.less_equal,
               ">": np.greater, ">=": np.greater_equal}[e.op](a, b)
        return hit & oka & okb

    def _freq(self, attr: str) -> np.ndarray:
        f = self._freqs.get(attr)
        if f is None:
            f = self._freqs[attr] = np.bincount(self.c.attr(attr), minlength=len(self.c.lexicon(attr)))
        return f

    def _xlat(self, src: str, dst: str) -> np.ndarray:
        """Maps lexicon ids of `src` to ids of the same string in `dst` (-1 if absent)."""
        t = self._xlats.get((src, dst))
        if t is None:
            idx = self.c.lex_index(dst)
            t = np.fromiter((idx.get(v, -1) for v in self.c.lexicon(src)), np.int64, len(self.c.lexicon(src)))
            self._xlats[(src, dst)] = t
        return t

    # ------------------------------------------------------------ sequences
    @staticmethod
    def _dedup(s: np.ndarray, e: np.ndarray, L: np.ndarray | None = None):
        if L is not None and L.shape[1]:
            if len(s) < 2:
                return s, e, L
            u = np.unique(np.column_stack([s, e, L.astype(np.int64)]), axis=0)
            return u[:, 0], u[:, 1], u[:, 2:].astype(np.int32)
        if len(s) >= 2:
            key = np.unique(s.astype(np.int64) << 32 | e.astype(np.int64))
            s, e = (key >> 32).astype(np.int64), (key & 0xFFFFFFFF).astype(np.int64)
        return (s, e) if L is None else (s, e, L[:len(s)])

    def _step(self, node, s, e, L, within_s, cols):
        c = self.c
        if isinstance(node, TokenNode):
            ok = e < c.N
            s, e, L = s[ok], e[ok], L[ok]
            m = self._eval(node.expr, _Ctx(e, L, cols))
            s, e, L = s[m], e[m], L[m]
            same = c.doc_id[e] == c.doc_id[s]
            if within_s:
                same &= c.sent[e] == c.sent[s]
            s, e, L = s[same], e[same], L[same]
            if node.label is not None:
                L[:, node.label] = e
            return s, e + 1, L
        if isinstance(node, SeqNode):
            for it in node.items:
                s, e, L = self._step(it, s, e, L, within_s, cols)
                if not len(s):
                    break
            return s, e, L
        if isinstance(node, AltNode):
            parts = [self._step(b, s, e, L, within_s, cols) for b in node.branches]
            return self._dedup(*(np.concatenate([p[i] for p in parts]) for i in range(3)))
        if isinstance(node, RepNode):
            acc = []
            cur = (s, e, L)
            k = 0
            limit = node.mx if node.mx is not None else max(node.mn, MAX_REPEAT)
            while True:
                if k >= node.mn:
                    acc.append(cur)
                if k >= limit or not len(cur[0]):
                    break
                cur = self._dedup(*self._step(node.item, *cur, within_s, cols))
                k += 1
            if not acc:
                return s[:0], e[:0], L[:0]
            return self._dedup(*(np.concatenate([p[i] for p in acc]) for i in range(3)))
        raise TypeError(node)

    def run(self, q: Query, start_positions: np.ndarray, return_labels: bool = False):
        """Matches as (starts, ends) with exclusive ends; with return_labels, also an
        (n, len(q.labels)) array of label positions (-1 = undefined)."""
        cols = {name: i for i, name in enumerate(q.labels)}
        s = start_positions.astype(np.int64)
        L = np.full((len(s), len(cols)), -1, np.int32)
        s, e, L = self._step(q.root, s, s.copy(), L, q.within_s, cols)
        keep = e > s
        s, e, L = s[keep], e[keep], L[keep]
        if q.condition is not None and len(s):
            m = self._eval(q.condition, _Ctx(None, L, cols, s, e))
            s, e, L = s[m], e[m], L[m]
        if len(s):
            keys = tuple(L[:, i] for i in reversed(range(L.shape[1]))) + (e, s)
            order = np.lexsort(keys)
            s, e, L = s[order], e[order], L[order]
            last = np.r_[s[1:] != s[:-1], True]  # longest match per start
            s, e, L = s[last], e[last], L[last]
        return (s, e, L) if return_labels else (s, e)


class _Ctx:
    """Rows being evaluated: current position, label positions, match bounds."""
    __slots__ = ("pos", "L", "cols", "s", "e", "n")

    def __init__(self, pos, L, cols, s=None, e=None):
        self.pos, self.L, self.cols, self.s, self.e = pos, L, cols, s, e
        self.n = len(L)

    def sub(self, m):
        f = lambda a: None if a is None else a[m]
        return _Ctx(f(self.pos), self.L[m], self.cols, f(self.s), f(self.e))

    def lpos(self, label):
        if label is None:
            return self.pos
        if label == "match":
            return self.s
        if label == "matchend":
            return self.e - 1
        return self.L[:, self.cols[label]]
