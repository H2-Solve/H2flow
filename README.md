# H2flow

H2flow answers calculus questions with step-by-step explanations based on OpenStax textbooks. The answers are checked with SymPy.
A local LLM (Ollama, `gemma3:4b`) answers first, and its answer is always shown. SymPy then solves the problem separately.
If both agree, the answer is labelled "verified". Related textbook passages from Elasticsearch are shown as sources.

> **Experimental design.** This branch tries "solve first, check second". It is not on `main` and has not been agreed
> with the application team. Textbook passages are no longer used to write the answer.

> Parts that are not on `main` yet are marked *(not on main: `branch-name`)*.

## How it works

```text
Frontend → FastAPI → answer service (RAG + verification)
                         ├─ 1. Retrieval           Elasticsearch → sources to show (not used to answer)
                         ├─ 2. Answer              LLM solves the question alone
                         ├─ 3. Intent extraction   LLM → JSON {operation, expression, variable, ...}
                         └─ 4. Check               SymPy solves the extracted problem and labels the answer
         ← answer + label + citations
```

The label never changes the answer:

| Label | Meaning |
| --- | --- |
| `verified` | SymPy got the same answer |
| `disagree` | SymPy got something else, usually because step 3 misread the problem |
| `unchecked` | SymPy could not help: unsupported question, unreadable formula, crash, timeout or cut-off answer |

The page shows only "verified". The other two labels are not useful warnings (see [benchmarking/RESULTS.md](benchmarking/RESULTS.md#labels)).

| Area | Location | Status |
| --- | --- | --- |
| Textbook ingest, indexing, retrieval, evaluation | `search/`, `eval/` | On main |
| SymPy verification | `verification.py`, `answer_check.py`, `intent_extraction_prompt.txt` | `answer_check.py` is experimental; the rest is on main (basic operations) |
| RAG prompting and generation | `RAG/main.py` | Experimental: solve first, check second |
| HTTP API | `backend/` | *(not on main: `dylan/backend-api-starter`)* |
| Frontend UI | — | *(planned; the `Frontend` branch has no UI code yet)* |
| Accuracy benchmarking (raw model vs. system) | `benchmarking/` | All four arms ready; results in `benchmarking/RESULTS.md` |

## Components

### Textbook search (`search/`)

Turns the OpenStax CNXML bundles (for example
[osbooks-calculus-bundle](https://github.com/openstax/osbooks-calculus-bundle)) into searchable chunks.

- **Parsing** (`parse_osbooks.py`): converts MathML to linear text such as `2^(t/4)`, `log_3(81)`, `sqrt(x)`, `f′(x)` and
  `(1/2)ln(x)`. Each example or exercise stays in one block, with its problem and solution together. Lists, notes,
  definitions, figure captions and the glossary are kept. Each chunk gets a section path (`The Basic Rules > The Constant Rule`)
  and lists only the equations it contains. Empty cross-references become `[Figure]`, `[Example]` and so on.
- **Chunking** (`chunk.py`): neighbouring blocks in the same section are merged up to about 900 characters. Blocks over
  1500 characters are split into windows that overlap by 100 characters.
- **Bundles** (`bundle.py`): reads `collections/*.collection.xml` so each chunk gets the right book and chapter.
  A module shared by several books is indexed once.
- **Schema** (`schemas.py`): `Chunk` has the fields `book_id`, `module_id`, `title`, `section`, `chapter`, `text`, `equations` and
  `source`, plus an `excerpt` for citations.
- **Indexing** (`index.py`): index `textbook-chunks` with a `math_text` analyzer that indexes and searches math the way
  people write it: `x^2` → "x squared", `x^3` → "x cubed", `sqrt(` → "square root", `′` → "prime". The text stored
  for the LLM is unchanged. Chunk IDs are stable (`<module_id>:<n>`), so reloading replaces chunks instead of
  adding duplicates.
- **Retrieval** (`retrieve.py`): `get_documents(query, top_k=5, ...)` returns
  `[{text, book_id, title, module_id, section, chapter, excerpt, score}]`. By default it runs a plain text match. Options:
  weighted multi-field search (`fields`, `match_type`) and demoting Exercises/Glossary chunks (`demote`).
- **Evaluation** (`evaluate.py`, `eval/`): reports hit@1/3/5 and MRR for 27 tuning questions (`eval/questions.json`)
  and 9 holdout questions (`eval/holdout.json`). It can save a run and compare later runs against it. Results are in
  [`eval/EXPERIMENTS.md`](eval/EXPERIMENTS.md). `eval/benchmark_pr2.py` measures parse, index and query speed on a throwaway index.

### Verification (`verification.py`)

- `extract_math_intent(question)`: the LLM in JSON mode, using `intent_extraction_prompt.txt`, returns
  `{operation, expression, variable, order, lower_bound, upper_bound, evaluation_point, limit_direction}`.
  The expression is in SymPy syntax. Operations: `derivative`, `integral`, `limit`, `solve`, `simplify`, `evaluate`, `unsupported`.
- `solve_with_sympy(intent)`: computes the correct answer. Handles derivatives of any order, optionally at a point;
  definite and indefinite integrals; one-sided and two-sided limits; solving equations; evaluating; simplifying.
- `extract_final_answer_from_response(text)`: reads the `FINAL_ANSWER:` line from the LLM output and removes `+ C`.
- `answers_are_equivalent(truth, answer)`: checks the two answers are equal symbolically (`simplify(truth - answer) == 0`).

### Answer check (`answer_check.py`)

- `check_answer(intent, response)`: compares the model's boxed answer with SymPy's and returns a label. It never changes the
  answer. SymPy runs in a separate process with a 30 s limit, because a hard integral can run forever.

### RAG (`RAG/main.py`)

- `rag(query)`: retrieve → `format_context` → prompt → `gemma3:4b` (temperature 0).
- `SOLVE_PROMPT` + `solver_llm` (temperature 0): the question alone, with the same prompt and limits as the benchmark's `base` arm.
- `rag_with_verification(question)`: steps 2 to 4 above. It returns a `VerifiedAnswer` (`answer`, `label`, `verified`, and SymPy's
  result and intent for logs). It makes one answer attempt and does not search Elasticsearch.

### HTTP API (`backend/`) *(not on main: `dylan/backend-api-starter`)*

A FastAPI app. The answer provider is chosen in `get_answer_service()`, which is where the RAG service plugs in.

- `GET /health`: shows only that the API process is running.
- `POST /api/v1/questions`

  ```json
  {"question": "Find the derivative of x^3 + 2x", "top_k": 5}
  ```

  `question`: 1–4000 characters, with whitespace trimmed. `top_k`: 1–10, default 5. The response:

  ```json
  {
    "status": "answered | no_sources | unsupported_demo_question",
    "mode": "live | demo",
    "answer": "...",
    "steps": ["..."],
    "citations": [{"book_id": "...", "title": "...", "page": 1, "excerpt": "..."}]
  }
  ```

  Invalid input returns HTTP 422. If the answer service raises `ServiceUnavailable`, the API returns HTTP 503.
  The branch has a `DemoAnswerService` that only answers "Solve 2x + 3 = 7", plus API tests.

### Frontend (`ui/`)

The standalone HTML page calls `ui/connector.py` for both the base-model result and
the SymPy-checked result. The RAG card displays related textbook
source metadata and excerpts, and says "verified with SymPy" only when SymPy agrees.

## Setup

Requirements: Python 3.10+, Docker (for Elasticsearch), and [Ollama](https://ollama.com) with the model pulled:

```bash
ollama pull gemma3:4b
```

Create a virtual environment and install the dependencies:

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt -r search/requirements.txt sympy
```

To run the API, also install `fastapi`, `uvicorn` and `httpx` *(not on main: `dylan/backend-api-starter`, `requirements-dev.txt`)*.

### Elasticsearch

```bash
docker compose up -d
```

`compose.yaml` runs Elasticsearch 8.15 as a single node with security off, on **`127.0.0.1:9201`**. The code defaults to
`http://localhost:9200`, so set the URL:

```bash
export H2FLOW_ES_URL=http://localhost:9201
```

## Usage

Load a textbook. The bundle is a clone of an OpenStax `osbooks-*-bundle`:

```bash
git clone https://github.com/openstax/osbooks-calculus-bundle
```

```bash
python -m search.index --bundle osbooks-calculus-bundle --list-books
```

```bash
python -m search.index --bundle osbooks-calculus-bundle --book calculus-volume-1 --reset
```

Leave out `--book` to index every book in the bundle. `--outline` prints chapter > module titles, and `--fixtures` indexes only the two test modules.

Search and evaluate:

```bash
python -m search.retrieve "power rule for derivatives" --top-k 3
```

```bash
python -m search.evaluate --save eval/baseline.json
```

```bash
python -m search.evaluate --fields "text^3,section" --baseline eval/baseline.json
```

Verification demo. It needs Ollama running and must be started from the repo root:

```bash
python verification.py
```

RAG demo:

```bash
python RAG/main.py
```

API *(not on main: `dylan/backend-api-starter`)*. Interactive docs are at http://127.0.0.1:8000/docs:

```bash
python -m uvicorn backend.main:app --reload
```

## Tests

```bash
python -m pytest -q
```

Tests that need Elasticsearch are skipped unless a test instance is configured. They create and delete their own
throwaway indexes:

```bash
H2FLOW_TEST_ES_URL=http://localhost:9201 python -m pytest -q
```

The tests cover `search/` and `benchmarking/` (the benchmark tests need `benchmarking/requirements.txt` and use a fake
Ollama server). API tests are in `tests/test_api.py` *(not on main: `dylan/backend-api-starter`)*.

## Benchmarking

`benchmarking/` compares the raw model with H2flow on math problem sets, using the same problems, decoding settings and
grader for both. It reports accuracy with confidence intervals, a paired per-problem comparison, and cost
(LLM calls and latency).

- **Arms:** `base` (raw `gemma3:4b`), `sympy` (the intent extraction → SymPy path in `verification.py`), `rag` (`rag()`)
  and `full` (`rag_with_verification`, H2flow end to end). `rag` needs Elasticsearch and the index.
- **Results:** H2flow on `main` scores below the raw model: 26.9% against 71.2% on MATH-500, and 66.7% against 100% on calculus v1,
  mostly because SymPy verification rejects correct answers when intent extraction is wrong. Details and recommended fixes are in
  [benchmarking/RESULTS.md](benchmarking/RESULTS.md). The experimental design on this branch gives the same answers as the raw model.
- **Datasets:** MATH-500 (general math, downloaded on first use), a starter calculus set written for this benchmark, with
  SymPy-computed answers, and `calculus_v2` (200 harder calculus problems from UGMathBench, downloaded on first use).
- **Protocol:** 3 seeds at temperature 0.2. Answers are graded with Math-Verify, which is independent of the system's own
  verification code. Each run saves a manifest recording the model digest, prompt, dataset hash and machine.

Ollama must be running. Then:

```bash
pip install -r benchmarking/requirements.txt
```

```bash
python -m benchmarking.run --arm base --dataset math500
```

```bash
python -m benchmarking.report benchmarking/results/raw/<run>
```

The design choices, full protocol, output formats and benchmark TODOs are in [benchmarking/README.md](benchmarking/README.md).

## Outstanding issues / not yet implemented

**Integration**
- The RAG pipeline now calls `search.retrieve.get_documents`, includes textbook source metadata in its prompt, and is
  safe to import without running a model query.
- `rag_with_verification` (experimental) now answers first and uses SymPy only for a label. The live web page has not been tested
  with it. The connector still needs Elasticsearch, because it looks up sources before answering.
- Decide with the application team whether textbook passages should help explain the finished answer.
- The API is not merged *(`dylan/backend-api-starter`, branched from the initial commit, so it needs a rebase)*. It only has
  the demo answer service; the live RAG adapter, timeouts, CORS origins and deployment config are still to do.
- Citation format mismatch: the API's `Citation.page` has no source, because chunks have `module_id`/`section`/`chapter`
  and no page numbers. The API contract needs to change.
- No frontend yet.

**Verification**
- For a limit, an `evaluation_point` that is present but `null` is parsed as the string `"None"`, instead of falling back to `0`.
- "Verified" can be luck: SymPy may solve a different problem that has the same answer (`ug-0115` in calculus_v2).
- `answers_are_equivalent` and `extract_final_answer_from_response` are no longer used by the pipeline. The check uses Math-Verify.
- Removing `+ C` with a regex can damage unusual answers.
- `parse_expr` evaluates LLM output as code, so it needs to be sandboxed or restricted before the API is public.
- The intent prompt file is read relative to the current directory.

**Retrieval**
- On the holdout questions the right section comes first only 4 times out of 9 (MRR 0.51). The remaining misses depend on meaning
  rather than keywords ("dy/dx with x and y mixed" → implicit differentiation). The next step is hybrid search, combining
  embeddings with the current keyword search.
- Tables in the textbook are skipped during parsing.

**Project setup**
- `sympy` is missing from `requirements.txt`. The dependencies are split between `requirements.txt` and `search/requirements.txt`.
- The default Elasticsearch URL is `http://localhost:9201`, matching `compose.yaml`; `H2FLOW_ES_URL` can override it.
- No CI, lockfile, or agreed Python version.

**Benchmarking**
- The full system on `main` loses 44 points to the raw model on MATH-500. The main causes, in the application code: verification discards
  the model's answer when SymPy disagrees (even when SymPy's intent is wrong), malformed intents crash SymPy, and the prompt
  forces the model to agree with SymPy. See [benchmarking/RESULTS.md](benchmarking/RESULTS.md#recommendations-for-the-system-application-code).
  The benchmark's own TODOs are in [benchmarking/README.md](benchmarking/README.md#todo).
- Raw-model baseline (gemma3:4b): 73.7% on MATH-500, in line with the published 75.6, and 100% on the 27-problem calculus starter set.
  On the harder `calculus_v2` the raw model scores 56.5% (unofficial, one seed). H2flow as it is on `main` has not been run on it. Details are in
  [benchmarking/README.md](benchmarking/README.md#baseline-results) and
  [benchmarking/RESULTS.md](benchmarking/RESULTS.md#harder-calculus-calculus_v2).
