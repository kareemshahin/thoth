"""Answering from the team's docs: what the model is told, and the sources under its reply."""

import re
from collections.abc import Callable
from typing import Any

from thoth.errors import APIError
from thoth.retrieval import Retriever

SEARCH_LIMIT = 10  # chunks. With 5, one of the sample questions missed a page it needs

INSTRUCTIONS = """\
You answer questions about a team's docs. Each question comes with numbered sources from those docs.

- Use only the sources, never what you know from elsewhere.
- After each fact, cite its source by number, like [1] or [2]. Don't list the sources at the end.
- If the sources don't answer the question, say that the docs don't cover it, and don't guess. \
If they answer part of it, answer that part and say what's missing.
- Some sources are outdated. Ignore ones marked deprecated. When two disagree, use the one that \
was updated last.
- Some sources only apply to one environment, such as staging or production. Use the one that \
was asked about. If that isn't clear and it matters, say which one your answer is for.
- Be brief. Start with the answer, and copy commands exactly.
- If the message isn't a question, such as a greeting, reply normally without sources."""

SOURCES_HEADING = "\n\n**Sources**\n"
CITATION = re.compile(r" ?\[(\d+(?:, ?\d+)*)\]")

# Given the model's whole reply, returns the text to add to the end of it.
Ending = Callable[[str], str]


def no_ending(_: str) -> str:
    return ""


async def ground(
    messages: list[dict[str, Any]], retriever: Retriever
) -> tuple[list[dict[str, Any]], Ending]:
    """Add the docs that match the last question to the conversation."""
    questions = {
        i: _text(message.get("content"))
        for i, message in enumerate(messages)
        if message.get("role") == "user"
    }
    asked = max(questions, default=-1)
    question = questions.get(asked, "")
    if not question.strip():
        raise APIError(400, "There is no user message with text to answer.", param="messages")

    # Number pages, not chunks, so that every part of a page is cited the same way.
    pages: dict[tuple[str, str], list[str]] = {}
    # "How long does it take?" finds nothing useful without the question before it.
    search_for = "\n".join(list(questions.values())[-2:])
    for chunk in await retriever.search(search_for, SEARCH_LIMIT):
        pages.setdefault((chunk.title, chunk.path), []).append(chunk.text)
    sources = "\n\n".join(
        f'<source number="{number}">\n' + "\n\n".join(texts) + "\n</source>"
        for number, texts in enumerate(pages.values(), start=1)
    )

    grounded = [{"role": "system", "content": INSTRUCTIONS}]
    for i, message in enumerate(messages):
        content = message.get("content")
        if i == asked:
            content = f"{sources or 'No sources were found.'}\n\nQuestion: {question}"
        elif message.get("role") == "assistant" and isinstance(content, str):
            content = _without_sources(content)
        grounded.append(message | {"content": content})

    def ending(reply: str) -> str:
        cited = {int(n) for found in CITATION.findall(reply) for n in found.split(",")}
        lines = [
            f"- [{number}] {title} (`{path}`)"
            for number, (title, path) in enumerate(pages, start=1)
            if number in cited
        ]
        return SOURCES_HEADING + "\n".join(lines) if lines else ""

    return grounded, ending


def _text(content: Any) -> str:
    """A message's text. Content can also be a list of parts, and any images in it are ignored."""
    if isinstance(content, list):
        parts = (part.get("text") for part in content if isinstance(part, dict))
        return "\n".join(part for part in parts if isinstance(part, str))
    return content if isinstance(content, str) else ""


def _without_sources(reply: str) -> str:
    """An earlier reply without its citations. Every question numbers its sources afresh."""
    answer, heading, _ = reply.rpartition(SOURCES_HEADING)
    return CITATION.sub("", answer) if heading else reply
