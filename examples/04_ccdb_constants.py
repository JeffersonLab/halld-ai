"""Validate CCDB calibration constants for a run range.

Runs two suites against two table shapes:

* ``/PHOTON_BEAM/endpoint_energy`` — one value per run, in GeV.
* ``/BCAL/TimeMeans`` — a 4x5 grid flattened to ``r0_PID`` ... ``r3_m4``.

Run from the repo root (needs network access to hallddb.jlab.org and the
ccdb package importable — see ``sources/ccdb_constants.py``):

    uv run examples/04_ccdb_constants.py [run_min run_max]

The default range is runs 150000-150162 (RunPeriod-2026-06 so far). CCDB is
resolved per run, roughly 10 runs/s on a warm connection.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo-root imports

from expectations import ccdb_constants as ccdb_expectations
from halld_ge.validate import validate
from sources import ccdb_constants

run_min = int(sys.argv[1]) if len(sys.argv) > 2 else 150000
run_max = int(sys.argv[2]) if len(sys.argv) > 2 else 150162

exit_code = 0
for table_path, suite in [
    ("/PHOTON_BEAM/endpoint_energy", ccdb_expectations.build_endpoint_energy()),
    ("/BCAL/TimeMeans", ccdb_expectations.build_bcal_time_means()),
]:
    df = ccdb_constants.table_dataframe(table_path, run_min, run_max)
    print(f"[load] ccdb {table_path}: {len(df)} runs x {len(df.columns)} cols")
    result = validate(
        df,
        suite,
        source="ccdb",
        run_name=f"{suite.name}__runs{run_min}-{run_max}",
    )
    exit_code = exit_code or (0 if result.success else 1)

raise SystemExit(exit_code)
