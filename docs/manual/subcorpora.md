# Subcorpora

A subcorpus is a part of the corpus defined by document metadata: the speeches of one president,
the novels published between 1850 and 1870, the chapters of a given author. Subcorpora restrict
searches and analyses, and serve as focus and reference in [Keywords](keywords.md) and as groups in
[Compare groups](compare-groups.md), [Collocations › By group](collocations.md#by-group) and
[Lexical diversity](lexical-diversity.md).

![The Subcorpora page](../../app/static/manual/img/subcorpora.webp)

## Creating a subcorpus

1. Open **Subcorpora** (sidebar).
2. In **New subcorpus**, type a **Name**.
3. For each attribute that should restrict the subcorpus:
   - category attributes: tick the values to keep;
   - numeric attributes and dates by year: give a range **from … to …** (both ends included; either
     can be left empty);
   - dates by month or day are not offered: use their `year` attribute, or define the range in a
     CQL query with `within <doc date="…"/>` (see [CQL](cql.md#metadata)).
4. Click **Save**.

A document belongs to the subcorpus when it matches **every** attribute you set (a logical *and*
between attributes); within one attribute, the ticked values are alternatives (*or*). Attributes
left empty are ignored. The table on the left lists the subcorpora with their numbers of documents
and tokens and their definition.

**One subcorpus per value.** Below the table, **Create one subcorpus per value of** *attribute*
creates, in one click, a subcorpus for each value (named *president: Bush*, *president: Obama*…).

To **edit** a subcorpus, click its name in the table, change it and click **Save**; **Reset**
empties the form. To **delete** it, click the button at the end of its row.

## Using a subcorpus

- **The top bar.** The **Subcorpus** selector applies to Concordance, Frequency, Collocations,
  Patterns, Compare groups, Over time, Lexical diversity, Lexicons and Similar words. The choice is
  remembered for each corpus.
- **The concordance form.** **Advanced › Text types › Search in** sets the same selector.
- **Keywords** has its own **Focus corpus** and **Reference corpus** selectors.
- **Groups.** In Compare groups, Collocations › By group and Lexical diversity, **Groups ›
  chosen subcorpora…** lets you tick the subcorpora to compare.

Relative frequencies are always computed on the size of the subcorpus searched (in the counting
unit chosen in the top bar), not on the size of the whole corpus.

## Points to know

- Subcorpora are defined by metadata, not by document numbers: they are kept when the corpus is
  rebuilt, and they follow changes in the documents (a document added to the folder with a matching
  attribute joins the subcorpus).
- A subcorpus that matches no document is saved, with a warning.
- Documents excluded on the [Duplicates](duplicates.md) page are left out of every subcorpus too.
- Subcorpora used as groups should not overlap. [Compare groups](compare-groups.md) warns when
  documents belong to more than one group, because its tests assume independent groups.
