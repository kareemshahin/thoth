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
