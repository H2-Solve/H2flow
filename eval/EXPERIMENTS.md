# Retrieval experiments

What we tried for ranking, with the numbers, so nobody repeats the same experiments.

**Setup.** Calculus Volume 1 (55 modules, 1,607 chunks) loaded with the parser and analyzer in this branch.
`hit@k` is the number of questions where an expected module appears in the top k results; `MRR` is the mean
reciprocal rank (1.0 = right module always first). Questions: `eval/questions.json` (27, used for tuning) and
`eval/holdout.json` (9, kept apart). Expected modules were chosen from the book's outline (`--outline`), not
from search results, and are judgment calls.

Reproduce:

```
python -m search.evaluate --save eval/baseline.json
python -m search.evaluate --fields "text^3,section" --baseline eval/baseline.json
python -m search.evaluate --demote 0.5 --baseline eval/baseline.json
python -m search.evaluate --questions eval/holdout.json
```

## Current set (27 tuning questions)

| Search | hit@1 | hit@3 | hit@5 | MRR |
| --- | --- | --- | --- | --- |
| text only (default) | 20 | 24 | 24 | 0.80 |
| text only, demote Exercises/Glossary x0.5 | 19 | 23 | 24 | 0.77 |
| text only, demote Exercises/Glossary x0.2 | 19 | 23 | 24 | 0.77 |
| `text^3,section` | 18 | 25 | 25 | 0.78 |

Holdout (9 questions), text only: hit@1 4, hit@3 5, hit@5 6, MRR 0.51. Variants were not run on the holdout
because none beat the default.

## Earlier set (13 questions)

| Search | hit@1 | hit@3 | hit@5 | MRR |
| --- | --- | --- | --- | --- |
| text only, before the math analyzer | 10 | 12 | 12 | 0.83 |
| text only, with the math analyzer (`x^2` indexed as "x squared") | 11 | 13 | 13 | 0.91 |
| `text,section` | 11 | 12 | 12 | 0.88 |
| `text,section^2` | 10 | 10 | 11 | 0.79 |
| `text,section^3,title^2,chapter` | 10 | 10 | 10 | 0.77 |
| `text,section^2`, best_fields | 9 | 9 | 9 | 0.69 |

## What we learned

- The math analyzer was the one clear win: a plain `x^2` is now found by "x squared".
- Searching `section`, `title` or `chapter` too does not beat plain text matching. Those fields are short, so
  generic query words ("derivative", "function") pull in the wrong sections.
- Demoting `Exercises`/`Glossary` chunks fixed "limit as x goes to infinity" but lost "water level rising as a
  tank fills", whose only match in the right module was an exercise chunk.
- The remaining misses are semantic ("find dy/dx when x and y are mixed together" should find implicit
  differentiation; "how are derivatives and integrals related" should find the Fundamental Theorem). Keyword
  tweaks will not fix these; the next step is embeddings, combined with keyword search.
- Caveats: small question sets, and one question moving is 1/27. Treat differences of one or two questions as noise.

## Multi-book index (20,954 chunks: calculus, college algebra, prealgebra without healthcare, statistics)

All questions are about calculus; expected modules are in Volume 1.

| Search | tuning hit@1 | hit@3 | hit@5 | MRR | holdout hit@1 | hit@3 | hit@5 | MRR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Volume 1 only index (old parser) | 20 | 24 | 24 | 0.80 | 4 | 5 | 6 | 0.51 |
| calculus volumes 1-3, no filter | 17 | 21 | 22 | 0.70 | 2 | 5 | 6 | 0.38 |
| + college algebra, no filter | 15 | 18 | 20 | 0.62 | | | | |
| + prealgebra and statistics, no filter | 14 | 17 | 20 | 0.59 | | | | |
| all books, filter `calculus-volume-1` | 19 | 21 | 25 | 0.77 | 4 | 6 | 8 | 0.57 |
| same, demote Exercises/Glossary x0.5 | 17 | 21 | 24 | 0.72 | | | | |

- With the book filter, the larger index scores about the same as the original, so the parser, table, symbol
  and books-list changes did not hurt retrieval.
- Without a filter, scores fall as books are added: other books have competing passages for the same words.
  Search should be scoped to a book (`get_documents(..., book=...)`).
- Demoting Exercises/Glossary still does not help.

## Per-question book scoping (57 tuning, 23 holdout questions across 5 books)

Each question searches its own book. Text-only default.

| Book | tuning hit@1 | hit@3 | MRR | holdout hit@1 | hit@3 | MRR |
| --- | --- | --- | --- | --- | --- | --- |
| all | 41/57 | 46/57 | 0.79 | 13/23 | 17/23 | 0.67 |
| calculus-volume-1 | 19/27 | 21/27 | 0.77 | 4/9 | 6/9 | 0.57 |
| algebra-and-trigonometry-2e | 8/12 | 10/12 | 0.76 | 3/4 | 3/4 | 0.80 |
| precalculus-2e | 4/4 | 4/4 | 1.00 | 1/2 | 1/2 | 0.60 |
| prealgebra-2e | 6/6 | 6/6 | 1.00 | 2/3 | 3/3 | 0.83 |
| introductory-statistics-2e | 4/8 | 5/8 | 0.62 | 3/5 | 4/5 | 0.70 |

- Remaining misses are mostly meaning gaps ("two unknowns" vs "variables", "three groups" vs ANOVA).
- Statistics results are crowded by `Homework` exercise sets and back-of-book practice-test solutions.

Demoting Exercises/Glossary/Homework: fixes one statistics question, loses four others, MRR 0.79 → 0.77. Keep it off.