"""The `thoth` command."""

import argparse
import sys
from pathlib import Path

import openai
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from thoth.config import Settings
from thoth.ingest import ingest


def main() -> None:
    parser = argparse.ArgumentParser(prog="thoth")
    commands = parser.add_subparsers(required=True, metavar="command")
    command = commands.add_parser("ingest", help="load a folder of Markdown pages")
    command.add_argument("folder", type=Path)
    command.add_argument(
        "--rebuild",
        action="store_true",
        help="process every page again, for when the embedding model or the splitting changes",
    )
    args = parser.parse_args()

    try:
        result = ingest(args.folder, Settings(), rebuild=args.rebuild)
    except openai.APIConnectionError:
        sys.exit("Ingestion failed: can't reach the model gateway. Is the stack up?")
    except OperationalError as exc:
        sys.exit(f"Ingestion failed: can't use the database. Is the stack up?\n{exc.orig}")
    except (openai.APIError, SQLAlchemyError, ValueError) as exc:
        sys.exit(f"Ingestion failed: {exc}")
    print(
        f"{result.added} pages added, {result.changed} changed, {result.removed} removed, "
        f"{result.unchanged} unchanged. {result.chunks} chunks saved."
    )
