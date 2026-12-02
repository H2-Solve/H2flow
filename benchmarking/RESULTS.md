# Results: does H2flow beat the model it is built on?

**Not yet.** On both datasets the full system scores well below the raw model:

- **MATH-500:** 26.9% against 71.2% for the raw model, 44 points lower.
- **Calculus v1:** 66.7% against 100%.

Retrieval on its own (`rag`) also costs accuracy on MATH-500, about 7 points. The largest cause of the `full` loss (61% of the problems it broke) is that the SymPy check overrules the model even when the SymPy answer is wrong. On MATH-500, 359 attempts reached the correct answer and the system threw it away.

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
- **Calculus v1 is at ceiling for `base`.** The raw model solves all 27 problems, so this set can only show harm. Whether the system *helps* in its own domain is still unmeasured, and that needs `calculus_v2` (see [TODO](#next-steps)).
- **Gains and losses are one-sided.** `full` broke 19 times as many MATH-500 problems as it fixed (231 against 12), and it fixed nothing on calculus.

## Why `full` loses

Every `full` attempt ends on one of these routes:

| Route | Meaning | MATH-500 attempts (of 1500) | Correct | Calculus attempts (of 81) |
| --- | --- | --- | --- | --- |
| `unsupported` | The intent model found no formula, so the system gives a plain RAG answer | 645 | 297 (46%); `base` solves the same problems 57% of the time | 0 |
| `unverified` | The model's answer disagreed with SymPy on all 3 tries, so the system returns no answer | **497** | 0 | 15 |
| `sympy_error` | SymPy crashed on the extracted intent, so the system returns no answer | **201** | 0 | 12 |
| `verified` | The model's answer matched SymPy | 151 | 105 (70%) | 54 (all correct) |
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

### 3. Wrong answers are "verified" (46 attempts)

On the `verified` route, 43 SymPy "truths" were themselves wrong. The prompt tells the model its work "MUST lead to this exact result", which pushes it towards the wrong answer, and the system marks that answer **verified**. This is the most harmful failure, because the user sees a confident, checked, wrong answer. The previous machine's calculus run had one such case (`app-05` seed 2).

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

## Recommendations for the system (application code)

Roughly ordered by expected gain. None has been tested yet:

1. **Don't discard the model's answer when verification fails.** Return it, flagged as unverified (roughly +24 points on MATH-500, estimated above).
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

Replace `math500` with `calculus` for the calculus runs.

## Next steps

- **`calculus_v2`.** About 200 harder Calculus I/II problems, so the system has room to show a gain. This is the only way to answer "does it help" in H2flow's own domain.
- **Re-run `full` after the system fixes above,** on both sets, and compare against these runs.
- **An "unsupported" set** (non-math and conceptual questions) to check routing.
- **Arm E (optional).** Best-of-n majority voting by the base model with the same number of calls as `full`, to test whether the system beats simply spending more compute.
