"""Personal Finance Tracker - command-line entry point.

Usage: python main.py <command> [options]   (see ``python main.py --help``)

This module wires the pieces together: it parses arguments, opens the
database, runs the chosen command and turns any expected error into a short
message plus a predictable exit code, never a raw stack trace.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path

from cli.commands import build_services, dispatch
from cli.parser import build_parser
from config import EXIT_ERROR, EXIT_INTERRUPTED, EXIT_OK, default_database_path
from database import Database
from exceptions import FinanceTrackerError


def _make_output_safe() -> None:
    """Stop unusual characters from crashing output on legacy consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def _silence_closed_pipe() -> None:
    """After ``main.py list | head`` closes the pipe, avoid a second error at exit."""
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    except (OSError, ValueError):
        pass


def main(argv: Sequence[str] | None = None) -> int:
    """Run the application and return the process exit code."""
    _make_output_safe()
    args = build_parser().parse_args(argv)  # argparse exits with code 2 on bad usage
    try:
        database = Database(Path(args.db) if args.db else default_database_path())
        database.initialize()  # safe to repeat; never deletes existing data
        return dispatch(args, build_services(database))
    except FinanceTrackerError as error:
        if args.debug:
            raise
        print(f"Error: {error}", file=sys.stderr)
        return error.exit_code
    except BrokenPipeError:
        _silence_closed_pipe()
        return EXIT_OK
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return EXIT_INTERRUPTED
    except Exception as error:  # last resort: never show a raw traceback
        if args.debug:
            raise
        print(
            f"Unexpected internal error ({error.__class__.__name__}). "
            "Re-run with --debug for details.",
            file=sys.stderr,
        )
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
