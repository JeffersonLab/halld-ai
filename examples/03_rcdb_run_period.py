"""Validate run conditions for a whole RCDB run period.

Fetches every production run of one run period (default: the current one)
and runs the ``rcdb_run_conditions`` suite against them. The suite's
data-derived thresholds are seeded per run period; see
``expectations/rcdb_conditions.py`` for the seed provenance.

Run from the repo root (needs network access to hallddb.jlab.org):

    uv run examples/03_rcdb_run_period.py [RunPeriod-2026-06]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo-root imports

from expectations import rcdb_conditions as rcdb_expectations
from halld_ge.validate import validate
from sources import rcdb_conditions

period_name = sys.argv[1] if len(sys.argv) > 1 else None

df = rcdb_conditions.run_period(period_name, production_only=True)
period = df.attrs["run_period"]
print(f"[load] rcdb: {len(df)} production runs of {period}, {len(df.columns)} conditions")

result = validate(
    df,
    rcdb_expectations.build(),
    source="rcdb",
    run_name=f"rcdb__{period}",
)
raise SystemExit(0 if result.success else 1)
