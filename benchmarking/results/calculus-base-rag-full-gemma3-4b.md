# Benchmark report

Grading: **extracted**. Attempts with no `\boxed{}` answer are graded on the final answer an extractor model copied from the response (`benchmarking/extract.py`); every other attempt keeps its strict grade.

| Run | Arm | Dataset | Model | Problems × seeds | Accuracy (mean ± sd) | 95% CI | Calls/problem | Latency/problem |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `calculus-base-gemma3-4b-t0-rtx4060` | base | calculus | gemma3:4b (Q4_K_M) | 27 × 1 | 100.0 ± 0.0 | 100.0–100.0 | 1.00 | 4.8s |
| `calculus-rag-gemma3-4b-rtx4060` | rag | calculus | gemma3:4b (Q4_K_M) | 27 × 1 | 92.6 ± 0.0 | 81.5–100.0 | 1.00 | 3.7s |
| `calculus-full-gemma3-4b-rtx4060` | full | calculus | gemma3:4b (Q4_K_M) | 27 × 3 | 66.7 ± 0.0 | 48.1–85.2 | 2.26 | 6.2s |

## calculus-base-gemma3-4b-t0-rtx4060

Options: `{"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Per seed: seed 0: 27/27 = 100.0 (Wilson 87.5–100.0)

Outcomes: correct 27, wrong_answer 0, extraction_failure 0, truncated 0, error 0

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

## calculus-full-gemma3-4b-rtx4060

Options: `{"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}`, prompt `base_v1`, digest `68ceab7e468a31c988b`

Temperatures used (the system's own; the CLI temperature above does not apply): `{"answer": 0.0, "solver": 0.2, "intent": 0.0}`

Per seed: seed 0: 18/27 = 66.7 (Wilson 47.8–81.4), seed 1: 18/27 = 66.7 (Wilson 47.8–81.4), seed 2: 18/27 = 66.7 (Wilson 47.8–81.4)

Outcomes: correct 54, wrong_answer 0, extraction_failure 0, truncated 0, error 27
Routes: sympy_error 12, unverified 15, verified 54
Intent operation accuracy: 77.8 (n=81)

| topic | accuracy | n |
| --- | --- | --- |
| algebra | 100.0 | 6 |
| applications | 16.7 | 18 |
| derivatives | 85.7 | 21 |
| integrals | 100.0 | 18 |
| limits | 50.0 | 18 |

## Paired comparisons (vs first run)

| Other run | Problems | Δ accuracy | 95% CI | bootstrap p | fixed | broken | McNemar p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `calculus-rag-gemma3-4b-rtx4060` | 27 | -7.4 | -18.5 to +0.0 | 0.242 | 0 | 2 | 0.500 |
| `calculus-full-gemma3-4b-rtx4060` | 27 | -33.3 | -51.9 to -14.8 | 0.000 | 0 | 9 | 0.004 |

fixed/broken use majority-of-seeds correctness per problem.
