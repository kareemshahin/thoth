"""Scoring thoth's answers to a file of questions, by asking it through its API.

The checks are simple on purpose (see decision 23): they can tell that the key facts are there, but
not that an answer is clumsy or adds something the docs don't say.
"""

import re
import tomllib
from collections import Counter
from pathlib import Path
from urllib.parse import quote

import httpx2
from pydantic import BaseModel, ConfigDict, Field

from thoth.answers import SOURCES_HEADING

# "The docs do not cover", "isn't mentioned in the sources", "no information in the docs", ...
DOCS = re.compile(r"\b(docs?|documents?|documentation|sources?)\b", re.IGNORECASE)
NOT_COVERED = re.compile(
    r"\b(do|does|is|are)(n't| not)\b.{0,40}"
    r"\b(contain|cover|describe|detail|explain|include|mention|provide|say|specif)"
    r"|\bno (information|mention)\b|\b(can't|cannot|couldn't|could not) find\b",
    re.IGNORECASE,
)


class Question(BaseModel):
    """One question. With no pages and no facts, a right answer says the docs don't cover it."""

    model_config = ConfigDict(extra="forbid")

    ask: str
    expect: str = ""  # the right answer in words, for whoever reads the wrong ones
    pages: list[str] = []  # search should find all of them, and the answer should cite one
    facts: list[str | list[str]] = []  # all have to be there; a list means any one of these
    wrong: list[str] = []  # none of these may be there, such as an outdated answer


class Questions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: list[Question] = Field(min_length=1)


def load(path: Path) -> list[Question]:
    return Questions.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).question


def problems(question: Question, reply: str) -> list[str]:
    """What is wrong with a reply, apart from its sources. Nothing, if it's right."""
    text = _plain(reply.partition(SOURCES_HEADING)[0])
    if not question.pages and not question.facts:
        sentences = re.split(r"(?<=[.!?])\s", text)
        if not any(DOCS.search(s) and NOT_COVERED.search(s) for s in sentences):
            return ["doesn't say the docs don't cover it"]
    found = [f"says {wording!r}" for wording in question.wrong if _says(text, wording)]
    for fact in question.facts:
        wordings = [fact] if isinstance(fact, str) else fact
        if not any(_says(text, wording) for wording in wordings):
            found.append(f"doesn't say {' or '.join(map(repr, wordings))}")
    return found


def cites(question: Question, reply: str) -> bool:
    """Whether a reply lists one of the pages, as (`path`) or as a link that ends in the path."""
    sources = reply.partition(SOURCES_HEADING)[2]
    return any(f"(`{p}`)" in sources or f"/{quote(p)})" in sources for p in question.pages)


def evaluate(questions: list[Question], client: httpx2.Client, *, limit: int, runs: int) -> None:
    """Ask every question several times, and print the scores and the answers that failed."""
    # Search for everything first. It's quick, and it fails if the stack is down or has no docs.
    found = []
    for question in questions:
        result = _json(client.get("/debug/retrieve", params={"q": question.ask, "limit": limit}))
        found.append(set(question.pages) <= {chunk["path"] for chunk in result["chunks"]})

    width = max(len(question.ask) for question in questions)
    print(f"{'':{width}}  found  cited  facts")
    right, failed = 0, []
    for question, all_found in zip(questions, found, strict=True):
        cited = said = 0
        wrong = Counter()  # the same wrong answer often comes back
        for _ in range(runs):
            body = {"model": "thoth", "messages": [{"role": "user", "content": question.ask}]}
            try:
                completion = _json(client.post("/v1/chat/completions", json=body))
            except (httpx2.TransportError, ValueError) as exc:  # one failure shouldn't end the run
                wrong[f"no answer: {exc or type(exc).__name__}", ""] += 1
                continue
            reply = completion["choices"][0]["message"]["content"] or ""
            why = problems(question, reply)
            said += not why
            if question.pages:
                if cites(question, reply):
                    cited += 1
                else:
                    why = [f"doesn't cite {' or '.join(question.pages)}", *why]
            if why:
                wrong["; ".join(why), reply] += 1
        right += runs - wrong.total()
        failed += [(question, *answer, times) for answer, times in wrong.items()]
        pages = ("yes" if all_found else "no", f"{cited}/{runs}") if question.pages else ("-", "-")
        # Shown one by one, because a local model takes a while.
        print(f"{question.ask:{width}}  {pages[0]:5}  {pages[1]:5}  {said}/{runs}", flush=True)

    print(f"\n{right} of {len(questions) * runs} answers were right.")
    for question, why, reply, times in failed:
        print(f"\n=== {question.ask} ({times} of {runs})\nProblem: {why}")
        if question.expect:
            print(f"Expected: {question.expect}")
        if reply:
            print(f"\n{reply}")


def _plain(text: str) -> str:
    """Text without Markdown's * and `, curly apostrophes, or line breaks."""
    return " ".join(re.sub(r"[*`]", "", text).replace("’", "'").split())


def _says(text: str, wording: str) -> bool:
    """Whether the text has these whole words: "15 minutes" doesn't say "5 minutes"."""
    return bool(re.search(rf"(?<!\w){re.escape(_plain(wording))}(?!\w)", text, re.IGNORECASE))


def _json(response: httpx2.Response) -> dict:
    if response.is_error:
        raise ValueError(f"{response.status_code} from {response.url}: {response.text[:300]}")
    return response.json()
