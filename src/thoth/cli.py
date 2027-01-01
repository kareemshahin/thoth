"""The `thoth` command."""

import argparse
import sys
from pathlib import Path

import httpx2
import openai
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from thoth.config import Settings
from thoth.evaluate import evaluate, load
from thoth.ingest import ingest


def main() -> None:
    parser = argparse.ArgumentParser(prog="thoth")
    commands = parser.add_subparsers(required=True, metavar="command")
    command = commands.add_parser("ingest", help="load a folder of Markdown pages")
    command.set_defaults(run=_ingest)
    command.add_argument("folder", type=Path)
    command.add_argument(
        "--rebuild",
        action="store_true",
        help="process every page again, for when the embedding model or the splitting changes",
    )
    command = commands.add_parser("eval", help="score the answers to a file of questions")
    command.set_defaults(run=_eval)
    command.add_argument("questions", type=Path)
    command.add_argument("--runs", type=int, default=3, help="times to ask each one (default: 3)")
    command.add_argument("--url", default="http://localhost:8000", help="where thoth is running")
    args = parser.parse_args()
    args.run(args)


def _ingest(args: argparse.Namespace) -> None:
    try:
        result = ingest(args.folder, Settings(), rebuild=args.rebuild)
    except openai.APITimeoutError:  # a kind of APIConnectionError, so it has to come first
        sys.exit("Ingestion failed: the embedding model took too long to respond.")
    except openai.APIConnectionError:
        sys.exit("Ingestion failed: can't reach the model gateway. Is the stack up?")
    except OperationalError as exc:
        sys.exit(f"Ingestion failed: can't use the database. Is the stack up?\n{exc.orig}")
    except SQLAlchemyError as exc:
        reason = str(getattr(exc, "orig", None) or exc)  # without the SQL, which can be huge
        if "dimensions" in reason:
            reason += "\nIf you changed the embedding model, run it again with --rebuild."
        sys.exit(f"Ingestion failed: {reason}")
    except (openai.APIError, ValueError) as exc:
        sys.exit(f"Ingestion failed: {exc}")
    print(
        f"{result.added} pages added, {result.changed} changed, {result.removed} removed, "
        f"{result.unchanged} unchanged. {result.chunks} chunks saved."
    )


def _eval(args: argparse.Namespace) -> None:
    settings = Settings()
    try:
        questions = load(args.questions)
        with httpx2.Client(base_url=args.url, timeout=settings.gateway_timeout) as client:
            evaluate(questions, client, limit=settings.search_limit, runs=args.runs)
    except httpx2.TimeoutException:
        sys.exit("Scoring failed: thoth took too long to respond.")
    except httpx2.TransportError:
        sys.exit(f"Scoring failed: can't reach thoth at {args.url}. Is the stack up?")
    except (OSError, ValueError) as exc:
        sys.exit(f"Scoring failed: {exc}")
