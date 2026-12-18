# Glossary

_Workflow test: this line is removed in the next commit._

## Attribute

A property recorded for every token (*word*, *lc*, *lemma*, *tag*, *pos*, and *sem* if present; see
[Token attributes](queries.md#token-attributes)) or for every document (*president*, *year*: its
metadata). Token attributes are searched with CQL; document attributes define subcorpora and groups.

## Collocate

A word that occurs near the node more often than its frequency alone predicts. See
[Collocations](collocations.md).

## Collocation parameters notation (CPN)

A short code for the settings of a collocation analysis (statistic, cut-off, span, minimum
frequencies, filters), proposed by [Brezina, McEnery & Wattam (2015)](references.md#brezina2015). See
[Collocations › Reporting the settings](collocations.md#reporting-the-settings-cpn).

## Concordance

The list of the hits of a query, each shown in its context (keyword in context, KWIC).

## CQL

Corpus Query Language: the query language of CQP and Sketch Engine, used by Lexidion Lab for every
search. See [The Corpus Query Language](cql.md).

## Correspondence analysis

A map of a table of counts (items × parts of the corpus) on which parts with similar distributions
of the items are close, and items lie towards the parts where they are over-represented. Its axes
are ranked by their share of the total inertia. See
[Correspondence analysis](correspondence-analysis.md).

## Counting unit

What the size $N$ of a corpus or document counts: all tokens, words (no punctuation), or letter-only
words. Chosen in the top bar (**counted on**); see [Settings](settings.md#counted-on).

## Dispersion

How evenly the occurrences of an item are spread over a corpus (range, DP, Juilland's D, ARF).
See [Frequency](frequency.md#dispersion). A *dispersion plot* shows where the occurrences fall in
the text ([Frequency › Reading the results](frequency.md#reading-the-results)).

## Document

The unit of text of a corpus: one text file, or one document structure of a vertical file. Documents
carry the metadata, and are the observations of the text-level tests.

## Effect size

A measure of the size of a difference or association (Log Ratio, Cohen's d, Cramér's V…), as opposed
to its statistical significance.

## Hit

One match of a query. A query of several tokens has one hit per matching sequence.

## Index

The searchable form of a corpus, built once from the texts: one column per token attribute, the
lexicons of their values, the documents' metadata, and optionally an inverted index (*Fast search*).

## Inertia

In correspondence analysis, the weighted sum of the squared χ² distances of the profiles to the
average profile, equal to χ² / n. Each axis shows a share of it (its eigenvalue). See
[Correspondence analysis › Statistics](correspondence-analysis.md#statistics).

## Keyword

An item significantly more (positive) or less (negative) frequent in a focus corpus than in a
reference corpus. See [Keywords](keywords.md).

## Lemma

The dictionary form of a word (*be* for *was*, *freedom* for *freedoms*), assigned by the annotation
pipeline.

## N-gram

A sequence of $n$ consecutive items (*the united states* is a trigram of word forms). A *skip-gram*
allows gaps between its items. See [Word list](word-list.md).

## Node

The word or phrase whose collocates are studied: the hits of the current query.

## Relative frequency

A frequency divided by the size of the corpus, multiplied by a base: per million, per 100,000 or per
10,000 tokens or words ([Settings](settings.md#relative-frequencies)).

## Semantic tag

The semantic field of a token in the USAS tagset ([Rayson et al. 2004](references.md#rayson2004)),
held by the attribute *sem*: `E5-` (Fear/shock), `G3` (Warfare)… See
[Semantic tags](corpora.md#semantic-tags-usas).

## Skip-gram

An n-gram whose items may be separated by a few tokens in total (*make … that*). See
[Word list › Skip-grams](word-list.md#skip-grams).

## Subcorpus

A named set of documents of a corpus, defined by their metadata (text types) or listed one by one.
See [Subcorpora](subcorpora.md).

## Tag

The part-of-speech tag of a token in the tagset of the annotation pipeline (Penn Treebank for spaCy,
TreeTagger or FreeLing tags for Sketch Engine corpora). *pos* holds the corresponding Universal POS.

## Token

The smallest unit of a corpus: a word, a number, a punctuation mark, or a clitic split off a word
(*n't*, *'s*), as delimited by the tokeniser. Every token has a position in the corpus and a value
for each token attribute.

## Type

A distinct value among tokens: in *the cat saw the dog*, 5 tokens and 4 word-form types. What counts
as the same type depends on the attribute (word forms, lowercased forms, lemmas).

## Unit of observation

What a text-level test counts as one independent observation: the document, or a larger unit
(a work, an author) when documents are nested. See
[Nested documents](metadata.md#nested-documents-and-the-unit-of-observation).
