# Similar words

## What it does

**Similar words** is a distributional thesaurus built from your corpus: it lists the words whose
contexts are most like those of a given lemma. Words that occur with the same neighbours
(*freedom* and *liberty* both *spread*, are *defended*, go with *peace* and *democracy*) get a high
similarity. With **Compare by**, a separate model is built for each group of documents, which shows
how the neighbourhood of a word differs between groups.

## When to use it

- To find near-synonyms, related words and co-hyponyms of a word *as used in your corpus*, for
  instance to complete a word list in [Lexicons](lexicons.md).
- To compare what a word is associated with in two text types or periods (*freedom* for Bush and
  for Obama).

## Step by step

1. Open **Similar words**, type a lemma.
2. Choose **As** (a part of speech, or *any*), **Compare by** (none, an attribute with at most 12
   values, or *chosen subcorpora…*), the **Window**, the **Min. frequency** and how many words to **Show** (5–200, default 30).
3. Click **Go**. Hover a word for the collocates it shares with the lemma; click it to make it the
   new lemma.

![Words similar to freedom, by president](../../app/static/manual/img/similar-words.webp)

## Options

| Option | Meaning |
|---|---|
| **As** | the part of speech of the lemma: noun, verb, adjective, adverb, or *any* (then its most frequent part of speech). The similar words can be of any part of speech |
| **Window ±** | the number of content words on each side counted as context: 2, 3, 4 (default) or 5, within the sentence |
| **Min. frequency** | words and contexts rarer than this in the selection (or the group) are left out (default 10) |
| **Show** | the number of similar words listed |

## Reading the results

For each group (or the whole selection), a ranked list of words with their part of speech and cosine
similarity (0 to 1). Above each list, a line gives the frequency of the lemma, the number of content
words in the selection (or group) and the lemma's strongest contexts. With groups, words in **bold**
appear in that group's list only.

In the demo corpus (window 4, minimum frequency 10), the nouns most similar to *freedom* are
*liberty* (0.48), *peace*, *democracy*, *free* (adjective), *human*, *right*, *spread* (verb) and
*world*. By president (minimum frequency 5), Bush's list starts with *liberty, peace, democracy,
free, value*, Obama's with *right, human, universal, individual, dignity*, which suggests an
emphasis on human rights, to be checked in the concordance. With only 39 occurrences of
*freedom* in Obama's speeches, his list is much noisier, which is the main limit of this tool on
small corpora.

## How it works

**Tokens.** Only content words made of letters are kept: nouns and proper nouns (counted together
as N), verbs (V), adjectives (ADJ) and adverbs (ADV). Each is represented by its lowercased lemma
and its part-of-speech class.

**Counts.** For each target word $w$ (lemma × part of speech, frequency ≥ minimum) and context
lemma $c$ (frequency ≥ minimum; at most the 20,000 most frequent), $n(w,c)$ counts how often $c$
occurs within ±window content words of $w$ in the same sentence.

**Weights.** Positive pointwise mutual information with context-distribution smoothing
([Levy, Goldberg & Dagan 2015](references.md#levy2015)):

$$\text{PPMI}_\alpha(w,c) = \max\left(0,\ \ln\frac{P(c \mid w)}{P_\alpha(c)}\right), \qquad P(c \mid w) = \frac{n(w,c)}{\sum_{c'} n(w,c')}, \qquad P_\alpha(c) = \frac{n(c)^\alpha}{\sum_{c'} n(c')^\alpha}$$

with $\alpha = 0.75$ and $n(c) = \sum_w n(w,c)$.

**Similarity.** The cosine of the PPMI vectors of two words
([Turney & Pantel 2010](references.md#turney2010)):

$$\cos(u, v) = \frac{\sum_c u_c v_c}{\sqrt{\sum_c u_c^2}\sqrt{\sum_c v_c^2}}$$

The shared collocates shown on hover are the six contexts with the largest product $u_c v_c$.

This is a count-based model of the kind described by [Turney & Pantel (2010)](references.md#turney2010),
in the tradition of distributional thesauri such as [Lin (1998)](references.md#lin1998) and Sketch
Engine's thesaurus ([Rychlý & Kilgarriff 2007](references.md#rychly2007)), which uses grammatical
relations instead of a window.

## Limits and pitfalls

- **Similarity is not synonymy.** Antonyms and co-hyponyms share contexts (*fear / hope*,
  *terror / violence*) and score high too.
- **Small corpora give noisy lists.** Under about a million words per group, many neighbours share
  only a few contexts: raise the minimum frequency, and check the shared collocates on hover.
- **The model depends on lemmatisation and tagging**: a mistagged word is a different target.
- **Groups are modelled independently**, so similarity values are not comparable across groups;
  compare the rankings.
