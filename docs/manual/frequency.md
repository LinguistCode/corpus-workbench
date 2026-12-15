# Frequency

## What it does

**Frequency** breaks down the hits of the current query:

- **by a document attribute** (*Text types*): the frequency in each category (each president,
  genre, decade…), with a goodness-of-fit test of the differences;
- **by document**: the documents with the most hits;
- **by node** (*word forms*, *lemmas*, *tags*, *POS*, *word forms (case)*): which forms, lemmas or
  tags the query matched, with their dispersion.

It also gives, for the query as a whole, its dispersion over documents (range, DP) and its average
reduced frequency (ARF).

## When to use it

- To see how a word or construction is distributed across text types, before testing the
  differences properly in [Compare groups](compare-groups.md).
- To check what a broad query found: `[lemma="fear.*"]` by *lemmas* lists *fear*, *fearful*,
  *fearless*…; `[pos="ADJ"] [lemma="freedom"]` by *word forms* lists the adjectives.
- To find the documents that use a word most, and see whether a few of them account for most of
  the hits.

## Step by step

1. Run a search (in the concordance, or in the query bar at the top of the page).
2. In **Frequency of**, choose an attribute, *documents*, or a node attribute. The concordance's
   **Frequency** menu does the same.
3. Click **Go**. Click a column header to sort; **P** opens the concordance of a row.

![Frequency of freedom by president](../../app/static/manual/img/frequency.webp)

## Options

| Option | Values |
|---|---|
| **Frequency of › Text types** | each category or numeric attribute of the corpus, or *documents* (dates by day or month are not offered: use *Over time*) |
| **Frequency of › Node** | word forms (lower case), lemmas, tags, POS, word forms (case-sensitive) |
| Top bar: **Subcorpus**, **per …**, **counted on** | the part of the corpus and the size $N$ ([Settings](settings.md)) |

**Compare groups** sends the same query and grouping to [Compare groups](compare-groups.md);
**CSV** downloads the table.

## Reading the results

The line above the cards gives the number of hits, the relative frequency and the size of the
(sub)corpus searched.

**Cards** (query as a whole):

| Card | Meaning |
|---|---|
| **Range (documents)** | number of documents with at least one hit / number of documents searched |
| **DP / DPnorm** | Gries's deviation of proportions over documents: 0 = hits spread exactly in proportion to document sizes, close to 1 = all in one small part of the corpus (see [below](#dispersion)) |
| **ARF** | average reduced frequency: the frequency discounted for clustering, and its percentage of $f$ |
| **χ²**, **G** | goodness-of-fit tests of the distribution over the categories (by attribute only) |
| **Cohen's w** | effect size of that difference: 0.1 small, 0.3 medium, 0.5 large ([Cohen 1988](references.md#cohen1988)) |
| **Warning** | shown when an expected frequency is below 5 |

**Table by attribute.** For each value: the hits (**Frequency**), the relative frequency in that
category (with a bar), the size of the category, the documents with hits out of the documents of
the category, the **Expected** frequency if the query were spread in proportion to the sizes of
the categories, and the **Std. residual** (Pearson residual). Residuals beyond ±1.96 are coloured:
green above, red below expectation. Documents without a value form the category *(none)*.

**Table by document.** The documents with at least one hit, most hits first (up to 1,000), with
their first attributes, hits, relative frequency and size.

**Table by node.** Each form (or lemma, tag, POS) of the matches, its frequency, its share of the
hits, its ARF and ARF / f (100% = evenly spread, low = bursty). For queries of several tokens, each
row is a sequence (*freedom and democracy*).

## Statistics

### Goodness of fit

With $k$ categories of sizes $s_i$ (in the counting unit of the top bar) and $o_i$ hits each, the
expected frequencies under the hypothesis that the query is spread in proportion to the sizes are

$$e_i = n\,\frac{s_i}{\sum_j s_j}, \qquad n = \sum_i o_i$$

and

$$\chi^2 = \sum_i \frac{(o_i - e_i)^2}{e_i}, \qquad G = 2\sum_i o_i \ln\frac{o_i}{e_i}, \qquad w = \sqrt{\chi^2/n}$$

with $k-1$ degrees of freedom ([Pearson 1900](references.md#pearson1900);
[Agresti 2013](references.md#agresti2013); [Cohen 1988](references.md#cohen1988)). The Pearson
residual of a category is $(o_i - e_i)/\sqrt{e_i}$. Categories of size 0 are left out.

> [!WARNING]
> These tests treat every token as an independent observation. Occurrences of a word cluster in
> documents (a speech about freedom uses *freedom* many times), so the tests are far too liberal:
> with large corpora almost every difference is "significant". Use them to describe, and test
> differences between groups of documents in [Compare groups](compare-groups.md), whose text-level
> tests take the documents as observations ([Lijffijt et al. 2016](references.md#lijffijt2016)).

### Dispersion

Over the $p$ documents searched, with $v_i$ hits in document $i$, $f = \sum_i v_i$, and $s_i$ the
share of document $i$ in the size of the documents searched
([Gries 2008](references.md#gries2008); [Lijffijt & Gries 2012](references.md#lijffijt2012)):

$$DP = \frac{1}{2}\sum_{i=1}^{p}\left|\frac{v_i}{f} - s_i\right|, \qquad DP_{\text{norm}} = \frac{DP}{1 - \min_i s_i}$$

**Range** is the number of documents with $v_i > 0$.

### Average reduced frequency

The documents searched are read as one continuous text of $N$ positions (in the counting unit). For
an item with $f$ occurrences at positions $p_1 < \dots < p_f$, let $v = N/f$ and $d_i$ the distance
from occurrence $i$ to the previous one, the first wrapping round from the end
($d_1 = p_1 + N - p_f$). Then ([Savický & Hlaváčová 2002](references.md#savicky2002))

$$\text{ARF} = \frac{1}{v}\sum_{i=1}^{f}\min(d_i, v)$$

ARF equals $f$ when the occurrences are evenly spaced, and approaches 1 when they all occur
together. It is the frequency measure that Sketch Engine shows as ARF.

## Limits and pitfalls

- χ² and G are descriptive here (see the warning above).
- **ARF depends on the order of the documents**, since they are concatenated: here, the order of
  the index (folders and file names in alphabetical order).
- DP depends on the number and size of the parts: compare DP values only between corpora divided
  in comparable ways.
- An expected frequency below 5 makes the χ² approximation unreliable (the card warns).
