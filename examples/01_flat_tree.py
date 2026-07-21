"""Validate a GlueX flat ROOT tree with Great Expectations.

Reads the flat tree into a DataFrame (one row per particle combo), runs the
``gluex_flat_tree__pippim`` suite against it, and records the result in the
``gx/`` project and the Data Docs.

Run from the repo root:

    uv run examples/01_flat_tree.py [path/to/flat_tree.root]

The default input is the reference file ``data/gluex/flat_data.root``
(run 31000, 14,407 combos).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo-root imports

from expectations import flat_tree as flat_tree_expectations
from halld_ge.validate import validate
from sources.flat_tree import flat_tree_to_dataframe

root_path = sys.argv[1] if len(sys.argv) > 1 else "data/gluex/flat_data.root"

df = flat_tree_to_dataframe(root_path)
tree_name = df.attrs["tree_name"]
run_number = int(df["run"].iloc[0]) if "run" in df.columns and len(df) else -1
print(f"[load] {tree_name}: {len(df)} rows x {len(df.columns)} cols  (run {run_number})")

result = validate(
    df,
    flat_tree_expectations.build(),
    source="gluex_flat_tree",
    run_name=f"run{run_number}__{tree_name}",
)
raise SystemExit(0 if result.success else 1)
