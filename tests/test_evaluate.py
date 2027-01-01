"""Scoring answers, through the chat API with a faked model."""

import json
import sys
from pathlib import Path

import httpx2
import pytest
from fakes import FakeChatModel, FakeSearch, app_with
from fastapi.testclient import TestClient

from thoth.cli import main
from thoth.evaluate import Question, cites, evaluate, load, problems
from thoth.retrieval import Chunk

EXAMPLE = Path(__file__).parent.parent / "examples/platform-engineering"
QUESTIONS = """
[[question]]
ask = "Right?"
pages = ["a.md"]
facts = [["undo", "roll back"]]

[[question]]
ask = "Wrong page?"
expect = "Use B."
pages = ["b.md"]
facts = ["roll back"]

[[question]]
ask = "Not all found?"
pages = ["a.md", "c.md"]

[[question]]
ask = "Fails once?"
facts = ["roll back"]

[[question]]
ask = "Not in the docs?"
"""


def test_eval_scores_the_search_the_sources_and_the_facts(tmp_path, capsys):
    requests = []

    def gateway(request: httpx2.Request) -> httpx2.Response:
        question = json.loads(request.content)["messages"][-1]["content"]
        requests.append(question)
        if "Fails once?" in question and len([q for q in requests if q == question]) == 1:
            return httpx2.Response(500, json={"error": {"message": "model is down"}})
        return FakeChatModel("To **roll back**, run it [1].")(request)

    (tmp_path / "questions.toml").write_text(QUESTIONS)
    chunks = [Chunk(0.9, f"{name}.md", name, "Text.") for name in "abc"]
    with TestClient(app_with(gateway, FakeSearch(*chunks))) as client:
        # The limit leaves out the third page.
        evaluate(load(tmp_path / "questions.toml"), client, limit=2, runs=2)

    scores, details = capsys.readouterr().out.split("\n\n", 1)
    assert [line.split("?")[-1].split() for line in scores.splitlines()[1:]] == [
        ["yes", "2/2", "2/2"],
        ["yes", "0/2", "2/2"],
        ["no", "2/2", "2/2"],
        ["-", "-", "1/2"],  # one failed request doesn't end the run
        ["-", "-", "0/2"],
    ]
    assert details.startswith("5 of 10 answers were right.")
    wrong_page = (
        "=== Wrong page? (2 of 2)\nProblem: doesn't cite b.md\nExpected: Use B.\n\nTo **roll"
    )
    assert wrong_page in details  # the same wrong answer is only printed once
    assert "=== Fails once? (1 of 2)\nProblem: no answer: 50" in details


def test_eval_says_so_when_thoth_is_not_running(monkeypatch):
    questions = str(EXAMPLE / "questions.toml")
    monkeypatch.setattr(sys, "argv", ["thoth", "eval", questions, "--url", "http://localhost:1"])
    with pytest.raises(SystemExit, match="can't reach thoth at http://localhost:1"):
        main()


@pytest.mark.parametrize(
    ("reply", "right"),
    [
        ("You have **5** minutes.", True),
        ("You have 25 minutes.", False),  # contains "5 minutes"
        ("You have 5 minutes. It was 15 minutes before.", False),
        ("Soon [1].\n\n**Sources**\n- [1] 5 minutes (`a.md`)", False),
    ],
)
def test_facts_have_to_be_in_the_answer_and_wrong_ones_must_not(reply, right):
    question = Question(ask="q", facts=["`5 minutes`"], wrong=["15 minutes"])
    assert (not problems(question, reply)) is right


@pytest.mark.parametrize(
    ("reply", "right"),
    [  # the first three are from a real model
        ("The docs do not cover how much extra you are paid for being on call.", True),
        ("Test it first [1]. The docs don’t provide detailed steps for setting up the VPN.", True),
        ("The exact steps to set up a VPN are not specified in the provided sources. [1]", True),
        ("There is no information about that in the docs.", True),
        ("You get $500 a week, says the docs. This does not include overtime.", False),
    ],
)
def test_a_question_without_pages_or_facts_expects_the_docs_not_to_cover_it(reply, right):
    assert (not problems(Question(ask="q"), reply)) is right


def test_a_page_counts_as_cited_when_the_sources_are_links():
    reply = "Yes [1].\n\n**Sources**\n- [1] [Page](https://docs.example.com/how%20to/page.md)"
    assert cites(Question(ask="q", pages=["how to/page.md"]), reply)


def test_the_sample_questions_load_and_their_pages_exist():
    for question in load(EXAMPLE / "questions.toml"):
        for page in question.pages:
            assert (EXAMPLE / "docs" / page).is_file(), page
