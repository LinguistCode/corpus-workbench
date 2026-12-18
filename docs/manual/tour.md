# A guided tour

This chapter shows the main parts of the window and walks through a first analysis with the demo
corpus. It takes about ten minutes.

## The demo corpus

The application comes with a small corpus of US presidential speeches: 83 speeches by George W.
Bush and Barack Obama, 222,252 tokens. It contains 5 speeches per president and year (Bush
2001–2008, Obama 2009–2016), drawn at random with a fixed seed from a larger corpus of 3,326
speeches, plus Obama's 3 speeches of January 2017. It was annotated with spaCy's English model
`en_core_web_sm` 3.8.0. Each document has three attributes: `president`, `year` and `date`, and
two subcorpora are defined, *president: Bush* and *president: Obama*.

The demo corpus is meant for learning the tools. Its size is too small for most real studies: 40
or so speeches per president give little power to the tests of [Compare groups](compare-groups.md).
You can delete it on the **Corpora** page; it does not come back.

## The window

![The dashboard of the demo corpus](../../app/static/manual/img/dashboard.webp)

**The top bar** is always visible.

![The top bar](../../app/static/manual/img/topbar.webp)

- The **corpus selector** (left) switches between your corpora and shows the size of the current
  one in tokens. Each corpus keeps its own subcorpora, metadata settings and coding projects.
- **Subcorpus** restricts most tools to a part of the corpus; **+** creates one (see [Subcorpora](subcorpora.md)).
  It applies to Concordance, Frequency, Collocations, Compare groups, Over time, Patterns,
  Lexical diversity, Lexicons and Similar words. Keywords has its own focus and reference.
- **per … / tokens** sets the base of relative frequencies (per million, 100,000 or 10,000) and the
  units they are counted in: all tokens, words without punctuation, or letter-only words (see
  [Settings](settings.md)).
- **Help** (right) opens this manual.

**The sidebar** lists the tools in three groups: *Search* (Concordance, Frequency, Word list,
Collocations, Patterns, Coding), *Compare* (Keywords, Compare groups, Correspondence analysis, Over
time, Lexical diversity, Lexicons, Similar words) and *Corpus* (Subcorpora, Duplicates, Corpus info, Corpora, Settings). It shows
its full labels on the dashboard only: on the other pages it keeps the icons, each with a short
name under it (hover one for its full name), to leave the width to the results. **Settings** stays at
the bottom of the sidebar, also when a short window makes the sidebar scroll. A click on the app's icon, at the top left, opens it in
full over the page; it closes when you choose a page or click elsewhere. On a narrow window it
folds into the app's icon on every page. The pages use the whole width of the window.

**The dashboard** sums up the corpus (tokens, words, documents, sentences, subcorpora), links to
every tool, and lists your **recent searches**: click one to run it again.

> [!TIP]
> The current query is shared by Concordance, Frequency, Collocations, Compare groups and Over
> time. Search once in the concordance, then open any of these pages: it runs on the same query,
> subcorpus and filter. Each of these pages also has a query bar at the top to change the query.

## A first analysis

The question: do Bush and Obama talk about *freedom* in the same way and as often?

1. **Search.** Open **Concordance**, type `freedom` and press **Enter**. The simple query finds the
   word forms and lemmas *freedom* and *freedoms*, in any case: 276 hits, 1,241.83 per million
   tokens, in 38 of the 83 documents. Click a word in the middle column to read it in a wider
   context.
2. **Distribution.** Click **Frequency** in the toolbar and choose *by President*. Bush uses
   *freedom* 237 times (2,061 per million), Obama 39 times (364 per million). The goodness-of-fit
   test says that the difference from an even distribution is far beyond chance (χ² = 128.8,
   df = 1), and the dispersion measures warn that the hits are concentrated in few documents
   (DP = 0.52).
3. **Is the difference robust?** Click **Compare groups**. At token level the log-likelihood test
   is very significant, but token-level tests treat every occurrence as independent. The
   text-level tests (one value per speech) are the relevant ones: with 40 and 43 speeches, the
   Mann-Whitney test (rank-biserial r = 0.63) and the permutation test (p = .0005 with 2,000
   relabellings, the smallest possible value) both find a significant difference.
4. **What does freedom co-occur with?** Open **Collocations**: sorted by logDice, the strongest
   collocates are *love*, *cause*, *gift*, *live*, *fight*, *defend*, *spread*… Switch to **By group** to see which collocates are typical of each
   president.
5. **When?** Open **Over time** and choose *Year* as time axis: the frequency of *freedom* peaks
   above the trend in 2002 and 2005, and the trend over the years is downward (Kendall's
   τ = −0.36, p = .04, over 17 years).
6. **Characteristic vocabulary.** Open **Keywords**, choose *president: Obama* as focus and
   *president: Bush* as reference, and click **Go** to list the words that Obama uses
   significantly more often than Bush.

Each step is explained in detail in the chapter on the tool.

## Getting help

- **Help**, at the right of the top bar, shows this manual, with a search field.
- Most options show an explanation when you hover over them.
- Error messages appear in red at the top of the page. They say what to change (for example, a
  CQL syntax error and where it is).
