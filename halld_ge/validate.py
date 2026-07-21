"""Shared Great Expectations plumbing for the halld-ai examples.

Every example does the same five things with GE: open the file-backed context
under ``gx/``, register its DataFrame as an asset, bind suite and batch into a
validation definition, run a checkpoint under a chosen run name, and rebuild
the Data Docs. :func:`validate` holds those steps so an example is only
"fetch a DataFrame, build a suite, call validate". It is a helper, not a
framework: no registry, no plugin discovery, no config file, no CLI.
"""

from __future__ import annotations

import json
from pathlib import Path

import great_expectations as gx
import pandas as pd
from great_expectations.checkpoint import Checkpoint
from great_expectations.checkpoint.checkpoint import CheckpointResult
from great_expectations.core.expectation_suite import ExpectationSuite
from great_expectations.core.run_identifier import RunIdentifier
from great_expectations.data_context.types.resource_identifiers import (
    ExpectationSuiteIdentifier,
)

from halld_ge import results_table

# Repo root. The GE project lives in <repo>/gx, raw result JSON in
# <repo>/results.
REPO = Path(__file__).resolve().parents[1]
RESULTS_DIR = REPO / "results"

# All examples share one pandas datasource; each data kind is one asset
# under it, so the Data Docs index groups runs by asset name.
DATASOURCE_NAME = "halld"


def validate(
    df: pd.DataFrame,
    suite: ExpectationSuite,
    source: str,
    run_name: str,
) -> CheckpointResult:
    """Validate a DataFrame against a suite and record the result.

    :param df: the data to validate, one row per unit the suite talks about
        (combo, run, ...).
    :param suite: the expectations to run. Stored/updated in
        ``gx/expectations/<suite.name>.json``.
    :param source: asset name for this data kind (for example ``"rcdb"``).
        Shown as the Asset column in the Data Docs index.
    :param run_name: identifies this validation run in the results store and
        the Data Docs index, for example ``"rcdb__last20runs"``. Re-using a
        run name adds a new timestamped entry rather than replacing the old
        one.
    :return: the GE checkpoint result; ``result.success`` is the overall
        pass/fail.
    """
    context = gx.get_context(mode="file", project_root_dir=str(REPO))

    # Datasource / asset / batch definition, created on first use.
    if DATASOURCE_NAME in context.data_sources.all():
        datasource = context.data_sources.get(DATASOURCE_NAME)
    else:
        datasource = context.data_sources.add_pandas(DATASOURCE_NAME)
    try:
        asset = datasource.get_asset(source)
    except LookupError:
        asset = datasource.add_dataframe_asset(source)
    if "whole_frame" in [b.name for b in asset.batch_definitions]:
        batch_def = asset.get_batch_definition("whole_frame")
    else:
        batch_def = asset.add_batch_definition_whole_dataframe("whole_frame")

    suite = context.suites.add_or_update(suite)

    validation_definition = context.validation_definitions.add_or_update(
        gx.ValidationDefinition(
            data=batch_def, suite=suite, name=f"{suite.name}_validation"
        )
    )
    checkpoint = context.checkpoints.add_or_update(
        Checkpoint(
            name=f"{suite.name}_checkpoint",
            validation_definitions=[validation_definition],
            actions=[],
            result_format="SUMMARY",
        )
    )

    result = checkpoint.run(
        batch_parameters={"dataframe": df},
        run_id=RunIdentifier(run_name=run_name),
    )

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{run_name}.json"
    out.write_text(json.dumps(result.describe_dict(), indent=2, default=str))

    exported_rows = results_table.append(result, stage=source)

    # Incremental Data Docs build: render only this run's result pages and
    # this suite's contract page. A full build renders every result ever
    # stored and gets slower with each run; the index is refreshed either way.
    context.build_data_docs(
        resource_identifiers=list(result.run_results.keys())
        + [ExpectationSuiteIdentifier(name=suite.name)]
    )

    print(f"[validate] {suite.name}  success={result.success}")
    _print_failures(result)
    print(f"[results]  {out.relative_to(REPO)}")
    print(f"[trends]   {exported_rows} rows -> {results_table.DB_PATH.relative_to(REPO)}")
    docs = REPO / "gx" / "uncommitted" / "data_docs" / "local_site" / "index.html"
    if docs.exists():
        print(f"[datadocs] {docs.relative_to(REPO)}")
    return result


def _print_failures(result: CheckpointResult) -> None:
    """Print the pass count and one line per failed expectation."""
    for vres in result.describe_dict().get("validation_results", []):
        stats = vres.get("statistics", {})
        print(
            f"           expectations: {stats.get('successful_expectations')}/"
            f"{stats.get('evaluated_expectations')} passed"
        )
        for exp in vres.get("expectations", []):
            if not exp.get("success", True):
                kwargs = exp.get("kwargs", {})
                column = kwargs.get("column", kwargs.get("columns", "<table>"))
                print(f"             FAIL  {exp.get('expectation_type')}  [{column}]")
