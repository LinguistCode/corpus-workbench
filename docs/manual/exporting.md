# Exporting

Every results table has a **CSV** button (or **Download** in the concordance). In the Windows app,
it opens a Save dialog; in a browser, the file goes to the browser's download folder.

CSV files are UTF-8, comma-separated, with values containing commas, quotes or line breaks quoted
(`"…"`, with inner quotes doubled). Some files start with lines beginning with `#` that record the
query and settings; tell your spreadsheet or statistics software to treat them as comments (in R,
`read.csv(file, comment.char = "#")`; in Python, `pandas.read_csv(file, comment="#")`). Excel opens
UTF-8 files correctly through *Data › From Text/CSV*.

Relative frequencies are written in the base chosen in the top bar (per million, per 100,000 or per
10,000), and the column names say which.

## Concordance

**Download** in the concordance toolbar writes `concordance.csv`: every line of the current
search (up to 200,000), in the current sort order, with the current filter and sample:

| Column | Content |
|---|---|
| `file` | the document's file name |
| one column per document attribute | its metadata |
| `position` | the position of the hit's first token in the corpus |
| `left`, `node`, `right` | the left context, the hit, the right context (as many tokens as the view's context) |

When the lines are a sample, a first line records it: the number of lines drawn and of hits,
Cochran's parameters when used, the seed, the maximum per document, the query and the subcorpus,
so that the sample can be drawn again.

## Tables

| Page | File | Content |
|---|---|---|
| Frequency | `frequency.csv` | the table as shown (by attribute, document or node) |
| Collocations › Table | `collocations.csv` | the collocates with all their counts and scores |
| Collocations › Network | `collocation_network.svg` | the drawing, as a vector image for publications |
| Collocations › By group | `collocates_by_group.csv` | per group: f, the statistic, G², p and Log Ratio; the key group; first line: query and Bonferroni α |
| Keywords | `keywords.csv` | the keywords with all their measures |
| Compare groups | `compare_groups.csv` | the group table, then the pairwise tests with raw and Bonferroni-adjusted p-values, the confidence intervals, and whether the permutation p is exact |
| Over time | `over_time.csv` | the periods with frequency, interval and trend (the interval as `low;high`) |
| Over time › Collocate fluctuation | `collocate_fluctuation.csv` | the collocate classes with their presence profile (`1` = in the top list of that period), then the change between periods |
| Lexical diversity | `lexical_diversity.csv` | the group table, the pairwise tests of the metric shown, and every document's values |
| Patterns | `patterns_<lemma>.csv`, `shell_noun_patterns.csv` | the patterns with their counts, group values and the CQL of each pattern |
| Similar words | `similar_<lemma>.csv` | group, rank, word, part of speech, similarity, frequency, shared collocates |

Tables are exported in their current sort order. Columns of buttons (P/N, Code) are not exported.

## Coding projects

**CSV** on the Coding page writes a first line with the project's name, query, subcorpus, sample
size, number of hits, seed and maximum per document (and Cochran's parameters), then one row per
sampled line:

| Column | Content |
|---|---|
| `line` | the line's number in the sample (1 = first drawn) |
| `file`, document attributes | the document and its metadata |
| `position`, `left`, `node`, `right` | as in the concordance export (10 tokens of context) |
| `A:Sense`, `A:Agent`… | for each coder and each dimension, the category chosen (empty if not coded) |
| `A:note` | the coder's note on the line |

**Project** writes the whole project as JSON: query, subcorpus, filter, seed, sample size,
Cochran's parameters if any, the coding scheme, the lines (positions and text), and every coder's
codes. Keep it with your data: with the same corpus, it lets anyone check or extend the coding.
**Import** reads such a file (see [Several coders](coding.md#several-coders)).

## Reporting

For a reproducible analysis, report with your results:

- the corpus (name, number of documents and tokens, annotation pipeline and model, shown in
  **Corpus info**), and any excluded documents;
- the query (in CQL, as shown in the query bar or the summary lines), the subcorpus and any filter;
- the counting unit (tokens, words) and the base of relative frequencies;
- the options of the analysis (range, thresholds, statistics, counting model);
- for samples and coding: the seed, the sample size and how it was chosen.

The summary lines of each page give most of this; the CSV files record it in their first lines.
