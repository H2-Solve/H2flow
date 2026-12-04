# Benchmark report

Grading: **extracted**. Attempts with no `\boxed{}` answer are graded on the final answer an extractor model copied from the response (`benchmarking/extract.py`); every other attempt keeps its strict grade.

| Run | Arm | Dataset | Model | Problems × seeds | Accuracy (mean ± sd) | 95% CI | Calls/problem | Latency/problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `math500-base-gemma3-4b-t0-rtx4060` | base | math500 | gemma3:4b (Q4_K_M) | 500 × 1 | 71.2 ± 0.0 | 67.2–75.2 | 1.00 | 13.9s |
| `math500-rag-gemma3-4b-rtx4060` | rag | math500 | gemma3:4b (Q4_K_M) | 500 × 1 | 64.4 ± 0.0 | 60.2–68.6 | 1.00 | 7.6s |
| `math500-full-gemma3-4b-rtx4060` | full | math500 | gemma3:4b (Q4_K_M) | 500 × 3 | 26.9 ± 0.4 | 23.1–30.9 | 2.54 | 14.6s |

## math500-base-gemma3-4b-t0-rtx4060

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Per seed: seed 0: 356/500 = 71.2 (Wilson 67.1–75.0)

Outcomes: correct 356, wrong_answer 116, extraction_failure 0, truncated 27, error 1
Calibration: published Gemma 3 4B IT, MATH 0-shot (Google model card) = 75.6; this run is within ±10.0 points (a sanity check, not a comparison).

| subject | accuracy | n |
| --- | --- | --- |
| Algebra | 91.1 | 124 |
| Counting & Probability | 76.3 | 38 |
| Geometry | 53.7 | 41 |
| Intermediate Algebra | 46.4 | 97 |
| Number Theory | 83.9 | 62 |
| Prealgebra | 81.7 | 82 |
| Precalculus | 50.0 | 56 |

| level | accuracy | n |
| --- | --- | --- |
| 1 | 95.3 | 43 |
| 2 | 85.6 | 90 |
| 3 | 82.9 | 105 |
| 4 | 70.3 | 128 |
| 5 | 45.5 | 134 |

## math500-rag-gemma3-4b-rtx4060

Options: `{"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"answer": 0.0}`

Per seed: seed 0: 322/500 = 64.4 (Wilson 60.1–68.5)

Outcomes: correct 322, wrong_answer 145, extraction_failure 30, truncated 2, error 1
Unboxed answers: 106 graded from plain text; 106 extracted (gemma3:4b, prompt `extract_v1`), 0 missing. Strict 63.2 → extracted 64.4 (+7 / −1).
Routes: answer_error 1, rag 499
Calibration: published Gemma 3 4B IT, MATH 0-shot (Google model card) = 75.6; this run is OUTSIDE ±10.0 points (a sanity check, not a comparison).

| subject | accuracy | n |
| --- | --- | --- |
| Algebra | 86.3 | 124 |
| Counting & Probability | 52.6 | 38 |
| Geometry | 48.8 | 41 |
| Intermediate Algebra | 46.4 | 97 |
| Number Theory | 75.8 | 62 |
| Prealgebra | 72.0 | 82 |
| Precalculus | 42.9 | 56 |

| level | accuracy | n |
| --- | --- | --- |
| 1 | 88.4 | 43 |
| 2 | 81.1 | 90 |
| 3 | 81.9 | 105 |
| 4 | 61.7 | 128 |
| 5 | 34.3 | 134 |

## math500-full-gemma3-4b-rtx4060

Options: `{"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"answer": 0.0, "solver": 0.2, "intent": 0.0}`

Per seed: seed 0: 134/500 = 26.8 (Wilson 23.1–30.8), seed 1: 133/500 = 26.6 (Wilson 22.9–30.6), seed 2: 137/500 = 27.4 (Wilson 23.7–31.5)

Outcomes: correct 404, wrong_answer 314, extraction_failure 69, truncated 9, error 704
Unboxed answers: 181 graded from plain text; 181 extracted (gemma3:4b, prompt `extract_v1`), 0 missing. Strict 26.7 → extracted 26.9 (+9 / −6).
Routes: solver_error 6, sympy_error 201, unsupported 645, unverified 497, verified 151
Calibration: published Gemma 3 4B IT, MATH 0-shot (Google model card) = 75.6; this run is OUTSIDE ±10.0 points (a sanity check, not a comparison).

| subject | accuracy | n |
| --- | --- | --- |
| Algebra | 28.8 | 372 |
| Counting & Probability | 42.1 | 114 |
| Geometry | 27.6 | 123 |
| Intermediate Algebra | 18.9 | 291 |
| Number Theory | 17.7 | 186 |
| Prealgebra | 37.8 | 246 |
| Precalculus | 20.2 | 168 |

| level | accuracy | n |
| --- | --- | --- |
| 1 | 45.0 | 129 |
| 2 | 26.3 | 270 |
| 3 | 38.4 | 315 |
| 4 | 23.4 | 384 |
| 5 | 15.9 | 402 |

## Paired comparisons (vs first run)

| Other run | Problems | Δ accuracy | 95% CI | bootstrap p | fixed | broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `math500-rag-gemma3-4b-rtx4060` | 500 | -6.8 | -10.4 to -3.4 | 0.001 | 25 | 59 | 0.000 |
| `math500-full-gemma3-4b-rtx4060` | 500 | -44.3 | -49.0 to -39.7 | 0.000 | 12 | 231 | 0.000 |

fixed/broken use majority-of-seeds correctness per problem.
