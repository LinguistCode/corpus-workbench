# Exporting

Every results table has a **CSV** button (or **Download** in the concordance). The concordance and
coding projects can also be downloaded as Excel workbooks (see below). In the Windows app, a
download opens a Save dialog; in a browser, the file goes to the browser's download folder.

CSV files are UTF-8, comma-separated, with values containing commas, quotes or line breaks quoted
(`"…"`, with inner quotes doubled). Some files start with lines beginning with `#` that record the
query and settings; tell your spreadsheet or statistics software to treat them as comments (in R,
`read.csv(file, comment.char = "#")`; in Python, `pandas.read_csv(file, comment="#")`). Excel opens
UTF-8 files correctly through *Data › From Text/CSV*.

Relative frequencies are written in the base chosen in the top bar (per million, per 100,000 or per
10,000), and the column names say which.

## The corpus

**Corpus info › Export the corpus** downloads the annotated corpus, or one subcorpus, for another
tool. Excluded documents (see [Duplicates](duplicates.md)) are left out.

| Format | File | For |
|---|---|---|
| Vertical file | `<corpus>.vert` | Sketch Engine and NoSketch Engine, CQPweb (through `cwb-encode`), or a new import here |
| XML, one file per document | `<corpus>-xml.zip` | #LancsBox ("XML with word elements") and other XML-aware tools |
| Plain text, one file per document | `<corpus>-txt.zip` | any tool that annotates its own texts |

**Vertical file.** One token per line, its attributes in tab-separated columns: `word`, `tag`,
`lemma` (Sketch Engine's order), then `pos` and any other attribute of the index (such as `sem`, see
[Creating corpora](corpora.md)); `lc` is derived from the word and is left out. Each document is a
`<doc>` element (or `<text>`, CQPweb's name, chosen in **Structure**) whose attributes are `id`
(`d1`, `d2`… in corpus order), the file name (`file`) and the metadata; a metadata name that is not
a valid XML name is changed (`date of birth` → `date_of_birth`). Paragraphs are `<p>`, sentences
`<s>`, and `<g/>` ("glue") stands between two tokens with no space between them, inside a sentence
or between two sentences. `&`, `<` and `>` are written `&amp;`, `&lt;` and `&gt;` (and `"` in
attributes `&quot;`), the escaping that `cwb-encode -x` decodes. In Sketch Engine, declare the
attributes `word`, `tag`, `lemma`, `pos`… in this order and the structures `doc`, `p`, `s` and `g`.

**XML.** One file per document, named after the document's file (`speeches/2001.txt` →
`speeches/2001.xml`): a `<text>` element with the same attributes as `<doc>`, `<p>` and
`<s n="1">` elements, and one `<w>` element per token, the word as its content and the annotation as
attributes, e.g. `<w lemma="nation" tag="NNS" pos="NOUN">nations</w>`. Between two `<w>` elements
the text is the original spacing (a space or nothing); each sentence starts a new line, unless it
was glued to the previous one.

**Plain text.** The text rebuilt from the index, as for [re-annotation](corpora.md#re-annotating-a-corpus):
one paragraph per line.

What the formats keep of the spacing: the vertical and XML files keep, inside each paragraph, whether
there was a space between two tokens; a line break inside a sentence (a run of spaces or line breaks
in the source text) becomes one space. A corpus exported as a vertical file and imported again
(**Corpora › From Sketch Engine**) has the same tokens, tags, lemmas, POS, sentences, paragraphs and
documents, and the metadata plus `id`; the columns, the escaping and the glue are detected.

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

**Download › Excel (.xlsx)** writes `concordance.xlsx`, the same lines in the same order, in a
workbook of two sheets:

- **Concordance**: a first column `line` (the line's number in the export, 1 = first), then the
  columns of the CSV. The left context is right-aligned and the node is bold and centred, so that
  the nodes line up as in the KWIC view; the header row stays in place when scrolling and has
  filter buttons. The values of number attributes (see [Metadata](metadata.md#types)) are numbers, so
  that they sort and filter as numbers; other values, dates included, are text, exactly as in the
  metadata.
- **Parameters**: what is needed to report or repeat the search: the query as typed, its type and
  its CQL, whether case was matched, the default attribute of a bare string, the corpus (name, id,
  size, annotation model and tagset, date of the index), the subcorpus, the filter, the number of
  hits (and of hits the filter keeps), the sample (as in the CSV's first line), the number of
  lines exported, the sort, the context, what each column holds, and the date of the export and
  the version of Corpus Workbench.

Every text is stored as text: a token or context beginning with `=`, `+`, `-` or `@` is never
read as a formula. Characters that an Excel file cannot hold (control characters other than tab and
line break) are replaced by `�`. A workbook takes longer to write than a CSV file: in our tests,
about 15 seconds for 200,000 lines, against under 2 seconds for the CSV.

## Tables

| Page | File | Content |
|---|---|---|
| Frequency | `frequency.csv` | the table as shown (by attribute, document or node) |
| Collocations › Table | `collocations.csv` | the collocates with all their counts and scores |
| Collocations › Network | `collocation_network.svg` | the drawing, as a vector image for publications |
| Collocations › By group | `collocates_by_group.csv` | per group: f, the statistic, G², p and Log Ratio; the key group; first line: query and Bonferroni α |
| Keywords | `keywords.csv` | the keywords with all their measures |
| Compare groups | `compare_groups.csv` | the group table, then the pairwise tests with raw and Bonferroni-adjusted p-values, the confidence intervals, and whether the permutation p is exact |
| Correspondence analysis | `correspondence_analysis.csv` | the settings, the eigenvalues, then each column and row (active and supplementary) with frequency, mass, inertia, and coordinates, contributions and squared cosines on the first 10 axes, and its cluster |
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

**Excel** writes the same rows to an Excel workbook (`<project>.xlsx`, sheet **Coding**), laid
out as the concordance's, with the values of number attributes as numbers. Its sheet **Parameters**
records the project's name, the query, the corpus and subcorpus, the filter, the number of hits,
the sample, the coding scheme (each dimension with its categories), the coders and what each
column holds.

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

The summary lines of each page give most of this; the CSV files record it in their first lines,
the Excel workbooks in their **Parameters** sheet.
