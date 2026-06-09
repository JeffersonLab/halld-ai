"""End-to-end: GlueX flat ROOT tree -> pandas -> Great Expectations validation.

Run:

    uv run python -m halld_ge.run_flat_tree data/gluex/flat_data.root

What it does
------------
1. Reads the flat tree into a DataFrame (``halld_ge.convert``).
2. Opens a *file-backed* GE context under ``./gx`` so suites, validation
   definitions and Data Docs are persisted and git-versionable.
3. Registers an in-memory pandas datasource + dataframe asset + batch.
4. Builds the GlueX flat-tree expectation suite (``halld_ge.suites``).
5. Runs a Checkpoint, writes the raw ValidationResult JSON to
   ``results/<run_id>.json`` and (re)builds the HTML Data Docs.

The ``run_id`` is keyed by Hall D coordinates (run number + tree name) so
results from old data (backfill) and new data (as it fills) accumulate in the
same store and can be compared over time.
"""

from __future__ import annotations

import json
from pprint import pprint
import sys
from pathlib import Path

import great_expectations as gx
from great_expectations.checkpoint import Checkpoint
from great_expectations.core.run_identifier import RunIdentifier

from halld_ge.convert import flat_tree_to_dataframe
from halld_ge.suites import build_flat_tree_suite

REPO = Path(__file__).resolve().parents[2]
GX_DIR = REPO / "gx"
RESULTS_DIR = REPO / "results"


def main(root_path: str) -> int:
    df = flat_tree_to_dataframe(root_path)
    tree_name = df.attrs["tree_name"]
    run_number = int(df["run"].iloc[0]) if "run" in df.columns and len(df) else -1
    print(f"[load] {tree_name}: {len(df)} rows x {len(df.columns)} cols  (run {run_number})")

    GX_DIR.mkdir(exist_ok=True)
    RESULTS_DIR.mkdir(exist_ok=True)
    context = gx.get_context(mode="file", project_root_dir=str(REPO))

    # --- datasource / asset / batch (fluent API) ---------------------------
    ds_name = "gluex_pandas"
    datasource = (
        context.data_sources.add_pandas(ds_name)
        if ds_name not in context.data_sources.all()
        else context.data_sources.get(ds_name)
    )
    asset_name = "flat_tree"
    try:
        asset = datasource.get_asset(asset_name)
    except LookupError:
        asset = datasource.add_dataframe_asset(asset_name)
    batch_def = (
        asset.add_batch_definition_whole_dataframe("whole_frame")
        if "whole_frame" not in [b.name for b in asset.batch_definitions]
        else asset.get_batch_definition("whole_frame")
    )

    # --- suite -------------------------------------------------------------
    suite = build_flat_tree_suite()
    suite = context.suites.add_or_update(suite)

    # --- validation definition + checkpoint --------------------------------
    vd_name = "gluex_flat_tree_validation"
    validation_definition = gx.ValidationDefinition(
        data=batch_def, suite=suite, name=vd_name
    )
    validation_definition = context.validation_definitions.add_or_update(
        validation_definition
    )

    cp_name = "gluex_flat_tree_checkpoint"
    checkpoint = Checkpoint(
        name=cp_name,
        validation_definitions=[validation_definition],
        actions=[],  # Data Docs rebuilt explicitly below for portability
        result_format="SUMMARY",
    )
    checkpoint = context.checkpoints.add_or_update(checkpoint)

    run_id = RunIdentifier(run_name=f"run{run_number}__{tree_name}")
    result = checkpoint.run(
        batch_parameters={"dataframe": df},
        run_id=run_id,
    )

    # --- persist results ---------------------------------------------------
    out = RESULTS_DIR / f"run{run_number}__{tree_name}.json"
    out.write_text(json.dumps(result.describe_dict(), indent=2, default=str))

    context.build_data_docs()

    print(f"[validate] success={result.success}")
    _print_summary(result)
    print(f"[results]  {out.relative_to(REPO)}")
    docs = GX_DIR / "uncommitted" / "data_docs" / "local_site" / "index.html"
    if docs.exists():
        print(f"[datadocs] {docs.relative_to(REPO)}")
    return 0 if result.success else 1


def _print_summary(result) -> None:
    d = result.describe_dict()
    for run_name, rd in d.get("validation_results", {}).items() if isinstance(
        d.get("validation_results"), dict
    ) else []:
        pass
    # describe_dict shape: top-level has 'statistics' per validation; print per-expectation outcome
    for vres in _iter_validation_results(d):
        stats = vres.get("statistics", {})
        print(
            f"           expectations: {stats.get('successful_expectations')}/"
            f"{stats.get('evaluated_expectations')} passed"
        )
        for exp in vres.get("expectations", []):
            if not exp.get("success", True):
                kwargs = exp.get("kwargs", {})
                col = kwargs.get("column", kwargs.get("columns", "<table>"))
                print(f"             FAIL  {exp.get('expectation_type')}  [{col}]")


def _iter_validation_results(d: dict):
    vr = d.get("validation_results")
    if isinstance(vr, list):
        yield from vr
    elif isinstance(vr, dict):
        yield from vr.values()
    elif "expectations" in d:
        yield d


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "data/gluex/flat_data.root"
    raise SystemExit(main(path))
