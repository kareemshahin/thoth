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

# "The docs do not cover", "the sources don't include detailed steps", "isn't mentioned", ...
NOT_COVERED = re.compile(
    r"\b(do|does|is|are)(n't| not)\b[^.]{0,40}"
    r"\b(contain|cover|describe|detail|explain|include|mention|provide|say|specif)",
    re.IGNORECASE,
)


class Question(BaseModel):
    """One question. With no pages and no facts, a right answer says the docs don't cover it."""

    model_config = ConfigDict(extra="forbid")

    ask: str
    expect: str = ""  # the right answer in words, for whoever reads the wrong ones
    pages: list[str] = []  # search should find all of them, and the answer should cite one
    facts: list[str | list[str]] = []  # all have to be there; a list means any one of these


class Questions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: list[Question] = Field(min_length=1)


def load(path: Path) -> list[Question]:
    return Questions.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).question


def problems(question: Question, reply: str) -> tuple[list[str], list[str]]:
    """What is wrong with the sources of a reply, and with what it says."""
    answer, _, sources = reply.partition(SOURCES_HEADING)
    # Listed as (`path`), or as a link that ends in the path.
    cited = [p for p in question.pages if f"(`{p}`)" in sources or f"/{quote(p)})" in sources]
    uncited = [] if cited or not question.pages else [f"doesn't cite {' or '.join(question.pages)}"]

    text = " ".join(re.sub(r"[*`]", "", answer).replace("’", "'").split())
    if not question.pages and not question.facts:
        return uncited, [] if NOT_COVERED.search(text) else ["doesn't say the docs don't cover it"]
    missing = []
    for fact in question.facts:
        wordings = [fact] if isinstance(fact, str) else fact
        # Whole words, because "15 minutes" contains "5 minutes".
        if not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I) for w in wordings):
            missing.append(f"doesn't say {' or '.join(map(repr, wordings))}")
    return uncited, missing


def evaluate(questions: list[Question], client: httpx2.Client, *, limit: int, runs: int) -> None:
    """Ask every question several times, and print the scores and the answers that failed."""
    width = max(len(question.ask) for question in questions)
    print(f"{'':{width}}  found  cited  facts")
    right, failed = 0, []
    for question in questions:
        chunks = _get(client.get("/debug/retrieve", params={"q": question.ask, "limit": limit}))
        found = set(question.pages) <= {chunk["path"] for chunk in chunks["chunks"]}
        body = {"model": "thoth", "messages": [{"role": "user", "content": question.ask}]}
        cited = said = 0
        wrong = Counter()  # the same wrong answer often comes back
        for _ in range(runs):
            completion = _get(client.post("/v1/chat/completions", json=body))
            reply = completion["choices"][0]["message"]["content"] or ""
            uncited, missing = problems(question, reply)
            cited += not uncited
            said += not missing
            if uncited or missing:
                wrong["; ".join(uncited + missing), reply] += 1
        right += runs - wrong.total()
        failed += [(question, *answer, times) for answer, times in wrong.items()]
        search = ("yes" if found else "no", f"{cited}/{runs}") if question.pages else ("-", "-")
        # Shown one by one, because a local model takes a while.
        print(f"{question.ask:{width}}  {search[0]:5}  {search[1]:5}  {said}/{runs}", flush=True)

    print(f"\n{right} of {len(questions) * runs} answers were right.")
    for question, why, reply, times in failed:
        print(f"\n=== {question.ask} ({times} of {runs})\nProblem: {why}")
        if question.expect:
            print(f"Expected: {question.expect}")
        print(f"\n{reply}")


def _get(response: httpx2.Response) -> dict:
    if response.is_error:
        raise ValueError(response.json()["error"]["message"])
    return response.json()
