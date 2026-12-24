"""Command line entry point: python -m creepwatch run."""

from __future__ import annotations

import argparse

from .pipeline import run


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="creepwatch", description="CreepWatch: from millimetres to lead time")
    sub = parser.add_subparsers(dest="command")
    p_run = sub.add_parser("run", help="rebuild synthetic worlds, model, backtest and static site")
    p_run.add_argument("--force-synthetic", action="store_true", help="regenerate the synthetic worlds cache")
    p_run.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    if args.command in (None, "run"):
        run(force_synthetic=getattr(args, "force_synthetic", False), verbose=not getattr(args, "quiet", False))
    else:
        parser.error(f"unknown command: {args.command}")
