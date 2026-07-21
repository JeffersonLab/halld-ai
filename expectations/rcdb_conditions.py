"""Great Expectations suite for Hall D run conditions from RCDB.

The suite is written for *production* runs (fetch with
``production_only=True``): expert, calibration and cosmic runs are
legitimately outside these bounds and would only add noise.

Thresholds are physics bounds where one exists (a polarization angle is one
of the known configurations) and data-derived bounds elsewhere, seeded from
the production runs of RunPeriod-2026-06 (runs 150000+, 124 production runs
as of 2026-07-20). Data-derived bounds are the knobs to re-seed per run
period; each records its observed seed value in ``meta``.

Two RCDB recording habits shape the thresholds below:

* ``beam_energy`` is -1 when EPICS had no reading for the run; 21% of the
  seed period's production runs have the sentinel. Hence ``mostly`` instead
  of a hard bound.
* ``solenoid_current`` is near 0 for runs taken with the magnet off (about a
  third of the seed period). The drift check therefore bounds the *median*,
  which stays at the operating current, not the mean, which does not.
"""

from __future__ import annotations

import great_expectations.expectations as gxe
from great_expectations.core.expectation_suite import ExpectationSuite

# Where the data-derived thresholds come from. Recorded in every
# data-derived expectation's meta.
SEED = "seeded from RunPeriod-2026-06 production runs, queried 2026-07-20"


def _meta(category: str, rationale: str) -> dict:
    return {"ai_readiness_category": category, "rationale": rationale}


def build(name: str = "rcdb_run_conditions") -> ExpectationSuite:
    """Return the run-conditions suite for one run period's production runs.

    :param name: suite name; also the key under which GE stores the suite in
        ``gx/expectations/``.
    """
    expectations = [
        # Identity and batch sanity.
        gxe.ExpectColumnValuesToNotBeNull(
            column="run",
            meta=_meta("Completeness", "every row must carry its run number"),
        ),
        gxe.ExpectTableRowCountToBeBetween(
            min_value=1,
            max_value=100_000,
            meta=_meta("Completeness", "batch must be non-empty"),
        ),
        # event_count: present and positive for production runs.
        gxe.ExpectColumnValuesToNotBeNull(
            column="event_count",
            meta=_meta("Completeness", "a production run must record how many events it took"),
        ),
        gxe.ExpectColumnValuesToBeBetween(
            column="event_count",
            min_value=1,
            max_value=10_000_000_000,
            mostly=0.98,
            meta=_meta(
                "Anomalies",
                f"production runs take events; {SEED}: min 5,884, max 5.9e8",
            ),
        ),
        # beam_current: inside the period's operating window.
        gxe.ExpectColumnValuesToBeBetween(
            column="beam_current",
            min_value=0.0,
            max_value=350.0,
            mostly=0.9,
            meta=_meta(
                "Anomalies",
                f"operating window; {SEED}: q95 270 nA, max 288 nA",
            ),
        ),
        # beam_energy: the period's accelerator setting, in MeV. RCDB writes
        # -1 when EPICS had no reading, so this is a mostly-bound.
        gxe.ExpectColumnValuesToBeBetween(
            column="beam_energy",
            min_value=11_500.0,
            max_value=11_750.0,
            mostly=0.75,
            meta=_meta(
                "Anomalies",
                f"accelerator setting in MeV; {SEED}: 11,683-11,688 for the "
                "79% of production runs with a reading, -1 sentinel for the rest",
            ),
        ),
        # solenoid_current: stable across the period. Median, not mean: runs
        # with the magnet off sit near 0 A and would drag a mean bound around.
        gxe.ExpectColumnMedianToBeBetween(
            column="solenoid_current",
            min_value=1_345.0,
            max_value=1_352.0,
            meta=_meta(
                "Comparable",
                f"drift bound on the operating current; {SEED}: median 1,348.8 A",
            ),
        ),
        # target_type: one of the states the target controls can report.
        gxe.ExpectColumnDistinctValuesToBeInSet(
            column="target_type",
            value_set=[
                "FULL & Ready",
                "EMPTY & Ready",
                "OFF",
                "Cooling",
                "Filling",
                "Emptying",
            ],
            meta=_meta(
                "Standardization",
                "target status strings are a fixed vocabulary; anything else "
                "is a slow-controls or ingestion problem",
            ),
        ),
        # is_valid_run_end: false means the DAQ did not close the run cleanly
        # (crash or operator abort); a burst of those is worth an alarm.
        gxe.ExpectColumnValuesToBeInSet(
            column="is_valid_run_end",
            value_set=[True],
            mostly=0.9,
            meta=_meta(
                "Anomalies",
                f"bound on the DAQ-crash rate; {SEED}: 96% of production runs ended cleanly",
            ),
        ),
        # polarization_angle: one of the known diamond orientations
        # (-1 = amorphous radiator / not applicable).
        gxe.ExpectColumnDistinctValuesToBeInSet(
            column="polarization_angle",
            value_set=[-1.0, 0.0, 45.0, 90.0, 135.0],
            meta=_meta(
                "Standardization",
                "known radiator configurations; the seed period used -1, 0 and 90",
            ),
        ),
    ]
    return ExpectationSuite(name=name, expectations=expectations)
