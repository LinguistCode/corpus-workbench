# Statistics reference

This chapter brings together the statistics used by Lexidion Lab: where each one appears, its
definition, and its reference. The formulas are given in full in the chapters of the tools.

## General principles

**Token level and text level.** Most corpus tools test differences on pooled counts, treating every
token as an independent observation. Occurrences of a word are not independent: they cluster in
documents (a speech about freedom says *freedom* many times). Token-level tests are therefore far
too liberal on corpus data ([Kilgarriff 2005](references.md#kilgarriff2005);
[Lijffijt et al. 2016](references.md#lijffijt2016)). Lexidion Lab shows token-level statistics
where they are the field's convention (keywords, collocations, goodness of fit), and text-level
tests, on the frequency of each document or unit, where differences between groups are tested
([Compare groups](compare-groups.md), [Over time](over-time.md),
[Lexical diversity](lexical-diversity.md)).

**Units of observation.** When documents are parts of larger units (chapters of novels), the larger
unit is the independent observation; see
[Nested documents](metadata.md#nested-documents-and-the-unit-of-observation).

**Significance and effect size.** With large corpora, small differences are significant. Every test
comes with an effect size (Log Ratio, Cohen's d, rank-biserial r, Cramér's V, ε², w): report both.

**Multiple comparisons.** Where many tests are run at once (keywords, pairs of groups, collocates by
group, trends of several categories), p-values are Bonferroni-corrected: each p is multiplied by
the number of tests (capped at 1), or the threshold divided by it ([Dunn 1961](references.md#dunn1961)).
The correction is conservative.

**Log-likelihood.** Every log-likelihood G² in Lexidion Lab is the full statistic over all cells
of the table ([Dunning 1993](references.md#dunning1993)), with $0 \ln 0 = 0$.

**Reproducibility.** Random procedures use fixed seeds, so the same analysis gives the same result:

| Procedure | Seed |
|---|---|
| Concordance sort *random*, concordance samples, coding samples | 12345 for sorting; the seed you choose (or a recorded random one) for samples |
| Bootstrap and permutation tests (Compare groups) | 12345 (permutations use a separate stream) |
| Bootstrap intervals (Over time) | 7 |
| Monte Carlo p (coding, 10,000 permutations; patterns, 2,000) | 12345 |
| Bootstrap intervals of κ and α | 12345 |

## Measures and tests

### Frequency and dispersion

| Measure | Where | Definition | Reference |
|---|---|---|---|
| Relative frequency | everywhere | $f / N \times 10^6$ (or $10^5$, $10^4$) | — |
| Range | Frequency, Word list | documents with at least one hit | — |
| DP, DP<sub>norm</sub> | Frequency, Word list | [Dispersion](frequency.md#dispersion) | [Gries 2008](references.md#gries2008); [Lijffijt & Gries 2012](references.md#lijffijt2012) |
| SD, CV, Juilland's D | Frequency, Word list | [Dispersion](frequency.md#dispersion), on the relative frequencies of the documents | [Juilland & Chang-Rodríguez 1964](references.md#juilland1964); [Gries 2008](references.md#gries2008); [Brezina 2018](references.md#brezina2018) |
| Dispersion plot | Frequency | [Dispersion plot](frequency.md#reading-the-results) | — |
| N-grams, skip-grams | Word list, Keywords | [Word list › How it is counted](word-list.md#how-it-is-counted) | [Biber et al. 1999](references.md#biber1999); [Guthrie et al. 2006](references.md#guthrie2006) |
| ARF | Frequency, Word list, Keywords | [Average reduced frequency](frequency.md#average-reduced-frequency) | [Savický & Hlaváčová 2002](references.md#savicky2002) |
| χ², G, Cohen's w | Frequency | [Goodness of fit](frequency.md#goodness-of-fit) | [Pearson 1900](references.md#pearson1900); [Cohen 1988](references.md#cohen1988) |

### Association (collocations)

| Measure | Definition | Reference |
|---|---|---|
| logDice | $14 + \log_2 \frac{2 f_{AB}}{f_A + f_B}$ | [Rychlý 2008](references.md#rychly2008) |
| MI | $\log_2 \frac{O_{11}}{E_{11}}$ | [Church & Hanks 1990](references.md#church1990) |
| MI3 | $\log_2 \frac{O_{11}^3}{E_{11}}$ | [Daille 1994](references.md#daille1994) |
| T-score | $\frac{O_{11} - E_{11}}{\sqrt{O_{11}}}$ | [Church et al. 1991](references.md#church1991) |
| G² | four-cell log-likelihood | [Dunning 1993](references.md#dunning1993) |
| MU, MI2, z-score, Dice, MS | [Other measures](collocations.md#other-measures) | [Brezina, McEnery & Wattam 2015](references.md#brezina2015) |
| Log Ratio | $\log_2 \frac{O_{11}/R_1}{O_{21}/R_2}$ | [Hardie 2014](references.md#hardie2014) |
| Delta P (two directions) | $\frac{O_{11}}{R_1} - \frac{O_{21}}{R_2}$, $\frac{O_{11}}{C_1} - \frac{O_{12}}{C_2}$ | [Gries 2013](references.md#gries2013) |
| CPN | [Reporting the settings](collocations.md#reporting-the-settings-cpn) | [Brezina, McEnery & Wattam 2015](references.md#brezina2015) |

$E_{11} = f_A f_B / N$ with Sketch Engine counting, $R_1 C_1 / N$ with span-based counting
([Evert 2008](references.md#evert2008)); see [Counting co-occurrences](collocations.md#counting-co-occurrences).

### Keyness

| Measure | Definition | Reference |
|---|---|---|
| G² | four-cell log-likelihood, signed | [Dunning 1993](references.md#dunning1993) |
| Log Ratio | $\log_2 \frac{a/c}{b/d}$, zeros → 0.5 | [Hardie 2014](references.md#hardie2014) |
| %DIFF | $100\,(\text{pm}_a - \text{pm}_b)/\text{pm}_b$ | [Gabrielatos & Marchi 2012](references.md#gabrielatos2012) |
| Simple maths | $(\text{pm}_a + n)/(\text{pm}_b + n)$ | [Kilgarriff 2009](references.md#kilgarriff2009) |
| BIC | $G^2 - \ln(c + d)$ | [Wilson 2013](references.md#wilson2013) |
| Text dispersion keyness | the same measures on document counts | [Egbert & Biber 2019](references.md#egbert2019) |
| Key n-grams | the same measures on n-gram counts | [Keywords › Key n-grams](keywords.md#key-n-grams) |

See [Keywords › Statistics](keywords.md#statistics).

### Comparing groups

| Test or measure | Level | Reference |
|---|---|---|
| G², Log Ratio with 95% CI | token | [Dunning 1993](references.md#dunning1993); [Hardie 2014](references.md#hardie2014); [Rothman, Greenland & Lash 2008](references.md#rothman2008) |
| Mann–Whitney U, rank-biserial r | text | [Mann & Whitney 1947](references.md#mann1947); [Wendt 1972](references.md#wendt1972) |
| Welch's t, Cohen's d | text | [Welch 1947](references.md#welch1947); [Cohen 1988](references.md#cohen1988) |
| Kruskal–Wallis H, ε² | text | [Kruskal & Wallis 1952](references.md#kruskal1952); [Tomczak & Tomczak 2014](references.md#tomczak2014) |
| Bootstrap test and interval | text | [Lijffijt et al. 2016](references.md#lijffijt2016) |
| Studentized permutation test | text | [Janssen 1997](references.md#janssen1997); [Chung & Romano 2013](references.md#chung2013); [Phipson & Smyth 2010](references.md#phipson2010) |

See [Compare groups › Statistics](compare-groups.md#statistics).

### Correspondence analysis and clustering

| Method | Reference |
|---|---|
| Correspondence analysis (SVD of standardised residuals), contributions, squared cosines, supplementary points | [Benzécri 1973](references.md#benzecri1973); [Lebart, Piron & Morineau 2006](references.md#lebart2006); [Greenacre 2017](references.md#greenacre2017) |
| Ward's hierarchical clustering (Lance–Williams update) | [Ward 1963](references.md#ward1963); [Lance & Williams 1967](references.md#lance1967) |
| Suggested number of clusters (HCPC criterion) | [Husson, Josse & Pagès 2010](references.md#husson2010) |

Validated against FactoMineR ([Lê, Josse & Husson 2008](references.md#le2008)) and ca
([Nenadić & Greenacre 2007](references.md#nenadic2007)): see
[Correspondence analysis › Statistics](correspondence-analysis.md#statistics).

### Time

| Method | Reference |
|---|---|
| LOWESS | [Cleveland 1979](references.md#cleveland1979) |
| Bootstrap percentile intervals, widened to the exact Poisson interval | [Efron & Tibshirani 1993](references.md#efron1993); [Garwood 1936](references.md#garwood1936) |
| Mann–Kendall test (Kendall's τ<sub>b</sub>) | [Mann 1945](references.md#mann1945); [Kendall 1938](references.md#kendall1938) |
| Theil–Sen slope | [Theil 1950](references.md#theil1950); [Sen 1968](references.md#sen1968) |
| Spearman's ρ | [Spearman 1904](references.md#spearman1904) |
| Collocate change (1 − Dice) | [McEnery, Brezina & Baker 2019](references.md#mcenery2019) |

See [Over time › Statistics](over-time.md#statistics).

### Categorical data (patterns, coding)

| Test or measure | Reference |
|---|---|
| Pearson's χ² test of independence, adjusted residuals | [Agresti 2013](references.md#agresti2013); [Haberman 1973](references.md#haberman1973) |
| Monte Carlo p | [Hope 1968](references.md#hope1968) |
| Cramér's V | [Cramér 1946](references.md#cramer1946) |
| Fisher's exact test (2×2) | [Agresti 2013](references.md#agresti2013) |
| Wilson interval | [Wilson 1927](references.md#wilson1927) |
| Cochran–Armitage trend test | [Cochran 1954](references.md#cochran1954); [Armitage 1955](references.md#armitage1955) |
| Cohen's κ | [Cohen 1960](references.md#cohen1960) |
| Krippendorff's α (nominal) | [Krippendorff 2004](references.md#krippendorff2004) |

See [Coding › Analyses](coding.md#analyses).

### Sampling

Cochran's sample size for a proportion, with design effect and finite-population correction
([Cochran 1977](references.md#cochran1977)): see
[Cochran's sample size](concordance.md#cochrans-sample-size).

### Lexical diversity and distributional similarity

| Measure | Reference |
|---|---|
| TTR, Über index | [Dugast 1979](references.md#dugast1979); [Tweedie & Baayen 1998](references.md#tweedie1998) |
| MATTR | [Covington & McFall 2010](references.md#covington2010) |
| PPMI with context-distribution smoothing, cosine | [Levy, Goldberg & Dagan 2015](references.md#levy2015); [Turney & Pantel 2010](references.md#turney2010) |
| Jaccard index, containment (duplicates) | [Broder 1997](references.md#broder1997) |

## Comparability with Sketch Engine

Lexidion Lab follows the definitions published in Sketch Engine's documentation for relative
frequencies per million tokens (counted on *tokens*), ARF, the collocation measures (with *Sketch
Engine* counting) and simple maths. With an index imported from Sketch Engine (same tokens, tags
and lemmas) and the same settings (range, thresholds, *within sentence*), values should therefore
agree, up to details that the documentation does not specify, such as the order in which documents
are concatenated for ARF. Keyword lists differ by default: Sketch Engine ranks keywords by simple
maths, Lexidion Lab by G² (choose **Sort by › simple maths**, **Count › all tokens** and the same
$n$ to compare). With a corpus annotated by spaCy, counts differ anyway, because tokenisation and
lemmatisation differ (see [Comparing two annotations](corpora.md#comparing-two-annotations)).
