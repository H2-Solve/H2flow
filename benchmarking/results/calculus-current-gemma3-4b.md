# Benchmark report

Grading: **extracted**. Attempts with no `\boxed{}` answer are graded on the final answer an extractor model copied from the response (`benchmarking/extract.py`); every other attempt keeps its strict grade.

| Run | Arm | Dataset | Model | Problems × seeds | Accuracy (mean ± sd) | 95% CI | Calls/problem | Latency/problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `app-calculus-full` | full | calculus | gemma3:4b (Q4_K_M) | 27 × 1 | 100.0 ± 0.0 | 100.0–100.0 | 2.00 | 6.0s |
| `calculus-rag-gemma3-4b-rtx4060` | rag | calculus | gemma3:4b (Q4_K_M) | 27 × 1 | 92.6 ± 0.0 | 81.5–100.0 | 1.00 | 3.7s |
| `rag-newindex-calculus-full` | full | calculus | gemma3:4b (Q4_K_M) | 27 × 1 | 92.6 ± 0.0 | 81.5–100.0 | 2.00 | 6.0s |

## app-calculus-full

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"solver": 0.0, "intent": 0.0}`

Per seed: seed 0: 27/27 = 100.0 (Wilson 87.5–100.0)

Outcomes: correct 27, wrong_answer 0, extraction_failure 0, truncated 0, error 0
Routes: disagree 5, unchecked 4, verified 18
Intent operation accuracy: 77.8 (n=27)

| topic | accuracy | n |
| --- | --- | --- |
| algebra | 100.0 | 2 |
| applications | 100.0 | 6 |
| derivatives | 100.0 | 7 |
| integrals | 100.0 | 6 |
| limits | 100.0 | 6 |

## calculus-rag-gemma3-4b-rtx4060

Options: `{"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"answer": 0.0}`

Per seed: seed 0: 25/27 = 92.6 (Wilson 76.6–97.9)

Outcomes: correct 25, wrong_answer 0, extraction_failure 2, truncated 0, error 0
Unboxed answers: 16 graded from plain text; 16 extracted (gemma3:4b, prompt `extract_v1`), 0 missing. Strict 70.4 → extracted 92.6 (+7 / −1).
Routes: rag 27

| topic | accuracy | n |
| --- | --- | --- |
| algebra | 100.0 | 2 |
| applications | 100.0 | 6 |
| derivatives | 100.0 | 7 |
| integrals | 100.0 | 6 |
| limits | 66.7 | 6 |

## rag-newindex-calculus-full

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"solver": 0.0, "intent": 0.0}`

Per seed: seed 0: 25/27 = 92.6 (Wilson 76.6–97.9)

Outcomes: correct 25, wrong_answer 2, extraction_failure 0, truncated 0, error 0
Routes: disagree 6, unchecked 4, verified 17
Intent operation accuracy: 77.8 (n=27)

| topic | accuracy | n |
| --- | --- | --- |
| algebra | 100.0 | 2 |
| applications | 100.0 | 6 |
| derivatives | 71.4 | 7 |
| integrals | 100.0 | 6 |
| limits | 100.0 | 6 |

## Paired comparisons (vs first run)

| Other run | Problems | Δ accuracy | 95% CI | bootstrap p | fixed | broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `calculus-rag-gemma3-4b-rtx4060` | 27 | -7.4 | -18.5 to +0.0 | 0.242 | 0 | 2 | 0.500 |
| `rag-newindex-calculus-full` | 27 | -7.4 | -18.5 to +0.0 | 0.261 | 0 | 2 | 0.500 |

fixed/broken use majority-of-seeds correctness per problem.
