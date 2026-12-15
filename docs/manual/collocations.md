# Collocations

## What it does

**Collocations** lists the words that occur near the hits of the current query (the *node*) more
often than their frequency alone would predict, and scores the strength of each association with
five measures. Three views show the same analysis:

- **Table**: the collocates of the node, with their counts and scores;
- **Network**: a graph of the collocates, which can be expanded to the collocates of the
  collocates;
- **By group**: the collocates of the node in several groups of documents side by side, and the
  collocates that are characteristic of one group.

## When to use it

- To describe the phraseology of a word: what *freedom* is *loved*, *defended*, *spread*…
- To compare the company a word keeps in different text types (*By group*).
- To explore a semantic field step by step (*Network*: expand a collocate to see its own
  collocates).

The node can be any query: a word, a lemma, a phrase, or a CQL pattern such as
`[lemma="threat"] [pos="ADP"]`.

## Step by step

1. Type a query in the query bar and open **Collocations** in the sidebar (or choose
   **Collocations** in the concordance toolbar).
2. Set the options (below) and click **Go**.
3. Click a column header to sort the table. **P** opens the concordance lines that contain the
   collocate within the range; **N** opens the lines that do not.

![Collocates of freedom, lemmas, 5 tokens on each side](../../app/static/manual/img/collocations-table.webp)

## Options

| Option | Meaning |
|---|---|
| **Attribute** | what a collocate is: *lemma* (default), *word form* (lower case), *word (case)*, *tag* or *POS* |
| **Range** | the number of positions searched to the left of the first token of the node and to the right of its last token (0–20 each; default 5 and 5) |
| **Min. co-frequency** | the minimum number of co-occurrences $f_{AB}$ (default 3) |
| **Min. frequency** | the minimum frequency $f_B$ of the collocate in the (sub)corpus (default 3) |
| **within sentence** | stop the range at sentence boundaries (on by default). The range always stops at document boundaries |
| **ignore punctuation** | punctuation tokens are not counted as collocates (on by default) |
| **Sort by** | logDice, log-likelihood, MI, MI3 or T-score: the order of the table, the 200 collocates kept, the distances in the network and the ranking in *By group* |
| **Counting** | *Sketch Engine* (default) or *span-based (Evert 2008)*: how co-occurrences and expected frequencies are counted (see [Counting](#counting-co-occurrences)) |
| Top bar: **Subcorpus**, **counted on**, filter | the part of the corpus searched, the size $N$, and the concordance filter, which restricts the node's hits |

> [!NOTE]
> The range counts **positions**, not words. With *ignore punctuation* on, a comma inside the range
> takes up a position but is not counted, so a range of 5 may hold fewer than 5 words. This is how
> Sketch Engine counts.

## Reading the results

The summary line gives the number of hits of the node, the (sub)corpus and its size $N$, the range,
and the number of collocates listed (at most 200, after the thresholds). The table has:

| Column | Meaning |
|---|---|
| **Collocate** | the lemma (or form, tag…) |
| **Co-occ.** | $f_{AB}$: co-occurrences within the range (see [Counting](#counting-co-occurrences)) |
| **Candidate freq** | $f_B$: frequency of the collocate in the (sub)corpus |
| **L**, **R** | co-occurrences to the left and to the right of the node |
| **logDice** | Rychlý's logDice: at most 14; +1 means a co-occurrence twice as frequent relative to $f_A + f_B$; comparable across corpora of different sizes |
| **MI** | mutual information: high for rare, exclusive combinations |
| **MI3** | cubed MI: favours frequent combinations |
| **T-score** | favours frequent combinations; values above about 2 indicate a co-occurrence frequency clearly above chance |
| **Log-likelihood** | Dunning's G²: the evidence that the co-occurrence is not due to chance. "–" when it is undefined (see below) |

For the demo corpus, *freedom* (276 hits, $N$ = 222,252 tokens) has as its first collocates by
logDice *love* ($f_{AB}$ = 26, $f_B$ = 196, logDice 10.82, MI 6.74), *cause*, *gift*, *live*,
*fight*, *defend*, *'s* and *spread*. The **L** and **R** columns show that *love* precedes the
node (24 of 26: *love freedom*, *loves freedom*…) and *'s* follows it (17 of 21).

With Sketch Engine counting, the node itself can appear among its collocates
(*freedom … freedom*), since a speech that uses a word once often uses it again.

### Which measure?

The measures answer different questions ([Evert 2008](references.md#evert2008);
[Gablasova, Brezina & McEnery 2017](references.md#gablasova2017)):

- **logDice** and **MI** measure the *strength* (exclusivity) of the association; MI strongly
  favours rare words, so set **Min. co-frequency** to 5 or more when sorting by MI. logDice does
  not depend on the size of the corpus, and is Sketch Engine's default.
- **MI3** and **T-score** favour *frequent* combinations, including grammatical words.
- **Log-likelihood** measures the *evidence* against chance co-occurrence; it grows with the
  frequencies, so it ranks frequent collocates first.

## Counting co-occurrences

### Sketch Engine counting (default)

For each hit of the node, every position in the range (left of its first token, right of its last
token, within the document, and within the sentence if chosen) is examined. $f_{AB}$ is the number
of such positions occupied by the collocate, summed over all hits. A collocate token that falls in
the ranges of two hits is therefore counted twice, and a collocate that appears twice around one
hit is counted twice.

With $f_A$ the number of hits of the node, $f_B$ the frequency of the collocate in the (sub)corpus
(all tokens) and $N$ the size of the (sub)corpus in the counting unit of the top bar, the measures
are those of Sketch Engine ([Rychlý 2008](references.md#rychly2008);
[Kilgarriff et al. 2014](references.md#kilgarriff2014)):

$$\text{logDice} = 14 + \log_2\frac{2 f_{AB}}{f_A + f_B}$$

$$\text{MI} = \log_2\frac{f_{AB}\,N}{f_A\,f_B} \qquad \text{MI3} = \log_2\frac{f_{AB}^3\,N}{f_A\,f_B} \qquad T = \frac{f_{AB} - f_A f_B / N}{\sqrt{f_{AB}}}$$

(MI: [Church & Hanks 1990](references.md#church1990); MI3: [Daille 1994](references.md#daille1994);
T-score: [Church et al. 1991](references.md#church1991).) The log-likelihood is the full G² of
the 2×2 table ([Dunning 1993](references.md#dunning1993))

| | collocate | other |
|---|---|---|
| **node** | $O_{11} = f_{AB}$ | $O_{12} = f_A - f_{AB}$ |
| **other** | $O_{21} = f_B - f_{AB}$ | $O_{22} = N - f_A - f_B + f_{AB}$ |

$$G^2 = 2\sum_{i,j} O_{ij}\ln\frac{O_{ij}}{E_{ij}}, \qquad E_{ij} = \frac{R_i\,C_j}{N}$$

where $R_i$ and $C_j$ are the row and column totals, and $0 \ln 0 = 0$.

> [!WARNING]
> In this model, the expected co-occurrence frequency $f_A f_B / N$ does not take the size of the
> range into account: a range of 5 + 5 positions gives a collocate about ten chances per hit to
> occur, not one. MI and T-score therefore grow with the range, and are comparable only between
> analyses with the same range. And since $f_{AB}$ counts positions, it can exceed $f_A$ or $f_B$;
> the table then has a negative cell and G² is undefined ("–"). Use span-based counting when you
> need a proper contingency table.

### Span-based counting (Evert 2008)

Span-based counting builds a contingency table in which every token is counted once
([Evert 2008](references.md#evert2008), sections 3–5):

- the **sample** is every token of the (sub)corpus in the counting unit, except the tokens of the
  node itself (and punctuation, when *ignore punctuation* is on); $N$ is its size;
- the **span** is the union of the ranges of all hits: overlapping ranges are counted once;
  $R_1$ is the number of sample tokens in the span;
- $C_1$ is the number of sample tokens of the collocate, and $O_{11}$ the number of those that lie in
  the span (each token once, however many ranges it falls in).

| | collocate | other |
|---|---|---|
| **in the span** | $O_{11}$ | $R_1 - O_{11}$ |
| **outside** | $C_1 - O_{11}$ | $N - R_1 - C_1 + O_{11}$ |

$$E_{11} = \frac{R_1\,C_1}{N}, \qquad \text{MI} = \log_2\frac{O_{11}}{E_{11}}, \qquad \text{MI3} = \log_2\frac{O_{11}^3}{E_{11}}, \qquad T = \frac{O_{11} - E_{11}}{\sqrt{O_{11}}}$$

and G² over the four cells as above, which is always defined. The summary line gives $R_1$ and $N$.
logDice is not an expected-frequency measure and keeps Rychlý's definition, with $O_{11}$, the
node's frequency $f_A$ and the collocate's frequency $f_B$.

MI, MI3 and T are usually lower than with Sketch Engine counting, because the expected frequency now
includes the size of the span. The node's own tokens are not in the sample, so the node cannot be
its own collocate.

## Network

![Collocation network of freedom, with love and peace expanded](../../app/static/manual/img/collocations-network.webp)

The **Network** view draws the collocates of the table in the style of GraphColl
([Brezina, McEnery & Wattam 2015](references.md#brezina2015)):

- the node is in the centre; collocates that occur mostly to its **left** (L > R) are drawn on the
  left, the others on the right;
- the **shorter the link**, the stronger the association, by the statistic chosen in **Sort by**,
  scaled between the weakest and the strongest collocate shown;
- the **darker the word**, the more frequent the co-occurrence ($\ln(1+f_{AB})$ relative to the most
  frequent collocate shown);
- a word linked to several nodes is a **shared collocate**, drawn with a ring (*spread* and *live*
  above are collocates of both *freedom* and *love* or *peace*).

**Collocates per node** (3–40, default 12) sets how many collocates are drawn around each node.
Click a word to see its details in the side panel (statistic, co-frequency, left/right counts,
other nodes it is linked to), with buttons for the concordance. **Double-click** a word, or click
**Expand**, to add its own collocates: the app runs the same analysis with the query
`[lemma=="love"]` (or the attribute chosen), the same options and the same subcorpus. Drag words to
move them, drag the background to pan, and scroll to zoom. **Reset layout** redraws the network
from the table; **SVG** downloads the drawing.

Distances encode the rank of the statistic among the words drawn around the same node; they are
not comparable between two nodes.

## By group

![Collocates of freedom by president](../../app/static/manual/img/collocations-groups.webp)

**By group** runs the analysis separately in each group of documents, with the options above:

- **Groups**: a document attribute with at most 8 values (each value is a group), or
  **subcorpora** (tick at least two);
- **Top … per group**: the number of top collocates taken from each group (by **Sort by**); the
  table lists the union of these lists;
- **Show**: *all* collocates, those *key for a group*, or those present *in every group* (with at
  least the minimum co-frequency).

Only documents that the query can match are grouped (a query restricted by metadata, such as
`<doc president="Bush">`, leaves the other groups empty). Within each group, $f_A$, $f_B$ and $N$
are counted in that group.

For each group the table gives the co-occurrences (**f**), the statistic chosen, and **P** to open
the lines of that group. **Key for (Log Ratio)** names the group in which the collocate is
significantly more frequent around the node than in the other groups pooled:

- for collocate $x$ and group $g$, the 2×2 table compares $a$, the co-occurrences of $x$ in $g$, and
  $b$, those in the other groups, with $c$ and $d$, the total co-occurrences of all collocates in
  $g$ and in the other groups (with span-based counting, $c$ and $d$ are the $R_1$ of the spans);
- $G^2$ is computed over the four cells, $p$ from $\chi^2_1$, and Log Ratio
  $= \log_2\frac{a/c}{b/d}$, with a zero replaced by 0.5 ([Hardie 2014](references.md#hardie2014));
- the collocate is key for $g$ if $a/c > b/d$, $p \le 0.05/m$ (Bonferroni, with $m$ = number of
  collocates × number of groups), and Log Ratio ≥ 1 (at least twice as frequent); if several groups
  qualify, the one with the largest G² is named.

The CSV gives, for each group, f, the statistic, G², p and Log Ratio, and the Bonferroni α in its
first line.

> [!WARNING]
> The "key for" test takes co-occurrences as independent observations. Like every token-level test
> it is liberal when co-occurrences cluster in a few documents: check the lines (**P**) before
> concluding that a group uses a collocation differently.

## Limits and pitfalls

- **Thresholds matter.** With low thresholds, MI ranks hapax combinations first. Raise
  **Min. co-frequency** before interpreting MI.
- **Scores depend on the range and on the counting model.** Compare scores only between analyses
  with the same options.
- **Tagging errors propagate**: a collocate list by lemma or POS inherits the tagger's errors.
- **The filter of the concordance applies**: if the concordance is filtered, only the filtered hits
  are nodes.
- The **By group** view is limited to 8 groups; use subcorpora to compare other partitions.
