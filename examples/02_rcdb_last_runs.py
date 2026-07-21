"""Validate run conditions for the last 20 runs in RCDB.

This is the "as data comes in" mode: fetch the most recent runs, keep the
production ones, and run the ``rcdb_run_conditions`` suite against them.

Run from the repo root (needs network access to hallddb.jlab.org):

    uv run examples/02_rcdb_last_runs.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo-root imports

from expectations import rcdb_conditions as rcdb_expectations
from halld_ge.validate import validate
from sources import rcdb_conditions

df = rcdb_conditions.last_runs(20, production_only=True)
print(f"[load] rcdb: {len(df)} production runs of the last 20, {len(df.columns)} conditions")

result = validate(
    df,
    rcdb_expectations.build(),
    source="rcdb",
    run_name="rcdb__last20runs",
)
raise SystemExit(0 if result.success else 1)
