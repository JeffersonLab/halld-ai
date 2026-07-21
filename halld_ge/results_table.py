"""Append validation results to a SQLite table for trend dashboards.

Data Docs shows runs as rows but never a metric over time. This exporter
writes one row per expectation per validation run to
``results/validations.sqlite``; Grafana (or any SQL client) reads that
table to plot pass rates and observed values across runs. See
``grafana/`` for a provisioned dashboard.

Schema — table ``validation_results``:

    run_time            ISO 8601 UTC time of the validation run
    run_name            run identifier, e.g. "rcdb__RunPeriod-2026-06"
    stage               which data movement was validated (asset name):
                        gluex_flat_tree, rcdb, ccdb, cross_check
    suite               expectation suite name
    expectation         expectation type, e.g. expect_column_values_to_be_between
    column_name         column checked; NULL for table-level expectations
    success             1 passed / 0 failed
    observed_value      numeric observed value for aggregate expectations
                        (mean, median, stdev, row count, ...), else NULL
    observed_text       non-numeric observed value as JSON, else NULL
    unexpected_percent  for per-value expectations, percent of rows outside
                        the bound
    element_count       rows evaluated
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from great_expectations.checkpoint.checkpoint import CheckpointResult

DB_PATH = Path(__file__).resolve().parents[1] / "results" / "validations.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS validation_results (
    run_time           TEXT NOT NULL,
    run_name           TEXT NOT NULL,
    stage              TEXT NOT NULL,
    suite              TEXT NOT NULL,
    expectation        TEXT NOT NULL,
    column_name        TEXT,
    success            INTEGER NOT NULL,
    observed_value     REAL,
    observed_text      TEXT,
    unexpected_percent REAL,
    element_count      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_validation_results_time
    ON validation_results (run_time, suite);
"""


def append(result: CheckpointResult, stage: str, db_path: Path = DB_PATH) -> int:
    """Write one row per expectation of a checkpoint run.

    :param result: the checkpoint result to export.
    :param stage: which data movement produced the batch; stored so
        dashboards can group by it.
    :param db_path: SQLite file; created (with schema) on first use.
    :return: number of rows written.
    """
    run_time = result.run_id.run_time.isoformat()
    run_name = result.run_id.run_name or ""

    rows = []
    for suite_result in result.run_results.values():
        for expectation_result in suite_result.results:
            config = expectation_result.expectation_config
            detail = expectation_result.result or {}
            observed = detail.get("observed_value")
            observed_value, observed_text = None, None
            if isinstance(observed, (int, float)) and not isinstance(observed, bool):
                observed_value = float(observed)
            elif observed is not None:
                observed_text = json.dumps(observed, default=str)
            rows.append(
                (
                    run_time,
                    run_name,
                    stage,
                    suite_result.suite_name,
                    config.type,
                    config.kwargs.get("column"),
                    1 if expectation_result.success else 0,
                    observed_value,
                    observed_text,
                    detail.get("unexpected_percent"),
                    detail.get("element_count"),
                )
            )

    db_path.parent.mkdir(exist_ok=True)
    with sqlite3.connect(db_path) as connection:
        connection.executescript(_SCHEMA)
        connection.executemany(
            "INSERT INTO validation_results VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows
        )
    return len(rows)
