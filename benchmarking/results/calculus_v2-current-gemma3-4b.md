# Benchmark report

Grading: **extracted**. Attempts with no `\boxed{}` answer are graded on the final answer an extractor model copied from the response (`benchmarking/extract.py`); every other attempt keeps its strict grade.

| Run | Arm | Dataset | Model | Problems × seeds | Accuracy (mean ± sd) | 95% CI | Calls/problem | Latency/problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v2-base` | base | calculus_v2 | gemma3:4b (Q4_K_M) | 200 × 1 | 56.5 ± 0.0 | 49.5–63.0 | 1.00 | 12.8s |
| `v2-rag-old-prompt` | rag | calculus_v2 | gemma3:4b (Q4_K_M) | 200 × 1 | 46.5 ± 0.0 | 39.5–53.5 | 1.00 | 7.8s |
| `rag-newindex-v2-full` | full | calculus_v2 | gemma3:4b (Q4_K_M) | 200 × 1 | 54.0 ± 0.0 | 47.0–61.0 | 2.00 | 12.2s |

## v2-base

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Per seed: seed 0: 113/200 = 56.5 (Wilson 49.6–63.2)

Outcomes: correct 113, wrong_answer 82, extraction_failure 0, truncated 5, error 0

| level | accuracy | n |
| --- | --- | --- |
|  | 0.0 | 1 |
| 1 | 100.0 | 2 |
| 2 | 73.7 | 57 |
| 3 | 52.5 | 61 |
| 4 | 55.0 | 40 |
| 5 | 38.5 | 39 |

| topic | accuracy | n |
| --- | --- | --- |
| Applications of differentiation | 51.3 | 39 |
| Applications of integration | 48.0 | 50 |
| Differentiation | 80.0 | 40 |
| Infinite sequences and series | 61.1 | 18 |
| Integrals | 53.3 | 15 |
| Limits and continuity | 80.0 | 10 |
| Parametric | 54.5 | 11 |
| Polar | 14.3 | 7 |
| Techniques of integration | 30.0 | 10 |

## v2-rag-old-prompt

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"answer": 0.0}`

Per seed: seed 0: 93/200 = 46.5 (Wilson 39.7–53.4)

Outcomes: correct 93, wrong_answer 105, extraction_failure 1, truncated 1, error 0
Unboxed answers: 57 graded from plain text; 57 extracted (gemma3:4b, prompt `extract_v1`), 0 missing. Strict 44.5 → extracted 46.5 (+4 / −0).
Routes: rag 200

| level | accuracy | n |
| --- | --- | --- |
|  | 0.0 | 1 |
| 1 | 100.0 | 2 |
| 2 | 63.2 | 57 |
| 3 | 39.3 | 61 |
| 4 | 52.5 | 40 |
| 5 | 25.6 | 39 |

| topic | accuracy | n |
| --- | --- | --- |
| Applications of differentiation | 51.3 | 39 |
| Applications of integration | 40.0 | 50 |
| Differentiation | 60.0 | 40 |
| Infinite sequences and series | 44.4 | 18 |
| Integrals | 33.3 | 15 |
| Limits and continuity | 90.0 | 10 |
| Parametric | 54.5 | 11 |
| Polar | 0.0 | 7 |
| Techniques of integration | 10.0 | 10 |

## rag-newindex-v2-full

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"solver": 0.0, "intent": 0.0}`

Per seed: seed 0: 108/200 = 54.0 (Wilson 47.1–60.8)

Outcomes: correct 108, wrong_answer 91, extraction_failure 0, truncated 1, error 0
Routes: disagree 108, unchecked 62, verified 30

| level | accuracy | n |
| --- | --- | --- |
|  | 0.0 | 1 |
| 1 | 100.0 | 2 |
| 2 | 71.9 | 57 |
| 3 | 45.9 | 61 |
| 4 | 55.0 | 40 |
| 5 | 38.5 | 39 |

| topic | accuracy | n |
| --- | --- | --- |
| Applications of differentiation | 48.7 | 39 |
| Applications of integration | 52.0 | 50 |
| Differentiation | 65.0 | 40 |
| Infinite sequences and series | 66.7 | 18 |
| Integrals | 53.3 | 15 |
| Limits and continuity | 90.0 | 10 |
| Parametric | 54.5 | 11 |
| Polar | 0.0 | 7 |
| Techniques of integration | 20.0 | 10 |

## Paired comparisons (vs first run)

| Other run | Problems | Δ accuracy | 95% CI | bootstrap p | fixed | broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `v2-rag-old-prompt` | 200 | -10.0 | -16.5 to -4.0 | 0.001 | 10 | 30 | 0.002 |
| `rag-newindex-v2-full` | 200 | -2.5 | -7.5 to +2.5 | 0.368 | 10 | 15 | 0.424 |

fixed/broken use majority-of-seeds correctness per problem.
