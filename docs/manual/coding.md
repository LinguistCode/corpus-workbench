# Coding

## What it does

**Coding** turns concordance lines into data. It draws a reproducible random sample of the hits of
a query, lets you (and other coders) assign each line to categories on dimensions you define (the
sense of the word, the type of agent, the evaluation…), and analyses the codes: proportions with
confidence intervals, estimates for all the hits, cross-tabulations with document attributes or
with another dimension, trends over time, and agreement between coders.

## When to use it

Whenever a question cannot be answered by a query alone: which sense of *freedom* is meant, whether
a *that* after a noun introduces a complement or a relative clause, whether a shell noun's content
is spelled out. The usual workflow is to search, sample, code, then estimate and compare.

## Step by step

### Creating a project

1. Run a search in the [Concordance](concordance.md). The project uses this query, subcorpus and
   filter. (On the Patterns page, **Code** creates a project from a pattern's lines.)
2. Open **Coding** and click **New project**.
3. Fill in:

| Field | Meaning |
|---|---|
| **Name** | the project's name |
| **Lines to sample** | the sample size (default 300; 0 = every hit). If the concordance sample was set with Cochran's formula, its size is proposed and the parameters are recorded with the project |
| **Seed** | the seed of the random order; leave empty for a random seed, which is recorded. The same query, seed and size always give the same lines |
| **Max. lines per document** | at most this many lines from one document (0 = no limit) |
| **First coder** | the name of the first coder (default *A*) |

4. Define the **coding scheme**: one card per dimension (**+ dimension**), one category per line.
   Each line receives at most one category per dimension. To reuse a dimension saved earlier,
   choose it under **Saved dimensions** and click **Add** (see below).
5. Click **Create**.

**Scheme & sample** later lets you rename the project, rename, add or remove categories and
dimensions (renaming keeps the codes; removing a category removes its codes), **enlarge the
sample** (the lines already drawn stay, and new ones come from the same seeded order) and
**change the query** (below). The sample is the first $n$ hits of a seeded random permutation, the
same order as the concordance's random sample (see [Sample](concordance.md#sample)).

### Saved dimensions

**Save** on a dimension's card keeps the dimension and its categories for later, in the data
folder of the app, so that it can be added to any project, on any corpus, without typing it again:
choose it under **Saved dimensions**, below the cards, and click **Add** (it takes the place of an
empty card). Saving a dimension under a name already saved replaces it. **Delete saved** removes it
from the saved dimensions; projects that use it keep it.

### Changing the query

To code the lines of another query (to leave out false positives, add forms that were missed, or
search another subcorpus), run the new query in the [Concordance](concordance.md), with its
subcorpus and filter, then open **Scheme & sample** and click **Use the current Concordance
search**. Before anything changes, the app counts the lines that **stay** with their codes, the
lines that **leave** (and how many of them were coded) and the **new lines** drawn; **Lines in the
sample** sets the size of the new sample. **Save** applies the change; **Keep the current query**
cancels it.

The new sample is still a simple random sample of the new query's hits, drawn so as to keep as many
of the lines already drawn as that allows. The hits of the new query that were also hits of the old
one keep their place in the old random order (the order of a uniformly random permutation
restricted to a subset is a uniformly random order of that subset); the new hits are put in a
random order and interleaved with them at random places; both draws are seeded with the project's
seed and the number of the change. Every order of the new hits is then equally likely, so the first
$n$ hits are a simple random sample of them. In particular, when the new query only narrows the old
one, every line of the old sample that is still a hit stays, and new lines fill the sample up to
its size. This holds provided the new query is chosen for linguistic reasons, not to keep or drop
particular lines of the sample. The earlier queries are listed in the exports and on the project's
line (**query changed once**: hover it).

### Removing lines from the sample

**✕** next to a line's number (or the key **X**) removes the line from the sample, for instance a
false positive that the query cannot exclude; **Show** › *removed from the sample* lists the removed
lines, and **↺** (or **X**) puts one back. A removed line keeps its codes, but every count, progress
bar and analysis leaves it out. Since the hits of the query also include lines like the removed
ones, the Overview then gives no estimate for all the hits (see [Overview](#overview)); changing the
query to exclude them is the better choice when a query can.

### Coding

![Coding the lines of freedom (codes entered for illustration)](../../app/static/manual/img/coding.webp)

Each line shows its context, its document, and one cell per dimension with the category chosen
(*choose* when none is). Click a cell to open the list of its categories, then click one; or use
the keyboard:

| Key | Action |
|---|---|
| ↑ ↓ | previous / next line |
| ← → or Tab | previous / next dimension |
| 1–9 | choose the category with that number |
| Space | open the list of categories of the current cell (↑ ↓ to move, Enter to choose, Esc to close) |
| 0 | clear the code |
| N | add or edit a note on the line |
| X | remove the line from the sample, or put it back |
| Enter | open the wider context |

**Context** sets the number of tokens on each side of the node (5 to 40). As in the
[Concordance](concordance.md#reading-the-results), the columns can be resized by dragging the edge
of their header, and long contexts wrap over several lines with the node on the line where the
left context ends. **Shade alternate lines** puts a light background on every other line (the same
setting as in the Concordance's View menu).

With **Next line when done** checked, the cursor moves on once every dimension of a line is coded.
**Show** filters the lines: all, not fully coded, fully coded, with a note, removed from the
sample, a given category, or (with several coders) the disagreements with another coder, whose
choice is then shown under each cell. **Order** shows the lines in the order
of the sample (random) or of the corpus. The bar on the right shows progress.

### Several coders

Click **+ coder** to add a coder; the menu **Coder** chooses who is coding. Each coder's codes are
kept separately. To code on another computer, export the project with **Project** (a `.json` file),
send it, and have the second coder **Import** it, code, and export it again; importing it back merges
that coder's codes into the original project (same project and lines). A project file with a
coder of the same name replaces that coder's codes.

## Analyses

Open the **Analyse** tab, choose an **Analysis** and click **Go**.

### Overview

For each dimension: the number of lines and the percentage in each category, with a 95% Wilson
interval ([Wilson 1927](references.md#wilson1927)):

$$\frac{\hat p + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat p(1-\hat p)}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}, \qquad z = 1.96$$

where $n$ is the number of lines coded on that dimension. When the sample is a simple random sample
of the hits (no maximum per document, not every hit), the last column estimates the number of
hits in each category among all $H$ hits of the query: $\hat p H$, with the interval $[L H, U H]$
from the Wilson bounds. No finite-population correction is applied, so these intervals are
slightly conservative when the sample is a large share of the hits. When every hit is coded, the
counts are exact and no estimate is shown; with a maximum per document, the sample is not a simple
random sample of the hits and no estimate is given. When lines were removed from the sample by hand,
the counts and percentages describe the lines kept, and no estimate for all the hits is given
either: the hits also contain lines like the removed ones, in an unknown number.

### Category × document attribute, Category × category

![Cross-tabulation of the codes by president (codes entered for illustration)](../../app/static/manual/img/coding-analyse.webp)

A contingency table of the categories of one dimension against a document attribute (president,
genre…) or against another dimension (same coder, same lines). Each cell shows the number of lines
and the row percentage; green and red cells have an adjusted residual beyond ±1.96; the tooltip gives
the residual, the expected count and the Wilson interval of the row percentage. A stacked bar chart
shows the row percentages. The **Docs** column gives the number of documents behind the lines of
each row.

Cards: Pearson's χ² test of independence with its p, a **Monte Carlo p** from 10,000 random
permutations of the codes (seed 12345; $p = (b+1)/(B+1)$; [Hope 1968](references.md#hope1968)),
**Cramér's V**, and for 2×2 tables **Fisher's exact test** with the odds ratio
([Agresti 2013](references.md#agresti2013)). The formulas are those of the
[pattern test](patterns.md#the-test-across-groups). A warning recommends the Monte Carlo p when
cells expect fewer than 5 lines.

### Over time

The categories of a dimension across periods of a date or number attribute (**Bins of** 1 to 50
years or units), with the same table and tests, and for each category the Cochran–Armitage test for
a linear trend in its proportion ([Cochran 1954](references.md#cochran1954);
[Armitage 1955](references.md#armitage1955)), Bonferroni-corrected over the categories. With $k_t$
lines of the category among $n_t$ lines in period $t$ of score $s_t$ (its start), $N = \sum n_t$ and
$\bar p = \sum k_t / N$:

$$z = \frac{\sum_t s_t (k_t - n_t \bar p)}{\sqrt{\bar p(1-\bar p)\left[\sum_t n_t s_t^2 - \left(\sum_t n_t s_t\right)^2 / N\right]}}$$

A positive $z$ means a rising proportion. At least three periods are needed.

### Agreement between coders

For each dimension, over the lines coded by both coders: the observed agreement, Cohen's κ
([Cohen 1960](references.md#cohen1960)) and Krippendorff's α for nominal data
([Krippendorff 2004](references.md#krippendorff2004)), with 95% bootstrap intervals (1,000
resamples of the lines, seed 12345; with at least 10 lines), and the confusion matrix. With $p_o$
the observed and $p_e$ the chance agreement (from the two coders' marginal distributions):

$$\kappa = \frac{p_o - p_e}{1 - p_e}, \qquad \alpha = 1 - (n - 1)\frac{\sum_{c \ne k} o_{ck}}{\sum_{c \ne k} n_c n_k}$$

where, for α, $o_{ck}$ counts the pairs of values (c, k) given to the same line (each line contributes
both orders), and $n_c$ is the number of values c among all $n$ values (two per line). A common
reading treats values above about .80 as reliable and .67–.80 as allowing tentative conclusions
([Artstein & Poesio 2008](references.md#artstein2008)). **Review the disagreements** opens the lines
on which the coders differ.

## Exporting

- **CSV**: one row per line, with the line number, the file, the document's attributes, the
  position, the left context, the node, the right context, and for each coder one column per
  dimension and a note column (see [Exporting](exporting.md#coding-projects)). The earlier queries
  of the project and the lines removed by hand are recorded too.
- **Excel**: the same rows in an Excel workbook, with a second sheet recording the query, the
  sample and the coding scheme.
- **Project**: the whole project as JSON (query, seed, sample, scheme, every coder's codes), to back
  it up, archive it with a publication, or send it to a second coder.

Projects are saved automatically, in the corpus's folder (`coding/`).

## Limits and pitfalls

- **Lines from the same document are not independent.** When a few documents supply many lines, the
  intervals are too narrow and the p-values too small. Look at the **Docs** column, and use **Max.
  lines per document** to limit the weight of a document (at the cost of the estimates for all
  hits).
- **A project is tied to its index.** If the corpus is rebuilt differently, the positions of the
  lines may no longer hold the same words; the page then warns how many lines no longer match.
- **κ is sensitive to the distribution of categories**: with one very frequent category, κ can be
  low despite high agreement. Report the observed agreement and the confusion matrix with it.
- **Category × category tables cross two decisions of the same coder** on the same lines: an
  association there may come from the coder's reading as much as from the data.
