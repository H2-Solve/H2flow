from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama

from answer_check import Check, check_answer
from search.retrieve import get_documents as retrieve_documents
from verification import extract_math_intent

llm = ChatOllama(
    model="gemma3:4b",
    temperature=0
)

prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are a specialized math question-answering assistant.
Use the provided context to answer the question.
Specifically, look for any formulas that may help you answer the question.
For each step, shortly (1 - 2 sentences) explain your reasoning.
If the context does not contain enough information,
do your best to answer the question, but state the limitations."""
    ),
    (
        "human",
        """Context:
{context}

Question:
{question}"""
    )
])

# Writes the answer shown to users. Same limits as the benchmark's base arm.
solver_llm = ChatOllama(
    model="gemma3:4b",
    temperature=0,
    num_ctx=8192,
    num_predict=4096,
    client_kwargs={"timeout": 300}
)

# How many textbook passages the answer may use
PASSAGES = 3

# Used when there are no passages. Same prompt as the benchmark's base arm.
SOLVE_PROMPT = r"""{question}

Please reason step by step, and put your final answer within \boxed{}.
"""

# The problem comes before and after the passages, so the model neither misses it nor mixes it up
# with the passages. Chosen by testing several designs; see benchmarking/RESULTS.md.
PASSAGES_PROMPT = r"""{question}

Reference passages from calculus textbooks, found by an automatic search. They may be irrelevant: if they do not give a formula or method this problem needs, ignore them and do not mention them.

<passages>
{passages}
</passages>

Now solve the problem stated at the top: {question}

Please reason step by step, and put your final answer within \boxed{}.
"""


@dataclass
class VerifiedAnswer:
    answer: str
    label: str                 # verified | disagree | unchecked (see answer_check.py)
    truth: str | None = None   # SymPy's answer, for logs
    reason: str | None = None  # why it is unchecked
    intent: dict | None = None
    truncated: bool = False    # the answer hit the length limit

    @property
    def verified(self) -> bool:
        return self.label == "verified"


def get_documents(query: str, top_k: int = 5, index: str | None = None, es=None, **search_options) -> list[dict]:
    """Retrieve textbook chunks from Elasticsearch for a user question."""
    return retrieve_documents(
        query,
        top_k=top_k,
        index=index or os.environ.get("H2FLOW_ES_INDEX", "textbook-chunks"),
        **({"es": es} if es is not None else {}),
        **search_options,
    )


def get_passages(question: str, top_k: int = PASSAGES, es=None) -> list[dict]:
    """The textbook chunks shown to the model: the best matches that are not exercise lists or glossaries."""
    return get_documents(question, top_k=top_k, es=es, skip_low_value=True)


def format_context(documents):
    """
    Converts Elasticsearch documents into text
    that can be placed into the LLM prompt.
    """
    context = []

    for i, document in enumerate(documents):
        source = " > ".join(
            value for value in (
                document.get("book_id"),
                document.get("chapter"),
                document.get("title"),
                document.get("section"),
            ) if value
        )
        citation = f"Source: {source}\n" if source else ""
        context.append(f"Document {i + 1}:\n{citation}{document.get('text', '')}")

    return "\n\n".join(context)


def build_prompt(query, context):
    """
    Creates the RAG prompt containing the retrieved
    context and user's question.
    """
    return prompt.format(
        context=context,
        question=query
    )


def generate_answer(prompt):
    """
    Sends the prompt to the Ollama model.
    """
    return llm.invoke(prompt)


def rag(query: str, top_k: int = 5, index: str | None = None):
    """
    Complete RAG pipeline.
    """
    documents = get_documents(query, top_k=top_k, index=index)
    context = format_context(documents)
    prompt = build_prompt(query, context)
    answer = generate_answer(prompt)

    return answer


def build_solve_prompt(question: str, documents: list[dict]) -> str:
    """The prompt that asks for the answer, with the passages if there are any."""
    if not documents:
        return SOLVE_PROMPT.replace("{question}", question)
    # one pass, so braces typed in the question or found in a passage stay as they are
    values = {"{question}": question, "{passages}": format_context(documents)}
    return re.sub(r"\{question\}|\{passages\}", lambda m: values[m.group()], PASSAGES_PROMPT)


def rag_with_verification(
    question: str,
    documents: list[dict] | None = None,
    intent_extractor: Callable[[str], dict] = extract_math_intent,
    answer_generator: Callable[[Any], Any] | None = None,
    checker: Callable[[Any, str], Check] = check_answer,
) -> VerifiedAnswer:
    """Solve with textbook passages first, check second.

    The model's answer is always returned; SymPy only labels it. Leave documents out to search for
    passages here, or pass them in ([] answers without passages).
    """
    if documents is None:
        documents = get_passages(question)
    response = (answer_generator or solver_llm.invoke)(build_solve_prompt(question, documents))
    text = str(getattr(response, "content", response))
    metadata = getattr(response, "response_metadata", None) or {}
    if metadata.get("done_reason") == "length":
        return VerifiedAnswer(text, "unchecked", reason="the answer was cut off", truncated=True)

    intent = None
    try:
        intent = intent_extractor(question)
        check = checker(intent, text)
    except Exception as exc:  # the check must never cost the user the answer
        check = Check("unchecked", reason=f"{exc.__class__.__name__}: {exc}")
    return VerifiedAnswer(
        text, check.label, check.truth, check.reason,
        intent if isinstance(intent, dict) else None,
    )


if __name__ == "__main__":
    print(rag("What is the area of a circle with radius 5?").content)
