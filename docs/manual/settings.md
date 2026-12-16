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

## Corpora › Settings

The **Settings** box of the **Corpora** page holds the settings of the application itself:

| Setting | What it does |
|---|---|
| **TreeTagger folder**, **unitok folder** | where TreeTagger and unitok are; filled in by **Add downloaded files…** (see [Corpora](corpora.md#treetagger-and-unitok)) |
| **spaCy worker processes** | number of processes that annotate texts in parallel; 0 = automatic (half of the logical processors, between 1 and 4) |
| **Data folder** | where corpora, subcorpora, lexicons and coding projects are kept; takes effect after a restart (see [Installation](installation.md#where-your-data-is-kept)) |
| **Open data folder** | opens it in Windows Explorer |

Click **Save settings** after a change. The version of the application is shown at the bottom of
the box. Below it, the **Updates** box checks for and installs a newer version, and holds the
setting **Check for updates when the app starts**, saved as soon as it is ticked or unticked
(see [Installation](installation.md#updating-and-uninstalling)).

## Light and dark theme

The application follows the Windows colour setting (**Settings › Personalisation › Colours ›
Choose your mode**): light or dark. Every text meets the WCAG 2.1 AA contrast ratio in both themes.
