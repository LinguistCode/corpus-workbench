# Settings

## Relative frequencies

The top bar sets how relative frequencies are expressed, for every corpus. The choice is saved and
applies to every page.

### Base

**per million** (default), **per 100,000** or **per 10,000**. A relative frequency is

$$f_{\text{rel}} = \frac{f}{N} \times \text{base}$$

with $f$ the number of hits and $N$ the size of the (sub)corpus searched. The base only rescales
the figures shown, the column labels (*pm*, *per 100k*, *per 10k*) and the CSV exports.
Internally every frequency is computed per million and divided by $10^6/\text{base}$ (1, 10 or
100) for display.

Changing the base multiplies by $\text{base}/10^6$ every relative frequency and every quantity in
the same unit: pooled frequencies, means, medians, standard deviations and quartiles per document,
differences of means, bootstrap confidence intervals, the LOWESS curve, and the Theil–Sen slope
with its interval. All these quantities are equivariant under $y \mapsto c\,y$ ($c > 0$); for
LOWESS, because each local weighted least-squares fit is linear in $y$ and the robustness weights
depend only on residuals divided by their median absolute value
([Cleveland 1979](references.md#cleveland1979)).

Nothing else changes. Statistics computed from counts (G², χ², BIC, logDice, MI, T-score, DP,
ARF), from ratios of relative frequencies (Log Ratio, %DIFF) or from ranks and standardised
differences (Mann-Whitney U and r, Kruskal-Wallis H and ε², Spearman's ρ, Kendall's τ, Welch's
t, Cohen's d, bootstrap and permutation p-values, peaks and troughs) are the same whatever the
base.

> [!NOTE]
> One exception: Kilgarriff's simple maths, $(f_1 + k)/(f_2 + k)$, is not scale-invariant when
> $k > 0$. It is always computed on frequencies per million, so that the constant $k$ keeps the
> meaning it has in [Kilgarriff (2009)](references.md#kilgarriff2009) and in Sketch Engine (see
> [Keywords](keywords.md#simple-maths)).

### Counted on

What $N$ counts:

| Choice | Counts | Example |
|---|---|---|
| **tokens** | every token, punctuation included | *He said: "No."* = 7 tokens |
| **words (no punctuation)** | tokens that are not punctuation or symbols (Universal POS other than `PUNCT` and `SYM`); numbers and clitics (*'s*, *n't*) count | *He said: "No."* = 3 |
| **letters only (is_alpha)** | tokens made only of letters, as spaCy's `Token.is_alpha` | excludes *'s*, *n't*, *Mr.*, *U.S.*, *2001*; keeps *one* |

For **letters only**, each letters-only part of a hyphenated word counts: *God-fearing* = 2, so that
the total equals what spaCy's default tokenisation (which splits at hyphens) would give.

The choice sets the size $N$ used for relative frequencies, the expected frequencies of the
goodness-of-fit tests, dispersion, the collocation sample size, and the sizes of documents and
groups in Compare groups and Over time. It does not change the hits themselves: a query for
`[pos="PUNCT"]` still finds punctuation.

**Keywords** has its own **Count** setting, with one more choice (*words, no numbers*), because it
also decides which items are listed. **Lexical diversity** has its own **Tokens** setting.

> [!TIP]
> For comparability with figures "per million words" in the literature, choose **words**.
> Sketch Engine's "per million tokens" counts every token, punctuation included, like **tokens**
> here.

## The Settings page

**Settings**, at the bottom of the sidebar, holds the settings of the application. They are kept on
this computer and apply to every corpus. The boxes are laid out in columns, read from top to bottom;
the changes in the first four apply at once.

![The Settings page](../../app/static/manual/img/settings.webp)

### Appearance

| Setting | What it does |
|---|---|
| **Colour scheme** | **Green** (default), **Purple** or **Orange**: the colour of the top bar, titles, buttons and selections. With **Orange**, the node of concordance lines is blue rather than red-brown, to stand out from the interface. The manual follows the same scheme. |
| **Theme** | **As the system** (default) follows the Windows colour setting (**Settings › Personalisation › Colours › Choose your mode**); **Light** and **Dark** keep one theme whatever the system setting. |
| **Text size** | 90%, 100% (default), 115% or 130% of the normal size of the text, in the application and the manual. Charts keep their size. |

Every text meets the WCAG 2.1 AA contrast ratio (4.5:1, or 3:1 for large text) in each colour
scheme, light and dark.

### Numbers

| Setting | What it does |
|---|---|
| **Number format** | **English**: 12,345.67; **French**: 12 345,67, with a narrow no-break space between thousands and a decimal comma. With the French format, the bounds of an interval are separated by a semicolon: [0,12 ; 0,45]. |
| **Decimal places of scores and test statistics** | 2 (default), 3 or 4: association measures, keyness scores, test statistics, effect sizes. A measure normally shown with more decimals than these (MATTR, Spearman's ρ, Cohen's κ, Krippendorff's α, coordinates of a correspondence analysis) keeps the same number of extra decimals: 3 or 4 by default, one or two more than the setting. |
| **Decimal places of p-values** | 2, 3 or 4 (default). A p-value smaller than the last decimal, $p < 10^{-k}$ for $k$ decimals, is written in scientific notation with two significant digits (1.2e-5), so that it never shows as 0. |

These settings change only the numbers shown: they never change a computation. The CSV and Excel
exports keep every decimal, with a decimal point, whatever the format chosen. Counts, percentages
and relative frequencies keep their own decimals (see [Relative frequencies](#relative-frequencies)).

### Default analysis options

| Setting | Default | Where |
|---|---|---|
| **Collocations: counting** | Sketch Engine | **Counting** of Collocations and of Over time › Collocate fluctuation (see [Collocations](collocations.md)) |
| **Collocations: sort by** | logDice | the association measure that sorts the collocates; also the statistic of the collocate fluctuation when it offers it (logDice, MI, log-likelihood, T-score) |
| **Concordance: context** | 10 tokens | the context on each side of the KWIC lines |

They are put in the forms of these pages when the application opens and when you change them
here. A change made on a page applies to that page until the application is opened again.

### Display preferences

The application remembers how you arranged it: the widths of the columns of concordances and coding
tables, **Shade alternate lines**, **Line details**, the concordance view (layout, attribute shown,
lines per page, sort) and the context of coding lines. **Reset display preferences** forgets them
all and reloads the page with the defaults. Your queries, recent searches, corpora, subcorpora,
coding projects and the other settings are kept.

### Annotation tools and data folder

| Setting | What it does |
|---|---|
| **TreeTagger folder**, **unitok folder** | where TreeTagger and unitok are; filled in by **Add downloaded files…** (see [Corpora](corpora.md#treetagger-and-unitok)) |
| **spaCy worker processes** | number of processes that annotate texts in parallel; 0 = automatic (half of the logical processors, between 1 and 4) |
| **Data folder** | where corpora, subcorpora, lexicons and coding projects are kept; takes effect after a restart (see [Installation](installation.md#where-your-data-is-kept)) |
| **Open data folder** | opens it in Windows Explorer |

Click **Save settings** after a change. The version of the application is shown at the bottom of
the box.

### Updates

The **Updates** box checks for and installs a newer version, and holds the setting **Check for
updates when the app starts**, saved as soon as it is ticked or unticked (see
[Installation](installation.md#updating-and-uninstalling)). When a newer version exists, a yellow
**Update** label in the top bar leads to this box.

### About Lexidion Lab

The last box gives the version and the licences. Lexidion Lab is free software, released under the
GNU General Public License, version 3 or (at your option) any later version, and comes with no
warranty. This manual is released under the Creative Commons Attribution 4.0 licence. Links lead to
the source code, the text of the licence and the licences of the components included in the app
(Python, spaCy and its models, the fonts…).
