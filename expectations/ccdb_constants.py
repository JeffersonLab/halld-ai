"""Great Expectations suites for CCDB calibration constants.

Two suites for two table shapes, both over the DataFrames produced by
:func:`sources.ccdb_constants.table_dataframe`:

* ``/PHOTON_BEAM/endpoint_energy`` — one column, one value per run.
* ``/BCAL/TimeMeans`` — 4 rows x 5 columns, flattened to ``r0_PID`` ...
  ``r3_m4``. (The plan named ``/BCAL/z_track_parameters``; no table of that
  name exists in CCDB. Its real counterpart ``/BCAL/z_track_parms`` is
  768 rows x 3 columns — 2,304 flattened columns, unreadable as a contract —
  so the multi-row demonstration uses ``TimeMeans`` instead.)

CCDB constants are immutable by design: a change arrives as a *new*
assignment, never as an edit. The churn and timestamp checks below lean on
that — over a run period the assignment count should stay small and the
``created`` dates should sit inside the calibration campaign that produced
them.

Data-derived thresholds are seeded from runs 150000-150162
(RunPeriod-2026-06), queried 2026-07-20: endpoint energy 11.683 GeV from
assignment 786713 (created 2026-07-13); TimeMeans from assignment 332717
(created 2020-12-10, the 2020 calibration campaign, still current for 2026
data).
"""

from __future__ import annotations

import datetime

import great_expectations.expectations as gxe
from great_expectations.core.expectation_suite import ExpectationSuite

# TimeMeans grid: 4 particle-species rows (PID 2, 8, 11, 14) x columns
# PID, m1..m4 (per-layer BCAL time means, ns).
TIME_MEANS_ROW_PIDS = {0: 2, 1: 8, 2: 11, 3: 14}
TIME_MEANS_VALUE_COLUMNS = ["m1", "m2", "m3", "m4"]

# Assignment-metadata columns sources.ccdb_constants puts in front of the
# constants of every table.
METADATA_COLUMNS = ["run", "created", "assignment_id", "data_id", "variation"]


def _meta(category: str, rationale: str) -> dict:
    return {"ai_readiness_category": category, "rationale": rationale}


def _provenance_checks(campaign_start: datetime.datetime, campaign_end: datetime.datetime) -> list:
    """Checks shared by both tables: who published what, when, how often.

    :param campaign_start: earliest acceptable assignment ``created`` date —
        the start of the calibration campaign the period's constants come from.
    :param campaign_end: latest acceptable ``created`` date.
    """
    return [
        gxe.ExpectTableRowCountToBeBetween(
            min_value=1,
            max_value=100_000,
            meta=_meta("Completeness", "batch must be non-empty"),
        ),
        gxe.ExpectColumnValuesToNotBeNull(
            column="assignment_id",
            meta=_meta("Provenance", "every run must resolve to a concrete assignment"),
        ),
        gxe.ExpectColumnValuesToBeInSet(
            column="variation",
            value_set=["default"],
            meta=_meta(
                "Provenance",
                "production constants come from the default variation; any "
                "other name means a test variation leaked into production",
            ),
        ),
        gxe.ExpectColumnUniqueValueCountToBeBetween(
            column="assignment_id",
            min_value=1,
            max_value=3,
            meta=_meta(
                "Comparable",
                "constants should not churn: a run period is calibrated by a "
                "handful of assignments, not one per run",
            ),
        ),
        gxe.ExpectColumnValuesToBeBetween(
            column="created",
            min_value=campaign_start,
            max_value=campaign_end,
            meta=_meta(
                "Provenance",
                "assignments must come from the known calibration campaign; "
                "a date outside the window means constants changed under us",
            ),
        ),
    ]


def build_endpoint_energy(name: str = "ccdb_endpoint_energy") -> ExpectationSuite:
    """Return the suite for ``/PHOTON_BEAM/endpoint_energy``.

    :param name: suite name; also the key under which GE stores the suite in
        ``gx/expectations/``.
    """
    expectations = _provenance_checks(
        # Endpoint energy is republished per run period; the seed period's
        # assignment was created 2026-07-13.
        campaign_start=datetime.datetime(2026, 6, 1),
        campaign_end=datetime.datetime(2026, 12, 31),
    )
    expectations += [
        # CCDB stores this value in GeV. RCDB stores beam_energy in MeV: a
        # bound written for one unit fails against the other, which is what
        # first exposed the mix-up this check now guards against.
        gxe.ExpectColumnValuesToBeBetween(
            column="PHOTON_BEAM_ENDPOINT_ENERGY",
            min_value=11.0,
            max_value=12.5,
            meta=_meta(
                "Anomalies",
                "accelerator endpoint setting in GeV; seed period value 11.683",
            ),
        ),
        gxe.ExpectColumnStdevToBeBetween(
            column="PHOTON_BEAM_ENDPOINT_ENERGY",
            min_value=0.0,
            max_value=0.05,
            meta=_meta(
                "Comparable",
                "drift bound: within one period the endpoint is one setting; "
                "spread above 50 MeV means mixed or wrong assignments",
            ),
        ),
    ]
    return ExpectationSuite(name=name, expectations=expectations)


def build_bcal_time_means(name: str = "ccdb_bcal_time_means") -> ExpectationSuite:
    """Return the suite for ``/BCAL/TimeMeans`` flattened to 20 columns.

    :param name: suite name; also the key under which GE stores the suite in
        ``gx/expectations/``.
    """
    flattened_columns = [
        f"r{row}_{col}"
        for row in TIME_MEANS_ROW_PIDS
        for col in ["PID"] + TIME_MEANS_VALUE_COLUMNS
    ]
    expectations = _provenance_checks(
        # The seed period reuses the 2020 calibration campaign (assignment
        # created 2020-12-10). A new campaign moves this window.
        campaign_start=datetime.datetime(2020, 11, 1),
        campaign_end=datetime.datetime(2021, 1, 31),
    )
    expectations += [
        # The flattening contract: 4 table rows x 5 columns plus metadata,
        # nothing more, nothing missing.
        gxe.ExpectTableColumnsToMatchSet(
            column_set=METADATA_COLUMNS + flattened_columns,
            exact_match=True,
            meta=_meta(
                "Standardization",
                "schema after flattening is fixed by the CCDB table layout",
            ),
        ),
    ]
    # Each grid row belongs to one particle species; the PID column pins the
    # row order the flattening relies on.
    for row, pid in TIME_MEANS_ROW_PIDS.items():
        expectations.append(
            gxe.ExpectColumnDistinctValuesToBeInSet(
                column=f"r{row}_PID",
                value_set=[float(pid)],
                meta=_meta(
                    "Standardization",
                    f"row {row} of the table holds PID {pid}; any other value "
                    "means the table layout changed",
                ),
            )
        )
    # All time means present and finite. The between bound alone is not
    # enough: GE skips null cells when evaluating it, so presence needs its
    # own check. +-100 ns is far outside any real BCAL time offset; the
    # bound only catches inf and garbage.
    for row in TIME_MEANS_ROW_PIDS:
        for col in TIME_MEANS_VALUE_COLUMNS:
            column = f"r{row}_{col}"
            expectations.append(
                gxe.ExpectColumnValuesToNotBeNull(
                    column=column,
                    meta=_meta("Completeness", "every run must have a full grid of time means"),
                )
            )
            expectations.append(
                gxe.ExpectColumnValuesToBeBetween(
                    column=column,
                    min_value=-100.0,
                    max_value=100.0,
                    meta=_meta("Anomalies", "time mean must be a finite number of ns"),
                )
            )
    return ExpectationSuite(name=name, expectations=expectations)
