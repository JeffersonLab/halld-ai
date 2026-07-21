"""Cross-database check: RCDB beam energy vs CCDB endpoint energy.

The same physical quantity is stored twice, in different units: RCDB
``beam_energy`` is the per-run EPICS readback in MeV (11,683-11,688 across
the seed period), CCDB ``PHOTON_BEAM_ENDPOINT_ENERGY`` is the calibration
value in GeV (11.683). A range expectation written for one unit fails against the
other — mistaking the two is exactly the error this suite exists to catch.

The suite runs on a per-run merged frame built in
``examples/05_beam_energy_consistency.py`` with a
``beam_energy_ratio`` column: RCDB MeV / (CCDB GeV x 1000).
"""

from __future__ import annotations

import great_expectations.expectations as gxe
from great_expectations.core.expectation_suite import ExpectationSuite


def _meta(category: str, rationale: str) -> dict:
    return {"ai_readiness_category": category, "rationale": rationale}


def build(name: str = "beam_energy_rcdb_ccdb_consistency") -> ExpectationSuite:
    """Return the RCDB/CCDB beam-energy consistency suite.

    :param name: suite name; also the key under which GE stores the suite in
        ``gx/expectations/``.
    """
    expectations = [
        gxe.ExpectTableRowCountToBeBetween(
            min_value=1,
            max_value=100_000,
            meta=_meta(
                "Completeness",
                "at least one run must have both an RCDB reading and a CCDB "
                "assignment, or the comparison silently checked nothing",
            ),
        ),
        gxe.ExpectColumnValuesToNotBeNull(
            column="beam_energy_ratio",
            meta=_meta("Completeness", "both values must be present for every compared run"),
        ),
        # 0.5% covers the EPICS readback wobble around the calibrated
        # endpoint (seed period: ratio 1.0000-1.0004). A factor-of-1000
        # unit mix-up lands at 0.001 or 1000 and fails loudly.
        gxe.ExpectColumnValuesToBeBetween(
            column="beam_energy_ratio",
            min_value=0.995,
            max_value=1.005,
            meta=_meta(
                "Comparable",
                "RCDB (MeV) and CCDB (GeV) must describe the same accelerator "
                "setting; disagreement means stale constants or a unit error",
            ),
        ),
    ]
    return ExpectationSuite(name=name, expectations=expectations)
