"""Scoring answers, through the chat API with a faked model."""

from pathlib import Path

import pytest
from fakes import FakeChatModel, FakeSearch, app_with
from fastapi.testclient import TestClient

from thoth.evaluate import Question, evaluate, load, problems
from thoth.retrieval import Chunk

EXAMPLE = Path(__file__).parent.parent / "examples/platform-engineering"


def test_scores_say_whether_the_search_or_the_answer_went_wrong(capsys):
    questions = [
        Question(ask="Right?", pages=["deploys/rollbacks.md"], facts=[["undo", "roll back"]]),
        Question(ask="Wrong page?", expect="Use B.", pages=["deploys/jenkins.md"], facts=["B"]),
        Question(ask="Not found?", pages=["deploys/rollbacks.md", "missing.md"]),
        Question(ask="Not in the docs?"),
    ]
    model = FakeChatModel("To **roll back**, run it [1].")
    search = FakeSearch(
        Chunk(0.9, "deploys/rollbacks.md", "Rolling back", "Run it."),
        Chunk(0.8, "deploys/jenkins.md", "Jenkins", "Press Rebuild."),
    )
    with TestClient(app_with(model, search)) as client:
        evaluate(questions, client, limit=10, runs=2)

    scores, details = capsys.readouterr().out.split("\n\n", 1)
    assert [line.split("?")[-1].split() for line in scores.splitlines()[1:]] == [
        ["yes", "2/2", "2/2"],
        ["yes", "0/2", "0/2"],
        ["no", "2/2", "2/2"],
        ["-", "-", "0/2"],
    ]
    assert details.startswith("4 of 8 answers were right.")
    assert (
        "=== Wrong page? (2 of 2)\nProblem: doesn't cite deploys/jenkins.md; doesn't say 'B'\n"
        in details
    )
    assert details.count("===") == 2  # the same wrong answer is only printed once


@pytest.mark.parametrize(
    ("reply", "right"),
    [
        ("You have **5 minutes**.", True),
        ("You have 15 minutes.", False),  # contains "5 minutes"
        ("You have `5\nminutes`.", True),
    ],
)
def test_facts_match_whole_words_whatever_the_formatting(reply, right):
    assert (problems(Question(ask="q", facts=["5 minutes"]), reply) == ([], [])) is right


@pytest.mark.parametrize(
    ("reply", "right"),
    [  # from a real model
        ("The docs do not cover how much extra you are paid for being on call.", True),
        ("Test it first [1]. The docs don’t provide detailed steps for setting up the VPN.", True),
        ("The exact steps to set up a VPN are not specified in the provided sources. [1]", True),
        ("To set up a VPN, open the Access Portal [1].", False),
    ],
)
def test_a_question_without_pages_or_facts_expects_the_docs_not_to_cover_it(reply, right):
    assert (problems(Question(ask="q"), reply) == ([], [])) is right


def test_a_page_counts_as_cited_when_the_sources_are_links():
    reply = "Yes [1].\n\n**Sources**\n- [1] [Page](https://docs.example.com/how%20to/page.md)"
    assert problems(Question(ask="q", pages=["how to/page.md"]), reply) == ([], [])


def test_the_sample_questions_load_and_their_pages_exist():
    for question in load(EXAMPLE / "questions.toml"):
        for page in question.pages:
            assert (EXAMPLE / "docs" / page).is_file(), page
