# Introduction

Lexidion Lab is a desktop application for the analysis of annotated text corpora. It is
written for linguists: you search a corpus, read the results in context, count, compare and test,
and every statistic is documented with its formula and its source. You need no programming and no
command line. Versions up to 1.3.1 were called *Corpus Workbench*.

This manual explains every tool of the application: what it does, when to use it, how to use it
step by step, what each option changes, how to read the results, the statistics behind them, and
their limits. It is the same text in the application (**Help**, at the top right) and in the PDF version.

Lexidion Lab was conceived by **Aurélien Amet**, who also supervised the project: the choice of
its tools, the statistical methods and their documentation.

## What the application does

- **Corpora.** It annotates your own texts (one plain-text file per document) with tokens, lemmas,
  part-of-speech tags and sentence boundaries, with spaCy (English, French) or with unitok and
  TreeTagger following Sketch Engine's conventions. It also imports corpora exported from Sketch
  Engine, with their own tokens, tags and lemmas. Documents carry metadata (author, date, genre…),
  which you can use to define subcorpora and groups.
- **Searching.** Simple queries and the Corpus Query Language (CQL), with concordances in KWIC or
  sentence view, sorting, filtering, random samples and export.
- **Counting and comparing.** Frequency distributions, collocations, keywords, comparisons of groups
  of documents, change over time, lexical diversity, word lists and emotion lexicons, a
  distributional thesaurus, grammatical patterns, the coding of concordance lines, and the
  detection of duplicate documents.

Everything runs on your computer: your texts are never sent anywhere.

## How this manual is organised

- **Getting started**: [installation](installation.md), a [guided tour](tour.md) with the demo
  corpus, [creating corpora](corpora.md), [document metadata](metadata.md),
  [subcorpora](subcorpora.md) and the [settings](settings.md) that apply to every analysis.
- **Searching**: the [query types](queries.md), the [Corpus Query Language](cql.md) and the
  [concordance](concordance.md).
- **Analysis tools**: one chapter per tool, from [Frequency](frequency.md) to
  [Duplicates](duplicates.md). Each chapter follows the same plan: *What it does*, *When to use
  it*, *Step by step*, *Options*, *Reading the results*, *Statistics*, *Limits and pitfalls*.
- **Reference**: all the [formulas](statistics.md) in one place, [exporting](exporting.md),
  [troubleshooting](troubleshooting.md), a [glossary](glossary.md), the
  [bibliography](references.md), and an [appendix](advanced.md) on the command line and on
  running the application on a server.

## Conventions

- Names of pages, buttons and options are in **bold** (**Collocations**, **Go**); menus are written
  with › (**Settings › Save settings**).
- Queries and values to type are in `code`.
- Examples come from the demo corpus that is installed with the application: 83 speeches by
  George W. Bush and Barack Obama (see [the tour](tour.md)).
- Formulas use $N$ for a corpus size, $f$ for a frequency and $\ln$ for the natural logarithm;
  $\log_2$ and $\log_{10}$ are written out. References follow the Unified Style Sheet for
  Linguistics; in-text citations link to the [bibliography](references.md).

> [!NOTE]
> A relative frequency is shown *per million* words by default. You can switch to per 100,000 or
> per 10,000 in the top bar ([Settings](settings.md#relative-frequencies)); this manual writes
> "per million" for short.
