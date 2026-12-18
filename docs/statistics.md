# Statistics: definitions and references

Every statistic of the app with its definition and source (moved from the
README). The user manual's [Statistics reference](manual/statistics.md) explains them for users.

| Measure | Definition | Reference |
|---|---|---|
| Log-likelihood (keywords, compare groups, collocations by group) | G² on all four cells of the 2×2 table (item vs other items × focus vs reference), signed by direction; p from χ²(1). Not the two-cell shortcut 2 (a ln(a/E₁) + b ln(b/E₂)) of Rayson & Garside (2000), which gives slightly different values | Dunning (1993) |
| Log-likelihood (collocations) | G² on all four cells of [[f_AB, f_A − f_AB], [f_B − f_AB, N − f_A − f_B + f_AB]]; undefined when a cell is negative | Dunning (1993) |
| Span-based counting (option) | E11 = R1·C1/N on [[O11, R1 − O11], [C1 − O11, N − R1 − C1 + O11]], node tokens excluded from N | Evert (2008) |
| Log Ratio | log₂ of the ratio of relative frequencies; zero frequency → 0.5 | Hardie (2014) |
| Log Ratio 95% CI (compare groups) | log₂ RR ± 1.96 √(1/a + 1/b) / ln 2 (Poisson counts, delta method; zero → 0.5) | Rothman, Greenland & Lash (2008) |
| %DIFF | (pm_focus − pm_ref) × 100 / pm_ref; zero → 10⁻¹⁸ (independent of the relative-frequency base) | Gabrielatos & Marchi (2012) |
| Simple maths | (pm_focus + N) / (pm_ref + N), pm = frequency per million whatever the display base | Kilgarriff (2009) |
| BIC | G² − df · ln(c + d), df = 1; > 2 positive, > 6 strong, > 10 very strong evidence | Wilson (2013); Raftery (1995) |
| logDice | 14 + log₂(2 f_AB / (f_A + f_B)) | Rychlý (2008) |
| MI | log₂(f_AB N / (f_A f_B)) | Church & Hanks (1990) |
| MI3 | log₂(f_AB³ N / (f_A f_B)) | Daille (1994) |
| T-score | (f_AB − f_A f_B / N) / √f_AB | Church, Gale, Hanks & Hindle (1991) |
| χ² and G goodness of fit | observed hits per category vs expected ∝ category size; df = k − 1; Pearson residuals (o − e)/√e | Pearson (1900); Agresti (2013) |
| Cohen's *w* | √(χ² / n) | Cohen (1988) |
| DP, DPnorm | DP = 0.5 Σ \|v_i/f − s_i\| over documents (v_i hits in document i, f = Σ v_i, s_i = share of the corpus); DPnorm = DP / (1 − min s_i) | Gries (2008); Lijffijt & Gries (2012) |
| ARF | (1/v) Σ min(d_i, v), v = N/f, circular distances | Savický & Hlaváčová (2002) |
| Mann-Whitney U, rank-biserial r | U of the first group (ties = ½); r = 2U/(n₁n₂) − 1 | Mann & Whitney (1947); Kerby (2014) |
| Welch's t, Cohen's d | unequal-variance t; d = (m₁ − m₂) / pooled SD (n₁ + n₂ − 2 df) | Welch (1947); Cohen (1988) |
| Kruskal-Wallis, ε² | H with tie correction; ε² = H / (n − 1) | Kruskal & Wallis (1952); Tomczak & Tomczak (2014) |
| Permutation test (text level) | T = (r_A − r_B)/√(v_A + v_B), r = Σh/Σz over the group's units, v = n/(n − 1) · Σ(h_i − r z_i)²/(Σz)²; p = share of relabellings with \|T*\| ≥ \|T\| (all of them), or (1 + b)/(1 + B) for B random ones; T unstudentized when a group has one unit | Janssen (1997); Chung & Romano (2013); Phipson & Smyth (2010); Cochran (1977: ch. 6) for v |
| Bootstrap test | texts (or units of the hierarchy, each with all its documents) resampled within each group; p = 2 min(P, 1 − P), P = mean of H(r_A − r_B) with H = 1, ½, 0; reported (pN + 1)/(N + 1) | Lijffijt et al. (2016); Berry & Armitage (1995); for units: Davison & Hinkley (1997: §3.8), Ren et al. (2010) |
| Multiple comparisons | Bonferroni: p × m (capped at 1), or α / m | Dunn (1961) |
| LOWESS | local linear fit on the ⌈f·n⌉ nearest points, tricube weights, bisquare robustness iterations | Cleveland (1979) |
| Kendall's τ_b, Theil-Sen slope, Spearman's ρ | SciPy's implementations | Kendall (1938); Mann (1945); Theil (1950); Sen (1968); Spearman (1904) |
| TTR, Über, MATTR | V/N; (log₁₀ N)² / (log₁₀ N − log₁₀ V); mean TTR over all windows of w tokens | Dugast (1979); Tweedie & Baayen (1998); Covington & McFall (2010) |
| Similar words | cosine of PPMI vectors with context-distribution smoothing: PPMI(w, c) = max(0, ln(P(w, c) / (P(w) P_α(c)))), P_α(c) = f(c)^0.75 / Σ f(c′)^0.75 | Levy, Goldberg & Dagan (2015); Turney & Pantel (2010) |
| Duplicates | Jaccard \|A ∩ B\| / \|A ∪ B\|; containment \|A ∩ B\| / min(\|A\|, \|B\|) over sets of word k-grams | Jaccard (1912); Broder (1997) |
| Wilson interval | score interval for a proportion | Wilson (1927); Newcombe (1998) |
| χ² of independence, Cramér's V, adjusted residuals | V = √(χ² / (n (min(r, c) − 1))); (o − e) / √(e (1 − r_i/n)(1 − c_j/n)) | Pearson (1900); Cramér (1946); Agresti (2013) |
| Monte Carlo p | permutations of one variable (both margins fixed); p = (b + 1)/(B + 1) | Hope (1968) |
| Fisher's exact test (2 × 2) | SciPy's implementation; sample odds ratio ad/bc | Fisher (1922) |
| Cochran-Armitage trend test | z = Σ s_i (k_i − n_i p̂) / √(p̂(1 − p̂)(Σ n_i s_i² − (Σ n_i s_i)²/N)); z² = N r² | Cochran (1954); Armitage (1955) |
| Cohen's κ, Krippendorff's α (nominal, two coders) | κ = (p_o − p_e)/(1 − p_e); α = 1 − (n − 1) Σ_{c≠k} o_ck / Σ_{c≠k} n_c n_k; 95% percentile bootstrap over lines | Cohen (1960); Krippendorff (2004) |
| Sample size (Cochran) | n₀ = deff · z²P(1 − P)/d²; with the finite population correction n = n₀ / (1 + (n₀ − 1)/N), from Var(p̂) = (N − n)/(N − 1) · P(1 − P)/n; rounded up, at most N | Cochran (1977); Kish (1965) for deff |

Each formula is checked in `tests/test_stats.py` against SciPy or statsmodels, a brute-force computation, or a value published in the cited source (Gries 2008's DP example, Krippendorff's α example, Newcombe 1998's Wilson intervals, the Cochran-Armitage statistic for the malformation data of Graubard & Korn 1987, M² = 6.57 in Agresti 2013).

- Agresti, A. (2013). *Categorical Data Analysis* (3rd ed.). Hoboken: Wiley.
- Armitage, P. (1955). Tests for linear trends in proportions and frequencies. *Biometrics* 11(3), 375–386.
- Artstein, R. & Poesio, M. (2008). Inter-coder agreement for computational linguistics. *Computational Linguistics* 34(4), 555–596.
- Berry, G. & Armitage, P. (1995). Mid-P confidence intervals: A brief review. *Journal of the Royal Statistical Society, Series D (The Statistician)* 44(4), 417–423.
- Brezina, V. (2018). *Statistics in Corpus Linguistics: A Practical Guide*. Cambridge: Cambridge University Press.
- Brezina, V., McEnery, T. & Wattam, S. (2015). Collocations in context: A new perspective on collocation networks. *International Journal of Corpus Linguistics* 20(2), 139–173.
- Broder, A. Z. (1997). On the resemblance and containment of documents. In *Proceedings of Compression and Complexity of Sequences 1997*, 21–29. Los Alamitos: IEEE.
- Chung, E. & Romano, J. P. (2013). Exact and asymptotically robust permutation tests. *The Annals of Statistics* 41(2), 484–507.
- Church, K., Gale, W., Hanks, P. & Hindle, D. (1991). Using statistics in lexical analysis. In U. Zernik (ed.), *Lexical Acquisition: Exploiting On-Line Resources to Build a Lexicon*, 115–164. Hillsdale, NJ: Lawrence Erlbaum.
- Church, K. W. & Hanks, P. (1990). Word association norms, mutual information, and lexicography. *Computational Linguistics* 16(1), 22–29.
- Cleveland, W. S. (1979). Robust locally weighted regression and smoothing scatterplots. *Journal of the American Statistical Association* 74(368), 829–836.
- Cochran, W. G. (1954). Some methods for strengthening the common χ² tests. *Biometrics* 10(4), 417–451.
- Cochran, W. G. (1977). *Sampling Techniques* (3rd ed.). New York: Wiley.
- Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement* 20(1), 37–46.
- Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences* (2nd ed.). Hillsdale, NJ: Lawrence Erlbaum.
- Covington, M. A. & McFall, J. D. (2010). Cutting the Gordian knot: The moving-average type-token ratio (MATTR). *Journal of Quantitative Linguistics* 17(2), 94–100.
- Cramér, H. (1946). *Mathematical Methods of Statistics*. Princeton: Princeton University Press.
- Davison, A. C. & Hinkley, D. V. (1997). *Bootstrap Methods and their Application*. Cambridge: Cambridge University Press.
- Daille, B. (1994). *Approche mixte pour l'extraction automatique de terminologie : statistiques lexicales et filtres linguistiques*. Doctoral thesis, Université Paris 7.
- Dugast, D. (1979). *Vocabulaire et stylistique. I: Théâtre et dialogue*. Geneva: Slatkine.
- Dunn, O. J. (1961). Multiple comparisons among means. *Journal of the American Statistical Association* 56(293), 52–64.
- Dunning, T. (1993). Accurate methods for the statistics of surprise and coincidence. *Computational Linguistics* 19(1), 61–74.
- Egbert, J. & Biber, D. (2019). Incorporating text dispersion into keyword analyses. *Corpora* 14(1), 77–104.
- Evert, S. (2008). Corpora and collocations. In A. Lüdeling & M. Kytö (eds), *Corpus Linguistics: An International Handbook*, vol. 2, 1212–1248. Berlin: Mouton de Gruyter.
- Fisher, R. A. (1922). On the interpretation of χ² from contingency tables, and the calculation of P. *Journal of the Royal Statistical Society* 85(1), 87–94.
- Gabrielatos, C. & Marchi, A. (2012). Keyness: Appropriate metrics and practical issues. Paper presented at CADS International Conference 2012, University of Bologna.
- Gabrielatos, C., McEnery, T., Diggle, P. J. & Baker, P. (2012). The peaks and troughs of corpus-based contextual analysis. *International Journal of Corpus Linguistics* 17(2), 151–175.
- Garwood, F. (1936). Fiducial limits for the Poisson distribution. *Biometrika* 28(3–4), 437–442.
- Graubard, B. I. & Korn, E. L. (1987). Choice of column scores for testing independence in ordered 2 × K contingency tables. *Biometrics* 43(2), 471–476.
- Gries, S. Th. (2008). Dispersions and adjusted frequencies in corpora. *International Journal of Corpus Linguistics* 13(4), 403–437.
- Hardie, A. (2014). Log Ratio – an informal introduction. ESRC Centre for Corpus Approaches to Social Science (CASS), Lancaster University [blog post].
- Hope, A. C. A. (1968). A simplified Monte Carlo significance test procedure. *Journal of the Royal Statistical Society B* 30(3), 582–598.
- Hunston, S. & Francis, G. (2000). *Pattern Grammar: A Corpus-Driven Approach to the Lexical Grammar of English*. Amsterdam: John Benjamins.
- Jaccard, P. (1912). The distribution of the flora in the alpine zone. *New Phytologist* 11(2), 37–50.
- Janssen, A. (1997). Studentized permutation tests for non-i.i.d. hypotheses and the generalized Behrens-Fisher problem. *Statistics & Probability Letters* 36(1), 9–21.
- Kendall, M. G. (1938). A new measure of rank correlation. *Biometrika* 30(1–2), 81–93.
- Kerby, D. S. (2014). The simple difference formula: An approach to teaching nonparametric correlation. *Comprehensive Psychology* 3, 11.IT.3.1.
- Kilgarriff, A. (2009). Simple maths for keywords. In *Proceedings of the Corpus Linguistics Conference 2009*, University of Liverpool.
- Kish, L. (1965). *Survey Sampling*. New York: Wiley.
- Krejcie, R. V. & Morgan, D. W. (1970). Determining sample size for research activities. *Educational and Psychological Measurement* 30(3), 607–610.
- Krippendorff, K. (2004). *Content Analysis: An Introduction to Its Methodology* (2nd ed.). Thousand Oaks: Sage.
- Kruskal, W. H. & Wallis, W. A. (1952). Use of ranks in one-criterion variance analysis. *Journal of the American Statistical Association* 47(260), 583–621.
- Levy, O., Goldberg, Y. & Dagan, I. (2015). Improving distributional similarity with lessons learned from word embeddings. *Transactions of the Association for Computational Linguistics* 3, 211–225.
- Lijffijt, J. & Gries, S. Th. (2012). Correction to Stefan Th. Gries' "Dispersions and adjusted frequencies in corpora". *International Journal of Corpus Linguistics* 17(1), 147–149.
- Lijffijt, J., Nevalainen, T., Säily, T., Papapetrou, P., Puolamäki, K. & Mannila, H. (2016). Significance testing of word frequencies in corpora. *Digital Scholarship in the Humanities* 31(2), 374–397.
- Mann, H. B. (1945). Nonparametric tests against trend. *Econometrica* 13(3), 245–259.
- Mann, H. B. & Whitney, D. R. (1947). On a test of whether one of two random variables is stochastically larger than the other. *Annals of Mathematical Statistics* 18(1), 50–60.
- McEnery, T., Brezina, V. & Baker, H. (2019). Usage Fluctuation Analysis: A new way of analysing shifts in historical discourse. *International Journal of Corpus Linguistics* 24(4), 413–444.
- Mohammad, S. M. & Turney, P. D. (2013). Crowdsourcing a word–emotion association lexicon. *Computational Intelligence* 29(3), 436–465.
- Newcombe, R. G. (1998). Two-sided confidence intervals for the single proportion: Comparison of seven methods. *Statistics in Medicine* 17(8), 857–872.
- Pearson, K. (1900). On the criterion that a given system of deviations from the probable in the case of a correlated system of variables is such that it can be reasonably supposed to have arisen from random sampling. *Philosophical Magazine* (5th series) 50(302), 157–175.
- Phipson, B. & Smyth, G. K. (2010). Permutation p-values should never be zero: Calculating exact p-values when permutations are randomly drawn. *Statistical Applications in Genetics and Molecular Biology* 9(1), article 39.
- Raftery, A. E. (1995). Bayesian model selection in social research. *Sociological Methodology* 25, 111–163.
- Rayson, P. & Garside, R. (2000). Comparing corpora using frequency profiling. In *Proceedings of the Workshop on Comparing Corpora*, 38th Annual Meeting of the ACL, Hong Kong, 1–6.
- Ren, S., Lai, H., Tong, W., Aminzadeh, M., Hou, X. & Lai, S. (2010). Nonparametric bootstrapping for hierarchical data. *Journal of Applied Statistics* 37(9), 1487–1498.
- Rothman, K. J., Greenland, S. & Lash, T. L. (2008). *Modern Epidemiology* (3rd ed.). Philadelphia: Lippincott Williams & Wilkins.
- Rychlý, P. (2008). A lexicographer-friendly association score. In *Proceedings of Recent Advances in Slavonic Natural Language Processing (RASLAN 2008)*, Brno: Masaryk University, 6–9.
- Savický, P. & Hlaváčová, J. (2002). Measures of word commonness. *Journal of Quantitative Linguistics* 9(3), 215–231.
- Schmid, H.-J. (2000). *English Abstract Nouns as Conceptual Shells: From Corpus to Cognition*. Berlin: Mouton de Gruyter.
- Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau. *Journal of the American Statistical Association* 63(324), 1379–1389.
- Spearman, C. (1904). The proof and measurement of association between two things. *American Journal of Psychology* 15(1), 72–101.
- Theil, H. (1950). A rank-invariant method of linear and polynomial regression analysis, I, II, III. *Proceedings of the Koninklijke Nederlandse Akademie van Wetenschappen* 53, 386–392, 521–525, 1397–1412.
- Thompson, S. K. (1987). Sample size for estimating multinomial proportions. *The American Statistician* 41(1), 42–46.
- Tomczak, M. & Tomczak, E. (2014). The need to report effect size estimates revisited. An overview of some recommended measures of effect size. *Trends in Sport Sciences* 1(21), 19–25.
- Turney, P. D. & Pantel, P. (2010). From frequency to meaning: Vector space models of semantics. *Journal of Artificial Intelligence Research* 37, 141–188.
- Tweedie, F. J. & Baayen, R. H. (1998). How variable may a constant be? Measures of lexical richness in perspective. *Computers and the Humanities* 32(5), 323–352.
- Welch, B. L. (1947). The generalization of "Student's" problem when several different population variances are involved. *Biometrika* 34(1–2), 28–35.
- Wilson, A. (2013). Embracing Bayes factors for key item analysis in corpus linguistics. In M. Bieswanger & A. Koll-Stobbe (eds), *New Approaches to the Study of Linguistic Variability*, 3–11. Frankfurt am Main: Peter Lang.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *Journal of the American Statistical Association* 22(158), 209–212.
