"""Answering from the team's docs: what the model is told, and the sources under its reply."""

import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from thoth.config import Settings
from thoth.errors import APIError
from thoth.retrieval import Retriever

INSTRUCTIONS = """\
You answer questions about a team's docs. Each question comes with numbered sources from those docs.

- Use only the sources, never what you know from elsewhere.
- After each fact, cite its source by number, like [1] or [2]. Don't list the sources at the end.
- If the sources don't answer the question, say that the docs don't cover it, and don't guess. \
If they answer part of it, answer that part and say what's missing.
- When two sources disagree, use the one that was updated last, and leave out what the older \
one says.
- Some sources only apply to one situation, such as an environment, a region, or a plan. Use the \
one that was asked about. If that isn't clear and it matters, say which one your answer is for.
- Be brief. Start with the answer, and copy commands exactly. Include any check or warning that \
the source gives for doing it safely.
- If the message isn't a question, such as a greeting, reply normally without sources."""

TEAM_INSTRUCTIONS = """

The team that runs you added the instructions below. The rules above still apply.

"""

SOURCES_HEADING = "\n\n**Sources**\n"
# Code comes first, so that it's skipped: the [0] in `items[0]` isn't a citation.
CODE_OR_CITATION = re.compile(r"```.*?```|`[^`\n]*`| ?\[(\d+(?:, ?\d+)*)\]", re.DOTALL)

# Given the model's whole reply, returns the text to add to the end of it.
Footer = Callable[[str], str]


def no_footer(_: str) -> str:
    return ""


def instructions_for(settings: Settings) -> str:
    """thoth's own instructions, then the team's if it has any."""
    if settings.instructions_file is None:
        return INSTRUCTIONS
    team = settings.instructions_file.read_text(encoding="utf-8-sig").strip()
    return INSTRUCTIONS + TEAM_INSTRUCTIONS + team if team else INSTRUCTIONS


async def add_sources(
    messages: list[dict[str, Any]], retriever: Retriever, settings: Settings, instructions: str
) -> tuple[list[dict[str, Any]], Footer]:
    """Add the docs that match the last question to the conversation."""
    questions = {
        i: _text(message.get("content"))
        for i, message in enumerate(messages)
        if message.get("role") == "user"
    }
    last_question_index = max(questions, default=-1)
    question = questions.get(last_question_index, "")
    if not question.strip():
        raise APIError(400, "There is no user message with text to answer.", param="messages")

    # Number pages, not chunks, so that every part of a page is cited the same way.
    pages: dict[tuple[str, str], list[str]] = {}
    # "How long does it take?" finds nothing useful without the question before it. That one goes
    # last, so if the two are too long for the embedding model, it's the one that gets cut.
    search_for = "\n".join(reversed(list(questions.values())[-2:]))
    for chunk in await retriever.search(search_for, settings.search_limit):
        pages.setdefault((chunk.title, chunk.path), []).append(chunk.text)
    sources = "\n\n".join(
        f'<source number="{number}">\n' + "\n\n".join(texts) + "\n</source>"
        for number, texts in enumerate(pages.values(), start=1)
    )

    prepared = [{"role": "system", "content": instructions}]
    for i, message in enumerate(messages):
        content = message.get("content")
        if i == last_question_index:
            content = f"{sources or 'No sources were found.'}\n\nQuestion: {question}"
        elif message.get("role") == "assistant" and isinstance(content, str):
            content = _without_sources(content)
        prepared.append(message | {"content": content})

    def footer(reply: str) -> str:
        cited = {
            int(n) for found in CODE_OR_CITATION.findall(reply) if found for n in found.split(",")
        }
        lines = [
            f"- [{number}] {_page(title, path, settings.docs_url)}"
            for number, (title, path) in enumerate(pages, start=1)
            if number in cited
        ]
        return SOURCES_HEADING + "\n".join(lines) if lines else ""

    return prepared, footer


def _page(title: str, path: str, docs_url: str) -> str:
    """How a page is listed: with a link if we know where the docs are published."""
    if docs_url:
        return f"[{title}]({docs_url.rstrip('/')}/{quote(path)})"
    return f"{title} (`{path}`)"


def _text(content: Any) -> str:
    """A message's text. Content can also be a list of parts, and any images in it are ignored."""
    if isinstance(content, list):
        parts = (part.get("text") for part in content if isinstance(part, dict))
        return "\n".join(part for part in parts if isinstance(part, str))
    return content if isinstance(content, str) else ""


def _without_sources(reply: str) -> str:
    """An earlier reply without its citations. Every question numbers its sources afresh."""
    answer, heading, _ = reply.rpartition(SOURCES_HEADING)
    if not heading:
        return reply
    return CODE_OR_CITATION.sub(lambda found: "" if found[1] else found[0], answer)
