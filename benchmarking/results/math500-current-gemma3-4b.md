# Benchmark report

Grading: **extracted**. Attempts with no `\boxed{}` answer are graded on the final answer an extractor model copied from the response (`benchmarking/extract.py`); every other attempt keeps its strict grade.

| Run | Arm | Dataset | Model | Problems × seeds | Accuracy (mean ± sd) | 95% CI | Calls/problem | Latency/problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `proto-math500-solve_first` | solve_first | math500 | gemma3:4b (Q4_K_M) | 500 × 1 | 72.8 ± 0.0 | 69.0–76.6 | 1.96 | 14.2s |
| `math500-rag-gemma3-4b-rtx4060` | rag | math500 | gemma3:4b (Q4_K_M) | 500 × 1 | 64.4 ± 0.0 | 60.2–68.6 | 1.00 | 7.6s |
| `rag-newindex-math500-full` | full | math500 | gemma3:4b (Q4_K_M) | 500 × 1 | 73.4 ± 0.0 | 69.4–77.2 | 1.97 | 12.6s |

## proto-math500-solve_first

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Per seed: seed 0: 364/500 = 72.8 (Wilson 68.7–76.5)

Outcomes: correct 364, wrong_answer 117, extraction_failure 0, truncated 19, error 0
Routes: disagree 141, unchecked 319, verified 40
Calibration: published Gemma 3 4B IT, MATH 0-shot (Google model card) = 75.6; this run is within ±10.0 points (a sanity check, not a comparison).

| subject | accuracy | n |
| --- | --- | --- |
| Algebra | 91.1 | 124 |
| Counting & Probability | 76.3 | 38 |
| Geometry | 56.1 | 41 |
| Intermediate Algebra | 49.5 | 97 |
| Number Theory | 82.3 | 62 |
| Prealgebra | 85.4 | 82 |
| Precalculus | 53.6 | 56 |

| level | accuracy | n |
| --- | --- | --- |
| 1 | 95.3 | 43 |
| 2 | 86.7 | 90 |
| 3 | 86.7 | 105 |
| 4 | 68.0 | 128 |
| 5 | 50.0 | 134 |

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

## rag-newindex-math500-full

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"solver": 0.0, "intent": 0.0}`

Per seed: seed 0: 367/500 = 73.4 (Wilson 69.4–77.1)

Outcomes: correct 367, wrong_answer 120, extraction_failure 0, truncated 12, error 1
Routes: disagree 159, solver_error 1, unchecked 292, verified 48
Calibration: published Gemma 3 4B IT, MATH 0-shot (Google model card) = 75.6; this run is within ±10.0 points (a sanity check, not a comparison).

| subject | accuracy | n |
| --- | --- | --- |
| Algebra | 93.5 | 124 |
| Counting & Probability | 73.7 | 38 |
| Geometry | 53.7 | 41 |
| Intermediate Algebra | 49.5 | 97 |
| Number Theory | 85.5 | 62 |
| Prealgebra | 80.5 | 82 |
| Precalculus | 60.7 | 56 |

| level | accuracy | n |
| --- | --- | --- |
| 1 | 95.3 | 43 |
| 2 | 87.8 | 90 |
| 3 | 86.7 | 105 |
| 4 | 74.2 | 128 |
| 5 | 45.5 | 134 |

## Paired comparisons (vs first run)

| Other run | Problems | Δ accuracy | 95% CI | bootstrap p | fixed | broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `math500-rag-gemma3-4b-rtx4060` | 500 | -8.4 | -11.8 to -5.0 | 0.000 | 20 | 62 | 0.000 |
| `rag-newindex-math500-full` | 500 | +0.6 | -2.4 to +3.8 | 0.739 | 33 | 30 | 0.801 |

fixed/broken use majority-of-seeds correctness per problem.
