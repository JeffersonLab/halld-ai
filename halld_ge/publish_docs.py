"""Mirror the built Data Docs site to the directory a web server serves.

The GE site is static HTML under ``gx/uncommitted/data_docs/local_site``.
Publishing is a one-way mirror of that directory to a target path: new and
changed files are copied, files that no longer exist in the source (for
example pages removed by ``prune_validations.py``) are deleted from the
target.

Run from the repo root:

    uv run halld_ge/publish_docs.py [target_dir]

The target comes from the argument, or the ``HALLD_GE_SITE_DIR``
environment variable if no argument is given.
"""

from __future__ import annotations

import filecmp
import os
import shutil
import sys
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parents[1] / "gx/uncommitted/data_docs/local_site"


def mirror(source: Path, target: Path) -> tuple[int, int]:
    """Make ``target`` an exact copy of ``source``.

    :param source: directory holding the built site.
    :param target: directory the web server serves; created if missing.
    :return: (files copied, files/directories deleted).
    """
    copied = 0
    deleted = 0
    target.mkdir(parents=True, exist_ok=True)

    source_files = {p.relative_to(source) for p in source.rglob("*") if p.is_file()}
    for rel in source_files:
        src, dst = source / rel, target / rel
        if not dst.exists() or not filecmp.cmp(src, dst, shallow=True):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1

    for path in sorted(target.rglob("*"), reverse=True):
        rel = path.relative_to(target)
        if path.is_file() and rel not in source_files:
            path.unlink()
            deleted += 1
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
            deleted += 1
    return copied, deleted


def main() -> int:
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])
    elif os.environ.get("HALLD_GE_SITE_DIR"):
        target = Path(os.environ["HALLD_GE_SITE_DIR"])
    else:
        print(
            "No target: pass a directory argument or set HALLD_GE_SITE_DIR.",
            file=sys.stderr,
        )
        return 2
    if not (SITE_DIR / "index.html").exists():
        print(f"No built site at {SITE_DIR}; run a validation first.", file=sys.stderr)
        return 1
    copied, deleted = mirror(SITE_DIR, target)
    print(f"[publish] {target}: {copied} files copied, {deleted} removed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
