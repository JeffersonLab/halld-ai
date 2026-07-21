"""Cross-database check: RCDB beam energy (MeV) vs CCDB endpoint energy (GeV).

Fetches both values for the production runs of the current run period,
merges them per run, and validates that they agree to 0.5%. RCDB runs
without an EPICS beam-energy reading (recorded as -1) are left out of the
comparison.

Run from the repo root (needs network access to hallddb.jlab.org and the
ccdb package importable — see ``sources/ccdb_constants.py``):

    uv run examples/05_beam_energy_consistency.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo-root imports

from expectations import beam_energy_consistency
from halld_ge.validate import validate
from sources import ccdb_constants, rcdb_conditions

rcdb_df = rcdb_conditions.run_period(production_only=True)
period = rcdb_df.attrs["run_period"]
rcdb_df = rcdb_df[rcdb_df["beam_energy"] > 0][["run", "beam_energy"]]
print(f"[load] rcdb: {len(rcdb_df)} production runs of {period} with a beam-energy reading")

run_min, run_max = int(rcdb_df["run"].min()), int(rcdb_df["run"].max())
ccdb_df = ccdb_constants.table_dataframe(
    "/PHOTON_BEAM/endpoint_energy", run_min, run_max
)[["run", "PHOTON_BEAM_ENDPOINT_ENERGY"]]
print(f"[load] ccdb: endpoint energy for {len(ccdb_df)} runs in {run_min}-{run_max}")

df = rcdb_df.merge(ccdb_df, on="run")
df["beam_energy_ratio"] = df["beam_energy"] / (
    df["PHOTON_BEAM_ENDPOINT_ENERGY"] * 1000.0
)
print(f"[merge] {len(df)} runs with both values")

result = validate(
    df,
    beam_energy_consistency.build(),
    source="cross_check",
    run_name=f"beam_energy_rcdb_ccdb__{period}",
)
raise SystemExit(0 if result.success else 1)
