from __future__ import annotations

import os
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

# The answer comes from the model alone: no textbook context and no SymPy result in the prompt.
# See benchmarking/RESULTS.md. Same prompt and limits as the benchmark's base arm.
solver_llm = ChatOllama(
    model="gemma3:4b",
    temperature=0,
    num_ctx=8192,
    num_predict=4096,
    client_kwargs={"timeout": 300}
)

SOLVE_PROMPT = r"""{question}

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


def get_documents(query: str, top_k: int = 5, index: str | None = None, es=None) -> list[dict]:
    """Retrieve textbook chunks from Elasticsearch for a user question."""
    return retrieve_documents(
        query,
        top_k=top_k,
        index=index or os.environ.get("H2FLOW_ES_INDEX", "textbook-chunks"),
        **({"es": es} if es is not None else {}),
    )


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


def rag_with_verification(
    question: str,
    intent_extractor: Callable[[str], dict] = extract_math_intent,
    answer_generator: Callable[[Any], Any] | None = None,
    checker: Callable[[Any, str], Check] = check_answer,
) -> VerifiedAnswer:
    """Solve first, check second. The model's answer is always returned; SymPy only labels it."""
    # .replace, not .format: the prompt contains \boxed{}
    response = (answer_generator or solver_llm.invoke)(
        SOLVE_PROMPT.replace("{question}", question)
    )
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
