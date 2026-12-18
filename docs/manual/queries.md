# Query types

Every search tool takes a query. The **Concordance** page has two forms: **Basic** (one field, a
simple query) and **Advanced** (six query types, a context filter and a subcorpus).

![The Advanced form with a CQL query](../../app/static/manual/img/concordance-form.webp)

## Token attributes

Each token has five attributes that queries can test, and a sixth, `sem`, in corpora with semantic tags:

| Attribute | Content | Example for *Feared* |
|---|---|---|
| `word` | the form as in the text | `Feared` |
| `lc` | the form in lower case | `feared` |
| `lemma` | the lemma | `fear` |
| `tag` | the fine-grained tag of the annotation: Penn Treebank for spaCy's English model, TreeTagger or FreeLing tags for Sketch Engine corpora, the Universal POS for spaCy's French model | `VBD` |
| `pos` | the Universal part of speech | `VERB` |
| `sem` | the USAS semantic tag, if the corpus has them ([Semantic tags](corpora.md#semantic-tags-usas)) | `E5-` (Fear/shock) |

The Universal parts of speech ([Petrov et al. 2012](references.md#petrov2012);
[de Marneffe et al. 2021](references.md#demarneffe2021)) are `ADJ`, `ADP`, `ADV`, `AUX`, `CCONJ`,
`DET`, `INTJ`, `NOUN`, `NUM`, `PART`, `PRON`, `PROPN`, `PUNCT`, `SCONJ`, `SYM`, `VERB` and `X`.
They are the same whatever the annotation, which makes them the safest choice for queries that
should work on several corpora.

## The six query types

| Type | What each word of the query matches | Query | Finds |
|---|---|---|---|
| **simple** | its form **or** its lemma, in any case; `*` = any characters, `?` = one character | `fear*` | *fear, fears, feared, fearful, fearless…* |
| **lemma** | a lemma (case-insensitive unless **match case**) | `be afraid` | *was afraid, are afraid…* |
| **phrase** | an exact word form, in sequence | `fear itself` | *fear itself* |
| **word** | an exact word form | `terror` | *terror* (not *terrors*) |
| **character** | a word form that contains the string | `fear` | *fear, fearful, fearless, fearmongering…* |
| **CQL** | the Corpus Query Language | `[lemma="fear"] [pos="ADP"]` | *fear of, fears about…* |

**match case** (lemma, phrase, word, character) makes the comparison case-sensitive: `word` +
**match case** + `Freedom` finds *Freedom* but not *freedom*.

The **simple** query is what the **Basic** form runs, and works as in Sketch Engine: *fear* finds
the word form *fear* and every form of the lemma *fear* (*fears, feared, fearing*), in any case. A
query of several words matches a sequence: `afraid of` finds *afraid of*, *Afraid of*.

> [!TIP]
> A query typed in the Basic field that starts with `[`, `(`, `<s`, `<doc`, `MU(` or a quoted string
> (`"fear"`) is run as CQL.

## How queries are translated

Every query type is translated into CQL, which the results page shows (chip **CQL** above the
concordance). Knowing the translation helps when a query finds more or less than expected:

| Type | Query | CQL |
|---|---|---|
| simple | `fear*` | `[lc="fear.*" \| lemma="fear.*"%c]` |
| simple, two words | `afraid of` | `[lc="afraid" \| lemma="afraid"%c] [lc="of" \| lemma="of"%c]` |
| lemma | `be afraid` | `[lemma="be"%c] [lemma="afraid"%c]` |
| phrase, word | `fear itself` | `[word="fear"%c] [word="itself"%c]` |
| character | `fear` | `[word=".*fear.*"%c]` |

Without **match case**, `%c` makes the comparison case-insensitive; with it, `%c` is left out (and
the simple query compares `word` instead of `lc`). Special characters of regular expressions typed
in these query types are escaped, so `U.S.` finds *U.S.* only.

## Which query type?

- To find a word in all its forms: **simple** (forms and lemmas) or **lemma** (lemmas only).
  The simple query also catches forms that the tagger lemmatised differently: *freedoms* is found
  even if its lemma were *freedoms*.
- To find an exact form or phrase: **phrase** or **word**.
- To find a part of a word (a suffix, a prefix): **character**, or a **simple** query with `*`.
- For anything that involves tags, parts of speech, gaps, alternatives or conditions between
  tokens: **CQL** (next chapter).

## Context filter and text types

The **Advanced** form has two more sections:

- **Context**: keep, or remove, the hits that have a given item within a window around them, for
  example lines containing the lemma *terror* within 5 tokens to the left or right. See
  [Concordance › Filter](concordance.md#filter).
- **Text types › Search in**: the subcorpus to search (the same as the top-bar selector).

Press **Search** (or **Ctrl + Enter** in the CQL field).
