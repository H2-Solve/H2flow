# Results: does H2flow beat the model it is built on?

**Not yet.** On both datasets the full system scores well below the raw model:

- **MATH-500:** 26.9% against 71.2% for the raw model, 44 points lower.
- **Calculus v1:** 66.7% against 100%.

Retrieval on its own (`rag`) also costs accuracy on MATH-500, about 7 points. The largest cause of the `full` loss (61% of the problems it broke) is that the SymPy check overrules the model even when the SymPy answer is wrong. On MATH-500, 359 attempts reached the correct answer and the system threw it away.

**A redesign prototype closes the gap to the raw model.** Letting the model answer first, with SymPy only labelling the answer, scored 72.8% on MATH-500 (unofficial, one seed). That matches the raw model but does not clearly beat it. See [the prototype](#prototype-solve-first-check-second).

**On harder calculus, the raw model scores 56.5%** (`calculus_v2`, 200 problems, unofficial). An experimental solve-first version of the application gives the same answers, and its `verified` label was right 29 times out of 29. H2flow as it is on `main` has not been run on this set. See [harder calculus](#harder-calculus-calculus_v2).

**Giving the model textbook passages again, with a better prompt, does not raise accuracy.** With the rebuilt index it scores 54.0% on `calculus_v2` (56.5% without passages) and 70.2% on 400 held-out MATH-500 problems (also 70.2% without). It clearly beats the old RAG prompt (46.5% and 62.2%). See [RAG back in](#rag-back-in-passages-in-the-answer-prompt).

These are measurements of the system code on `main` at `5fcc477` (`RAG/main.py`, `verification.py`). The harness ran that code unchanged; see [README.md](README.md#the-rag-and-full-arms).

## Headline numbers

`gemma3:4b`. The `base` arm ran at temperature 0, which is also the temperature `rag()` uses. Grading is Math-Verify on extracted answers (`report --grading extracted`, see [README.md](README.md#answer-extraction)). The 95% CIs bootstrap over problems.

| Dataset | Arm | Problems × seeds | Accuracy | 95% CI | vs `base` | Fixed / broken | McNemar p | Calls | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MATH-500 | `base` | 500 × 1 | **71.2** | 67.2–75.2 | | | | 1.00 | 13.9 s |
| MATH-500 | `rag` | 500 × 1 | **64.4** | 60.2–68.6 | −6.8 (−10.4 to −3.4) | 25 / 59 | < 0.001 | 1.00 | 7.6 s |
| MATH-500 | `full` | 500 × 3 | **26.9** ± 0.4 | 23.1–30.9 | −44.3 (−49.0 to −39.7) | 12 / 231 | < 0.001 | 2.54 | 14.6 s |
| Calculus v1 | `base` | 27 × 1 | **100.0** | 100–100 | | | | 1.00 | 4.8 s |
| Calculus v1 | `rag` | 27 × 1 | **92.6** | 81.5–100 | −7.4 | 0 / 2 | 0.50 | 1.00 | 3.7 s |
| Calculus v1 | `full` | 27 × 3 | **66.7** ± 0.0 | 48.1–85.2 | −33.3 (−51.9 to −14.8) | 0 / 9 | 0.004 | 2.26 | 6.2 s |

For `full`, fixed and broken are decided by the majority of its 3 seeds. Strict grading, without extraction, gives the same picture: MATH-500 `rag` 63.2 and `full` 26.7; calculus `rag` 70.4 and `full` 66.7. The full reports are in [results/math500-base-rag-full-gemma3-4b.md](results/math500-base-rag-full-gemma3-4b.md) and [results/calculus-base-rag-full-gemma3-4b.md](results/calculus-base-rag-full-gemma3-4b.md).

**How to read it**
- **MATH-500 is mostly not calculus.** It tests whether H2flow's tools *hurt* on general problems, and they do.
- **Calculus v1 is at ceiling for `base`.** The raw model solves all 27 problems, so this set can only show harm. Whether the system *helps* in its own domain is still unmeasured: `full` has not been run on the harder [`calculus_v2`](#harder-calculus-calculus_v2).
- **Gains and losses are one-sided.** `full` broke 19 times as many MATH-500 problems as it fixed (231 against 12), and it fixed nothing on calculus.

## Why `full` loses

Every `full` attempt ends on one of these routes:

| Route | Meaning | MATH-500 attempts (of 1500) | Correct | Calculus attempts (of 81) |
| --- | --- | --- | --- | --- |
| `unsupported` | The intent model found no formula, so the system gives a plain RAG answer | 645 | 297 (46%); `base` solves the same problems 57% of the time | 0 |
| `unverified` | The model's answer disagreed with SymPy on all 3 tries, so the system returns no answer | **497** | 0 | 15 |
| `sympy_error` | SymPy crashed on the extracted intent, so the system returns no answer | **201** | 0 | 12 |
| `verified` | The model's answer matched SymPy | 151 | 107 (71%; strict grading 105) | 54 (all correct) |
| `solver_error` | The prompt was longer than the 8192-token context | 6 | 0 | 0 |

In the paired comparison, the 231 MATH-500 problems `full` broke fall on these routes: 141 `unverified`, 48 `sympy_error`, 34 `unsupported`, 7 `verified`, 1 `solver_error` (each problem's most common route over its 3 seeds).

### 1. Correct answers are thrown away (`unverified`, 497 attempts)

| Who was right? | Attempts (of 497) |
| --- | --- |
| The model's own final answer matched the gold answer | **359** |
| The SymPy "truth" it was checked against was wrong | **488** |

The 359 attempts cover 136 different problems. In 87 of them the response's `FINAL_ANSWER` line was not in exact capitals, which the system accepts. Answers are read from the last of the 3 tries. Most of the time the system therefore rejected a correct answer because of a wrong check. The cause is **intent extraction**: word problems don't reduce to one SymPy call, so the intent model writes down the wrong expression:

| Problem | Extracted intent | SymPy "truth" | Model's answer (correct) |
| --- | --- | --- | --- |
| `number_theory/572`: divisors of 196 | `evaluate 196` | 196 | 9 |
| `number_theory/515` | `solve x**3` | [0] | 27 |
| `algebra/2584` | `evaluate 3*x - 2/(x - 2)` | −11/2 | 14/3 |
| `geometry/248` | `evaluate pi*r**2*h` | `pi*h*r**2` | 5 |

The intent model also invented 16 operations that SymPy doesn't support, such as `gcd`, `minimize`, `rotate` and `probability`, in 63 attempts.

**Calculus shows the same thing.** `der-01`, `app-02`, `app-04`, `app-05` and `app-06` fail like this on every seed on this machine. They also fail on every seed on the previous one, except that `app-05` seed 2 there was "verified" with a wrong answer.

### 2. SymPy crashes on malformed intents (`sympy_error`, 201 attempts)

| Cause | Attempts | Example |
| --- | --- | --- |
| The expression is not valid Python/SymPy syntax (`SyntaxError`) | 151 | an equation with `=`: `z**4 + z**2 + 1 = 0` |
| Wrong types (`TypeError`) | 30 | `1 - 2 + 3 - ... + 99 - 100` |
| Not a single expression, such as a tuple or inequality (`AttributeError`) | 14 | `sqrt(0**2 + 3**2), atan(3/0)` |
| Unreadable text (`TokenError`) | 6 | `1 / cos(10**") + ...` |

**Calculus:** `lim-02`, `lim-04` and `lim-06` put the limit point in `upper_bound`, so `verification.py` receives `None`. `app-01` puts `integrate(...)` inside the expression.

### 3. Wrong answers are "verified" (44 attempts)

On the `verified` route, at least 43 SymPy "truths" were themselves wrong. The prompt tells the model its work "MUST lead to this exact result", which pushes it towards the wrong answer, and the system marks that answer **verified**. Strict grading counts 46 wrong attempts. The 2 extra are `prealgebra/65` (seeds 0 and 2): the system's final answer was `21420*N`, which is wrong, but the response also states the correct value, 6, and extracted grading accepts that. This is the most harmful failure, because the user sees a confident, checked, wrong answer. The previous machine's calculus run had one such case (`app-05` seed 2).

### 4. Context overflow (6 attempts)

Two `intermediate_algebra` problems hit the 8192-token context on every seed. This is minor.

### What a simple fix would recover

Suppose the system returned the model's own final answer when verification fails, instead of returning nothing. Grading the existing `unverified` responses that way puts `full` at about **51%** on MATH-500. This is a rough estimate, not a run: it uses each attempt's last try, made after the model had been told the wrong SymPy answer and given retry feedback. It is still 20 points below `base`, because of the crashes, the verified-but-wrong answers and the weaker `unsupported` route.

## Why `rag` loses on MATH-500

These two patterns go with the loss. Neither has been tested as its cause.

1. **Its answers are shorter.** The RAG prompt asks for a 1–2 sentence explanation per step. On the 470 problems where neither arm was cut off or failed, responses average 473 tokens against 855 for `base`. Accuracy (extracted grading) drops most on hard problems and counting:

   | | `base` | `rag` |
   | --- | --- | --- |
   | Level 1 | 95.3 | 88.4 |
   | Level 5 | 45.5 | 34.3 |
   | Counting & Probability | 76.3 | 52.6 |

2. **It sometimes gives no answer.** The index holds only calculus textbooks. 29 of 500 `rag` responses state no final answer, and nearly all of them say the context doesn't cover the question; `base` solved 13 of those problems. In `full`, the extractor found no answer in 69 of the 645 `unsupported` attempts (these were not read by hand).

**Calculus:** `rag` misses `lim-04` and `lim-06` on both machines. On this machine it gives no answer to either, saying the context doesn't cover them. Strict grading marked `lim-04` correct here by mistake; extracted grading marks it wrong.

## Prototype: solve first, check second

**This is an unofficial result.** It tests a redesign as a separate benchmark arm. The application code was not changed for this run.

**Returning the model's own answer brings accuracy back to about the raw model's level.** On MATH-500 the prototype (`solve_first`) scored 72.8%, against 26.9% for `full`. It does not clearly beat the raw model (71.2%).

How it works:

1. The model answers alone, with the same prompt and settings as `base`.
2. H2flow's intent extraction and SymPy solve the problem separately. The model never sees SymPy's result.
3. The model's answer is always returned. SymPy only adds a label: `verified`, `disagree` or `unchecked`.

Retrieval is left out. In this design it would only explain an answer that is already fixed, so it could not change accuracy.

### Accuracy on MATH-500

All 500 problems, 1 seed, extracted grading. The prototype's 95% CI is 69.0–76.6.

| Compared with | Its accuracy | `solve_first` minus it (95% CI) | Fixed / broken | McNemar p |
| --- | --- | --- | --- | --- |
| `base` | 71.2 | +1.6 (−0.6 to +3.8) | 21 / 13 | 0.23 |
| `rag` | 64.4 | +8.4 (+5.0 to +11.8) | 62 / 20 | < 0.001 |
| `full` | 26.9 | +45.9 (+41.3 to +50.5) | 235 / 8 | < 0.001 |

- **The 1.6-point lead over `base` is probably noise.** The answering step is the same, and SymPy cannot change the answer.
- **Cost:** 1.96 model calls and 14.2 s per problem, about 1.0 s of it for the check.
- **No attempt ended in an error.** 19 answers were cut off at the token limit, against 27 for `base`.

### Smaller runs with a fresh `base`

These used the same machine and Ollama version for both arms. The 100 MATH-500 problems are 20 per level, so they are easier than the full set.

| Set | `solve_first` | Fresh `base` | Earlier `full` |
| --- | --- | --- | --- |
| Calculus v1 (27) | 100.0 | 100.0 | 66.7 |
| MATH-500 sample (100) | 83.0 | 83.0 | 31.7 |

### How good are the labels?

The label never uses the gold answer. It does use the same answer-matching tool as the grader, so a parsing mistake could affect both.

| Label | Meaning | MATH-500 (500) | Right | Calculus (27) | Right |
| --- | --- | --- | --- | --- | --- |
| `verified` | SymPy agrees | 40 | 38 (95%, CI 83–99) | 18 | 18 |
| `disagree` | SymPy got something else | 141 | 125 (89%) | 5 | 5 |
| `unchecked` | SymPy could not help | 319 | 201 (63%) | 4 | 4 |

- **`verified` is usually right, but rare.** It covers 8% of MATH-500 answers. `full` marked 151 attempts `verified`, and 107 (71%) were right under this grading. The two labels cover different problems, so this is a rough comparison.
- **Both wrong `verified` answers came from misread problems.** In `algebra/1837` and `prealgebra/1733`, SymPy solved the wrong expression and the model gave the matching wrong answer.
- **`disagree` is not a useful warning.** The model was right 89% of the time. In the 16 cases it got wrong, SymPy was right once (`algebra/2159`).
- **Why answers go `unchecked`:** 186 were marked unsupported by intent extraction, 47 had an expression SymPy could not read (`SyntaxError`), 33 gave no usable list of solutions, 19 were cut off, and 34 had other causes.

### Limits of this result

- **One seed,** and the prototype code was not committed when it ran (`6ba1b85` with local changes).
- **Different Ollama version:** 0.40.19, against 0.40.18 for the other arms. Only 104 of the 500 answers match the earlier `base` run word for word.
- **No fresh `base` run on all 500 problems.** The small runs above are the only same-version comparison.
- **Runs do not repeat exactly, even at temperature 0.** Two `solve_first` runs of the 100-problem sample gave 89 identical answers and 95 identical labels. The same 83 were right both times.

Run folders: `proto-math500-solve_first`, `proto-{calculus,math500_subset100}-{base,solve_first}`. Code: [arms/solve_first.py](arms/solve_first.py).

```bash
python -m benchmarking.run --arm solve_first --dataset math500 --temperature 0 --seeds 0
```

## Harder calculus: `calculus_v2`

**This is an unofficial result** (one seed, local code changes).

**The raw model scores 113 of 200 (56.5%, CI 50–63), so this set leaves room to improve.** It scored 100% on calculus v1. The set is described in [README.md](README.md#calculus_v2).

**H2flow as it is on `main` has not been run on this set.** What was run is an experimental version of the application, built on the prototype above: the model answers first with the `base` prompt, its answer is always returned, and SymPy only adds a label. The application changes were uncommitted when it ran and are not on `main`; they are committed for discussion with the application team, who have not agreed to them yet.

| | `base` | Experimental app |
| --- | --- | --- |
| Correct | 113 (56.5%) | 113 (56.5%) |
| Cut off at the token limit | 5 | 5 |
| Errors | 0 | 0 |
| Average time per problem | 12.8 s | 14.0 s |

**All 200 answers were identical word for word.** The experimental app therefore neither helps nor hurts accuracy. It adds a label, and about 1.2 s.

On the older sets, the experimental app scored 27 of 27 on calculus v1 and 83% on the 100-problem MATH-500 sample (`full`: 66.7% and 31.7%). All 127 answers matched a fresh `base` run.

### Labels

| Label | Problems | Right |
| --- | --- | --- |
| `verified` | 29 | 29 (CI 88–100%) |
| `disagree` | 110 | 58 (53%, CI 43–62) |
| `unchecked` | 61 | 26 (43%, CI 31–55) |

- **`verified` is reliable so far, but rare.** It covers 14.5% of the problems, and 16 of the 29 are differentiation.
- **One `verified` label was luck.** In `ug-0115`, SymPy worked on a different question and its result still matched the answer. A wrong answer could be labelled the same way. The check has since been tightened: relabelling the saved answers gives 28 `verified`, all right, and `ug-0115` is `unchecked`. The table shows the labels as run.
- **`disagree` is not a useful warning.** The intent model often gives SymPy the wrong calculation, especially for word problems.
- **SymPy should not override the model.** On the 110 disagreements, using SymPy's answer would fix about 7 and break about 56. Five of the 7 were found by the grader and 2 by hand (`ug-0603`, `ug-0608`).
- **Why answers go `unchecked`:** 24 of the 61 were marked unsupported by intent extraction, 6 hit SymPy's time limit and 5 were cut off. The other 26 have various causes, mostly input SymPy could not read.

### By topic

Both arms score the same on every topic.

| Topic | Correct | `verified` |
| --- | --- | --- |
| Limits and continuity | 8/10 | 3 |
| Differentiation | 32/40 | 16 |
| Sequences and series | 11/18 | 1 |
| Parametric | 6/11 | 0 |
| Integrals | 8/15 | 1 |
| Applications of differentiation | 20/39 | 2 |
| Applications of integration | 24/50 | 4 |
| Techniques of integration | 3/10 | 2 |
| Polar | 1/7 | 0 |

Many wrong answers come from setting up a word problem wrongly, which a SymPy check cannot fix.

### Grading check

All answers marked wrong, and 40 of those marked right, were read (by Claude, not by a person). No wrong answer marked right was found among the 40.

- **One grader mistake, now fixed:** `ug-0204` was marked wrong because the key writes *e* as a rounded decimal inside a huge power. The fix moved both arms from 112 to 113 and left the older `base` runs unchanged. The saved run files still hold the old grade, so report with `--regrade`.
- **Five answers round correctly but show too few digits** for the grader: `ug-0658`, `ug-0691`, `ug-0784`, `ug-0986`, `ug-1007`. They stay wrong.
- **One unclear sign:** `ug-0740` answered 122 and the key says −122. It stays wrong.

Counting those six as right would give 119 of 200 (59.5%).

**Wrong answers made on purpose:** 991 of 995 were rejected. The 4 accepted are off by 1 on numbers in the millions or billions.

### Limits of this result

- One seed, and the code was not committed when it ran (`3970fb8` with local changes).
- Not every answer key was solved again. Some were checked while reading.
- The problems are public, so the model may have seen them.
- 29 `verified` answers are too few to promise the label is always right.
- After this run the app code changed (safer parsing, stricter check, API). The answering step did not change, and relabelling all 327 saved answers changed only 5 labels: 3 in calculus_v2 and 2 in the MATH-500 sample. All 61 answers now labelled `verified` are right.

Run folders: `v2-base`, `v2-app-full`. Also `app-calculus-full` and `app-math500_subset100-full`. Same model, machine and settings as [the prototype](#prototype-solve-first-check-second) (Ollama 0.40.19, temperature 0, seed 0).

```bash
python -m benchmarking.run --arm base --dataset calculus_v2 --temperature 0 --seeds 0
```

```bash
python -m benchmarking.run --arm full --dataset calculus_v2 --temperature 0 --seeds 0
```

The second command needs the experimental application code as it was then, without passages (`66724bb`).

## RAG back in: passages in the answer prompt

**This is an unofficial result** (one seed). The main numbers are from commit `ae58532`, with the index rebuilt by the parser from pull request 8. An earlier run on the old index is [compared below](#did-rebuilding-the-index-help).

**Adding textbook passages did not make the model more accurate.** Compared with no passages, it scored a little lower on the calculus sets and about the same on MATH-500. Every gap is small enough to be chance. The new prompt did undo the damage of the old RAG prompt.

How the app works now:

1. Search finds the 3 best textbook passages. Exercise lists and glossaries are left out.
2. The model gets the problem, the passages (it is told to ignore them if they don't help), then the problem again.
3. SymPy labels the answer, as before. If search is down, the model answers without passages.

### Accuracy

Same model, machine, Ollama version (0.40.19) and settings for both. "No passages" is the solve-first design, whose answering step is the same as `base`. Extracted grading with the current grader.

| Set | Problems | No passages | New RAG | Difference (95% CI) | Fixed / broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| `calculus_v2` | 200 | 56.5 | 54.0 | −2.5 (−7.5 to +2.5) | 10 / 15 | 0.42 |
| MATH-500, not used for tuning | 400 | 70.2 | 70.2 | 0.0 (−3.5 to +3.8) | 27 / 27 | 1.00 |
| MATH-500, all | 500 | 72.8 | 73.4 | +0.6 (−2.6 to +3.6) | 33 / 30 | 0.80 |
| Calculus v1 | 27 | 100.0 | 92.6 | −7.4 (−18.5 to 0) | 0 / 2 | 0.50 |

All three sets together, without the tuning problems: 421 of 627 without passages, 414 with them (−1.1 points, CI −4.0 to +1.6, p = 0.51). This does not prove the two are equal: a loss of up to 4 points or a gain of up to 1.6 both fit the data.

One of the two calculus v1 losses (`der-01`) is a correct answer that the grader could not read, because the model wrote `sin(x)` instead of `\sin(x)`. The other (`der-07`) is a real mistake.

Compared with the old RAG prompt (`rag`):

| Set | Old RAG | New RAG | Fixed / broken | McNemar p |
| --- | --- | --- | --- | --- |
| `calculus_v2` (200) | 46.5 | **54.0** | 26 / 11 | 0.020 |
| MATH-500, not used for tuning (400) | 62.2 | **70.2** | 50 / 18 | < 0.001 |

The old MATH-500 run used Ollama 0.40.18. The new design differs in the prompt, the search and the index, so these tables do not say which one helped. The tuning table below gives a hint: the prompt did most of it.

### Did rebuilding the index help?

**Maybe a little, and not on calculus.** Same prompt, model and settings; only the index and the code merged with pull request 8 (parser and search) changed.

| Set | Old index | Rebuilt index | Difference (95% CI) | Fixed / broken | McNemar p |
| --- | --- | --- | --- | --- | --- |
| `calculus_v2` (200) | 54.5 | 54.0 | −0.5 (−4.5 to +3.0) | 7 / 8 | 1.00 |
| MATH-500, not used for tuning (400) | 67.8 | 70.2 | +2.5 (−0.2 to +5.5) | 22 / 12 | 0.12 |
| MATH-500, all (500) | 70.6 | 73.4 | +2.8 (+0.2 to +5.4) | 28 / 14 | 0.044 |
| Calculus v1 (27) | 92.6 | 92.6 | 0.0 | 0 / 0 | 1.00 |
| All sets, without the tuning problems (627) | 64.6 | 66.0 | +1.4 (−0.8 to +3.5) | 29 / 20 | 0.25 |

- **The MATH-500 gain is borderline.** It is one of several comparisons, and it disappears into chance without the tuning problems. The index holds only calculus, so better calculus passages are an unlikely reason for it.
- **Nearly every problem got different passages.** The top 3 texts are identical for 0 of 27, 32 of 200 and 95 of 500 problems. That changes the answer's wording, and some problems flip right or wrong from that alone.

### Why passages don't help

These are patterns, not proven causes. The first two come from reading the runs on the old index.

- **The passages are often not about the problem.** For the derivative of x³ sin(x), search found partial derivatives, logarithmic differentiation and the chain rule, but not the product rule. Keyword search cannot see what a problem needs.
- **The model rarely lacks a formula.** In the 13 `calculus_v2` problems that RAG broke, the mistakes are mostly slips in algebra or a wrong setup, which a passage cannot fix.
- **Answers get shorter:** 785 tokens on average against 978 on `calculus_v2`. Shorter work leaves more room for slips.
- **The "ignore them" instruction works.** The model mentions the passages in at most 1 of 727 answers. It no longer refuses because the passages are off topic.

### Labels

| Label | `calculus_v2` right | MATH-500 right | Calculus v1 right |
| --- | --- | --- | --- |
| `verified` | 29/30 | 46/48 | 17/17 |
| `disagree` | 52/108 | 139/159 | 4/6 |
| `unchecked` | 27/62 | 182/292 | 4/4 |

**92 of 95 `verified` answers are right.** In the three wrong ones (`ug-0998`, `algebra/1837`, `prealgebra/1787`), SymPy was given the wrong problem and got the same wrong answer as the model.

### How the prompt was chosen

Ten options were tried, on the old index, with 200 practice problems: 100 UGMathBench problems that are not in `calculus_v2`, and the 100-problem MATH-500 sample. Nothing was tuned on `calculus_v2`, calculus v1 or the other 400 MATH-500 problems.

| Option | Calculus (100) | MATH-500 sample (100) | Total |
| --- | --- | --- | --- |
| **Passages after the problem, no exercise lists, top 3 (chosen)** | 67 | 84 | **151** |
| No passages | 66 | 83 | 149 |
| Passages as "optional notes", no exercise lists, top 3 | 66 | 83 | 149 |
| Passages as "optional notes", top 5 | 67 | 80 | 147 |
| Passages after the problem, top 5 | 61 | 86 | 147 |
| Model picks the useful passages first, no exercise lists | 69 | 77 | 146 |
| Passages before the problem, no exercise lists, top 3 | 67 | 78 | 145 |
| Passages before the problem, top 5 | 66 | 77 | 143 |
| Model must first say which passages are useful, top 5 | 57 | 73 | 130 |
| Old RAG prompt, top 5 | 52 | 71 | 123 |

- **The best options differ by less than chance.** The chosen one was the best of nine RAG options, so its small lead on the practice problems was partly luck, and it did not hold on the test sets.
- **Asking the model to judge the passages out loud hurts.**
- **About 44% of the top-5 passages were exercise lists.** Leaving them out (and using 3 passages) gained 2 to 4 problems in each of the three designs tried both ways, which is also within chance.

### Limits of this result

- One seed, one model (4B parameters), keyword search only, calculus textbooks only.
- The no-passages and old-index runs used earlier code (`66724bb` with local changes for the old index). The answering prompt and settings are the same.
- The prompt was chosen on the old index and was not tuned again.
- One MATH-500 problem (`number_theory/417`) ended in an Ollama error, "token repeat limit reached", and counts as wrong. The app would report it as "model unavailable". The old-index run had two (also `number_theory/1032`).
- A first tuning round was thrown away: a typo in the tuning script asked for `oxed{}` instead of `\boxed{}`. Only the old-prompt rows were kept, since that prompt does not use the line.
- A grader crash on answers with an unsolved integral was found and fixed during tuning. Such an answer now counts as wrong.
- The index was built from osbooks-calculus-bundle `018da4d` (4421 chunks). `SOURCES.md` lists the older `8dbc2ce`. Search finds the same top 3 passages with either one for 697 of the 727 problems.

Run folders: `rag-newindex-v2-full`, `rag-newindex-math500-full`, `rag-newindex-calculus-full` (rebuilt index); `rag-app-v2-full`, `rag-app-math500-full`, `rag-app-calculus-full` (old index); `v2-rag-old-prompt` (old prompt). Compared with `v2-app-full`, `proto-math500-solve_first`, `app-calculus-full` and `math500-rag-gemma3-4b-rtx4060`.

## Recommendations for the system (application code)

Roughly ordered by expected gain. The prototype and the experimental app test items 1 and 2 together (the model answers alone and SymPy only labels). The experimental app also includes item 3, but its effect was not measured alone. Item 5 was tested in [RAG back in](#rag-back-in-passages-in-the-answer-prompt). Item 4 is untested:

1. **Don't discard the model's answer when verification fails.** Return it, without claiming it is verified (roughly +24 points on MATH-500 if this is the only change, estimated above).
2. **Don't make the prompt force the SymPy answer.** When the model's own work disagrees with SymPy, treat that as evidence the intent may be wrong, not as a reason to rewrite the steps. This should reduce the verified-but-wrong answers.
3. **Validate the intent before calling SymPy.** Check the operation is a known one, the expression parses to a single expression, and the limit point is in `evaluation_point`. If any check fails, route to `unsupported` instead of crashing. Compare `solve` answers as sets.
4. **Only verify problems that are single symbolic operations.** Word problems, counting and number theory should skip SymPy.
5. **Make the RAG prompt allow full reasoning** (drop the 1–2-sentence limit). Answer from the model's own knowledge when the retrieved context is irrelevant, instead of refusing.

Each change can be measured by re-running `full` on both sets, which takes about 7 hours on this machine.

## Grading checks

**Calibration.** `base` on MATH-500 scores 71.2, within the ±10-point band around Google's published 75.6. The previous machine scored 72.0 under the same settings.

**Extraction hand-check (protocol step 4).** All 106 extracted `rag` answers on MATH-500 were read against the full responses (by Claude, not by a person).

- **102 copy the stated answer faithfully,** including all 29 `NONE`s.
- **4 do not.** `algebra/1349` ("Evelyn" became `3.6`) and `prealgebra/1991` ("Navin" became `39.56`) are correct answers graded wrong. `algebra/2427` lost its percent conversion (4.06% became `0.0406`; wrong either way). `intermediate_algebra/834` gained stray text (`x=9` plus `\sqrt{5x}`; still graded correct).
- **1 is copied faithfully but graded wrong:** `prealgebra/1865`, "12th grade" against gold `12`.
- **No wrong answer was turned correct.** All 7 wrong-to-correct changes are genuine.

Fixing the 3 correct answers graded wrong would move `rag` from 64.4 to 65.0. The reported numbers are left as graded. The extracted answers in `full` were not hand-checked.

**Answer extraction calls are not system cost.** They are excluded from the calls and latency columns.

## Setup and reproducibility

| | |
| --- | --- |
| Model | `gemma3:4b`, Q4_K_M, digest `68ceab7e468a`, Ollama 0.40.18, fully on GPU |
| Machine | Windows 10 19044, Python 3.13.17, AMD Ryzen 9 7940HS, **RTX 4060 Laptop 8 GB** |
| Harness | Branch `benchmarking/rag-full-arms` at `5c62b5b`, clean tree |
| System under test | `main` at `5fcc477` |
| Retrieval | Elasticsearch 8.15.0, index `textbook-chunks`: 4287 chunks from osbooks-calculus-bundle `018da4d` (Calculus Volumes 1–3) |
| Grader | math-verify 0.9.0, sympy 1.14.0, antlr4 4.13.2 |
| Decoding | Temperatures are the system's own: answer 0, solver 0.2, intent 0. `num_ctx` 8192, `num_predict` 4096. Call *n* of an attempt uses seed + 1000·*n* |
| Dates | 2026-11-30 to 2026-12-01 |

Run folders (in `results/raw/`, not committed):
- `{math500,calculus}-base-gemma3-4b-t0-rtx4060`
- `{math500,calculus}-rag-gemma3-4b-rtx4060`
- `{math500,calculus}-full-gemma3-4b-rtx4060`

**All arms were run on one machine.** Temperature-0 outputs are not identical across hardware. On calculus `lim-02`, the intent model produced a valid intent on the old RTX 3080 and an invalid one on this machine's CPU and RTX 4060. Compare arms only within one machine. Latency is comparable only within this table.

Reproduce (after the environment setup in the root README):

```bash
python -m benchmarking.run --arm base --dataset math500 --temperature 0 --seeds 0
```

```bash
python -m benchmarking.run --arm rag --dataset math500 --seeds 0
```

```bash
python -m benchmarking.run --arm full --dataset math500
```

```bash
python -m benchmarking.extract <base run> <rag run> <full run>
```

```bash
python -m benchmarking.report <base run> <rag run> <full run> --grading extracted
```

Replace `math500` with `calculus` for the calculus runs. These commands need the code listed in the table above: with the experimental
application, `full` runs the new design and gives different results.

## Next steps

- **Test the other textbooks from pull request 8.** The rebuilt index holds only the calculus books.
- **Try better search** (embeddings plus keywords). Passages can only help if they match what the problem needs.
- **Run `full` from `main` on `calculus_v2`.** The set is ready and has room to show a gain. This answers "does it help" in H2flow's own domain.
- **Repeat the `calculus_v2` runs with more seeds,** on committed code.
- **Re-run `full` after the system fixes above,** on all three sets, and compare against these runs.
- **An "unsupported" set** (non-math and conceptual questions) to check routing.
- **Arm E (optional).** Best-of-n majority voting by the base model with the same number of calls as `full`, to test whether the system beats simply spending more compute.
