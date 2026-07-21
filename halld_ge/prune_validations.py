"""Bound the validation-result history that Data Docs renders.

Validation runs accumulate forever in ``gx/uncommitted/validations/`` (one
directory per suite / run name / run time), and both the Data Docs build
time and the index page grow with them. This script keeps the newest runs
of every suite and deletes the rest, then rebuilds the site from scratch so
no page or index row refers to a deleted result. GE 1.x removed the CLI
that had ``docs clean``, so this is the repo's own pruning job — run it
from cron at whatever cadence keeps the index responsive.

Run from the repo root:

    uv run halld_ge/prune_validations.py [--keep N] [--dry-run]

``--keep`` defaults to 200 run times per suite.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VALIDATIONS_DIR = REPO / "gx/uncommitted/validations"
SITE_DIR = REPO / "gx/uncommitted/data_docs/local_site"


def prune(keep: int, dry_run: bool = False) -> int:
    """Delete all but the newest ``keep`` run times of every suite.

    A "run time" directory is ``<suite>/<run_name>/<run_time>/``; run times
    sort chronologically because GE names them ``YYYYMMDDTHHMMSS...Z``.

    :param keep: how many run-time directories to keep per suite.
    :param dry_run: if True, only report what would be deleted.
    :return: number of run-time directories deleted.
    """
    deleted = 0
    for suite_dir in sorted(VALIDATIONS_DIR.iterdir()) if VALIDATIONS_DIR.exists() else []:
        if not suite_dir.is_dir():
            continue
        run_times = sorted(
            (rt for run_name in suite_dir.iterdir() if run_name.is_dir()
             for rt in run_name.iterdir() if rt.is_dir()),
            key=lambda rt: rt.name,
        )
        for run_time in run_times[: max(0, len(run_times) - keep)]:
            print(f"[prune] {'would delete' if dry_run else 'delete'} "
                  f"{run_time.relative_to(VALIDATIONS_DIR)}")
            if not dry_run:
                shutil.rmtree(run_time)
            deleted += 1
        if not dry_run:
            # Drop run-name directories that lost their last run time.
            for run_name in suite_dir.iterdir():
                if run_name.is_dir() and not any(run_name.iterdir()):
                    run_name.rmdir()
    return deleted


def rebuild_site() -> None:
    """Rebuild Data Docs from scratch so deleted results leave no pages."""
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    import great_expectations as gx

    context = gx.get_context(mode="file", project_root_dir=str(REPO))
    context.build_data_docs()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", type=int, default=200,
                        help="run times to keep per suite (default: %(default)s)")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be deleted without deleting")
    args = parser.parse_args()

    deleted = prune(args.keep, args.dry_run)
    print(f"[prune] {deleted} run(s) {'would be ' if args.dry_run else ''}deleted")
    if deleted and not args.dry_run:
        rebuild_site()
        print("[prune] Data Docs rebuilt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
