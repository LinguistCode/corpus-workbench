# The Corpus Query Language

The Corpus Query Language (CQL) describes sequences of tokens by their attributes. The application
implements the core of the CQL of Sketch Engine ([Kilgarriff et al. 2014](references.md#kilgarriff2014))
and of the IMS Open Corpus Workbench, including labels and global conditions. This chapter starts
with a tutorial and ends with a [cheat sheet](#cheat-sheet).

Choose **CQL** in **Concordance › Advanced**, or type a query starting with `[` in any query field.

## Tokens

A token is described between square brackets by an attribute, an operator and a value in double
quotes:

```
[lemma="fear"]
```

finds every token whose lemma is *fear*. The attributes are `word`, `lc`, `lemma`, `tag` and `pos`, and `sem` in corpora with semantic
tags ([Query types](queries.md#token-attributes)).

**The value is a regular expression that must match the whole value of the attribute**:
`[lemma="fear"]` does not find *fearful*; `[lemma="fear.*"]` does. Useful regular-expression
operators:

| Expression | Matches | Example |
|---|---|---|
| `.` | any character | `[lc="wom.n"]`: *woman, women* |
| `.*` | any sequence of characters, including none | `[lc="terror.*"]`: *terror, terrorism, terrorist…* |
| `x?` | an optional *x* | `[lc="colou?r"]`: *color, colour* |
| `a\|b` | *a* or *b* | `[lemma="fear\|terror\|dread"]` |
| `(…)` | a group | `[lc="(un)?happy"]` |
| `[abc]`, `[^abc]` | one of these characters, any character but these | `[lc="[a-z]+"]`: lower-case letters only |
| `\.` | a literal dot (and so on for `\?`, `\*`, `\+`, `\(`…) | `[word="U\.S\."]` |

Other operators:

| Operator | Meaning | Example |
|---|---|---|
| `=` | matches the regular expression | `[tag="N.*"]` |
| `!=` | does not match | `[lemma!="be"]` |
| `==` | is exactly equal (no regular expression) | `[lc=="u.s."]`, `[lemma=="de+le"]` |
| `!==` | is not exactly equal | `[lc!=="."]` |
| `%c` after the value | ignore case | `[word="america"%c]` |

Conditions combine inside the brackets with `&` (and), `|` (or), `!` (not) and parentheses:

```
[lemma="fear" & pos="NOUN"]
[pos="NOUN" & !(lemma="time|year|day")]
```

`[]` is any token. A bare string in double quotes tests the **default attribute** (`word` unless
you choose another under **Default attribute**): `"fear"` = `[word="fear"]`, so it is
case-sensitive; `"fear"%c` is not.

## Sequences

Tokens written one after the other must follow each other in the text:

```
[lemma="be"] [lc="afraid"] [lc="of"]
```

Repetition operators apply to the token (or group) before them:

| Operator | Meaning | Example |
|---|---|---|
| `?` | 0 or 1 | `[lc="the"] [pos="ADJ"]? [lemma="threat"]` |
| `*` | 0 or more | `[pos="ADJ"]* [lemma="threat"]` |
| `+` | 1 or more | `[pos="ADJ"]+ [lemma="threat"]` |
| `{n}` | exactly *n* | `[pos="ADJ"]{2} [pos="NOUN"]` |
| `{n,m}` | from *n* to *m* | `[lemma="fear"] []{0,3} [pos="NOUN"]` |
| `{n,}`, `{,m}` | at least *n*, at most *m* | `[]{,2}` |

A gap such as `[]{0,3}` allows up to three tokens of any kind in between. Parentheses group a
sequence, and `|` gives alternative sequences:

```
([lc="fear"] | [lc="terror"]) [lc="of"]
[lemma="afraid"] ([lc="of"] | [lc="that"] | [lc="to"] [pos="VERB"])
```

## Structures

`within s` keeps only the matches that do not cross a sentence boundary:

```
[lemma="fear"] []{0,10} [lemma="death"] within s
```

### Metadata

`within <doc …/>` restricts the search to the documents whose attributes match (each value is a
regular expression on the whole value):

```
[lemma="freedom"] within <doc president="Obama"/>
[lemma="freedom"] within <doc year="200[1-4]"/>
[lemma="freedom"] within <doc date="2003-0[1-6].*"/>
```

The attribute names are those of your corpus (see [Corpus info](metadata.md#corpus-info)). Several
attributes in one `<doc …/>` must all match. Both clauses can be combined:
`… within s within <doc president="Bush"/>`.

## Labels and global conditions

A **label** (a number or a name followed by `:`) on a token stores the position of the token it
matched. After the query, `&` introduces **global conditions** that compare labelled tokens (CQP
also writes `::` instead of `&`):

```
1:[tag="N.*"] []{0,3} 2:[tag="V.*"] & 1.lemma = 2.lemma
```

finds a noun followed within three tokens by a verb with the same lemma (*a fear … they fear*).

| Condition | Meaning |
|---|---|
| `1.lemma = 2.lemma`, `1.tag != 2.tag` | the two values are equal / different (plain string comparison, no regular expression) |
| `2.lemma = "be\|have"` | label against a regular expression; `==` and `!==` compare literally; `%c` allowed |
| `f(1.lemma) > 10000` | the corpus frequency of the label's value; operators `<`, `<=`, `>`, `>=`, `=`, `!=` |
| `distance(1, 2) <= 3` | signed distance, position of 2 minus position of 1 (also `dist`) |
| `distabs(1, 2) <= 3` | absolute distance |
| `a` | true when label *a* is defined |
| `&`, `\|`, `!`, `->`, `( )` | and, or, not, implies, grouping; `&` binds tighter than `\|` |

`match` and `matchend` are labels for the first and the last token of the match. Inside a token,
a label can be referred to: `a:[tag="JJ.*"] [tag=a.tag]` finds two adjectives in a row with the
same tag (*JJ JJ*, *JJR JJR*…). `_` is the current token (`[_.pos="NOUN"]`).

A `within` clause can go inside parentheses before the conditions:

```
(1:[] 2:[] within s) & 1.tag = 2.tag & 1.lc != 2.lc
```

**How conditions are evaluated.** Global conditions are checked before the longest match is chosen
for each start position, so a shorter match that satisfies them is kept. A label on a repeated
token holds the position of the last token it matched. A label on an optional token
(`1:[pos="ADJ"]?`) can be undefined: any comparison involving an undefined label is false (CQP raises
an error instead); test whether it is defined with `1 -> 1.lemma = "big"`.

## How matching works

- **Matches never cross document boundaries.**
- **One match per start position, the longest.** For `[pos="NOUN"]+` on *fishing vessel crew*, the
  match starting at *fishing* is the three nouns. A match also starts at *vessel* (*vessel crew*)
  and at *crew*, so matches of variable length can overlap; each is one hit.
- **`*` and `+` stop after 25 tokens.** Use `{n,m}` for longer stretches.
- **Regular expressions** are those of Python's `re` module, which for corpus queries behave like
  those of Sketch Engine (PCRE). The whole value must match.
- **Speed.** The application tries only the start positions that are compatible with the most
  selective token of the query (for example `"terrorism"` in `[]{3,10} "terrorism"`), and, with the
  [fast search index](corpora.md#fast-search), reads the positions of that token from disk. Queries
  whose every token is optional or very frequent (`[]{3,10}` alone) try every position and are
  slow on large corpora. None of this changes the results.

**Not supported:** `meet` and `union`, `containing`, and structures other than `s` and `doc` (for
example `<p>`).

## Examples

| Query | Finds |
|---|---|
| `[lemma="afraid"] [lc="of"] [pos="NOUN\|PRON\|DET"]` | *afraid of* + a noun phrase start |
| `[lemma="fear"] [lc="that"]` | *fear that* (verb or noun) |
| `[lemma="fear" & pos="NOUN"] [lc="of"] [tag="VBG"]` | the noun *fear* + *of* + an *-ing* form (English Penn tags) |
| `[pos="ADJ"] [lemma="freedom"]` | an adjective before *freedom* |
| `[lemma="make"] []{0,2} [lemma="decision"] within s` | *make a decision, made the right decision* |
| `[lc="the\|a\|an"] [pos="ADJ"]* [lemma="threat\|danger\|risk"]` | noun phrases with these nouns |
| `[lemma="freedom"] within <doc president="Obama"/>` | *freedom* in Obama's speeches |
| `1:[pos="ADJ"] [lc="and"] 2:[pos="ADJ"] & 1.lemma != 2.lemma` | binomials of two different adjectives |

## Errors

A syntax error stops the search and is shown in red at the top of the page with its position (for
example *Expected ']' but found 'end of query' at position 14*). Common causes: a missing closing
`"` or `]`; a value without quotes (`[lemma=fear]` is read as a comparison with an attribute
called *fear*, hence *Unknown attribute 'fear'*); a misspelt attribute; an invalid regular
expression (*Invalid regular expression '(a': missing )*).

## Cheat sheet

| Query | Meaning |
|---|---|
| `"fear"` | bare string: regular expression on the default attribute |
| `[lemma="fear"]` | attribute = regular expression (the whole value must match) |
| `[lc="terror(ism\|ist)?"]` | alternatives inside a regular expression |
| `"Fear"%c` | `%c`: ignore case |
| `[lemma="fear" & tag="N.*"]` | and; also `\|`, `!`, parentheses |
| `[lemma!="the"]` | does not match |
| `[lc=="u.s."]` | literal comparison, no regular expression |
| `[]` | any token |
| `X? X* X+ X{2} X{1,3}` | repetition of a token or (group) |
| `[lemma="be"] [lc="afraid"]` | sequence |
| `([lc="fear"] \| [lc="terror"]) [lc="of"]` | alternative sequences |
| `[lemma="fear"] []{0,3} [pos="NOUN"]` | gap of 0–3 tokens |
| `… within s` | no crossing of sentence boundaries |
| `… within <doc author="Hugo\|Sand" year="18[56]."/>` | restrict by metadata (regular expressions) |
| `1:[tag="N.*"] []{0,3} 2:[tag="V.*"] & 1.lemma=2.lemma` | labels and a global condition (`::` also works) |
| `(1:[] 2:[] within s) & 1.tag=2.tag & 2.lemma="be"` | label vs label, label vs regular expression |
| `1:[] 2:[] & f(1.lemma)>10000 & f(2.lemma)<50` | corpus frequency of a label's value |
| `1:[] []* 2:[] & distabs(1,2)<=3` | distance between labels (`distance` is signed) |
| `a:[pos="ADJ"] [pos=a.pos]{2}` | label reference inside a token |
