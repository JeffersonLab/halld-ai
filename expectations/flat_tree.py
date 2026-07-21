"""Great Expectations suites for GlueX flattened analysis trees.

Thresholds here are a mix of:

* **physics-derived** bounds that hold for *any* GlueX run (e.g. the photon-beam
  energy must lie inside the tagger range; momenta are non-negative; a confidence
  level lives in ``[0, 1]``), and
* **data-derived / "Comparable"** bounds taken from a reference run, used to track
  drift over time (e.g. the mean coherent-peak energy, the kinematic-fit
  chi^2/ndf scale). These are the knobs you re-tune per run period.

Each expectation is tagged in its ``meta`` with the AI-readiness *category* it
serves (Completeness, Anomalies, Standardization, ...) so validation results map
straight onto the readiness framework in the LDRD document.
"""

from __future__ import annotations

import great_expectations.expectations as gxe
from great_expectations.core.expectation_suite import ExpectationSuite

# Reference run used to seed data-derived thresholds.
REFERENCE_RUN = 31000


def _meta(category: str, rationale: str) -> dict:
    return {"ai_readiness_category": category, "rationale": rationale}


def build(name: str = "gluex_flat_tree__pippim") -> ExpectationSuite:
    """Return an ExpectationSuite for a pi+ pi- (+X) GlueX flat tree.

    The suite is deliberately keyed to the *derived* schema produced by
    :func:`sources.flat_tree.flat_tree_to_dataframe`, not to raw branch names,
    so it is reusable across reactions that share those observables.

    :param name: suite name; also the key under which GE stores the suite in
        ``gx/expectations/``.
    """
    # Collect expectations in a plain list and build the suite in one shot at
    # the end: ExpectationSuite.add_expectation needs an active GE context,
    # the constructor does not — so build() stays callable before validate()
    # opens the context.
    expectations: list = []
    add = expectations.append

    # --- 1. Quality / Completeness -----------------------------------------
    # Identity + core physics columns must always be present.
    for col in ["run", "event", "kin_chisq", "kin_ndf", "beam_E", "m_pippim"]:
        add(
            gxe.ExpectColumnValuesToNotBeNull(
                column=col,
                meta=_meta("Completeness", "core identity / physics field must be populated"),
            )
        )
    # Detector timing can legitimately be missing for a small fraction of tracks;
    # we still bound how missing it is allowed to get. This catches the ~1.4%
    # NaN seen in pip_beta_time and flags it for review.
    add(
        gxe.ExpectColumnValuesToNotBeNull(
            column="pip_beta_time",
            mostly=0.99,
            meta=_meta("Completeness", "TOF beta should be present for >=99% of pi+ tracks"),
        )
    )

    # --- 1. Quality / Anomalies (range / outlier bounds) -------------------
    add(
        gxe.ExpectColumnValuesToBeBetween(
            column="beam_E", min_value=6.0, max_value=12.0,
            meta=_meta("Anomalies", "tagged photon energy must be inside the Hall D tagger range"),
        )
    )
    add(
        gxe.ExpectColumnValuesToBeBetween(
            column="kin_cl", min_value=0.0, max_value=1.0,
            meta=_meta("Anomalies", "a confidence level is a probability in [0,1]"),
        )
    )
    for col in ["pip_p", "pim_p", "p_p", "pip_E", "pim_E", "p_E"]:
        add(
            gxe.ExpectColumnValuesToBeBetween(
                column=col, min_value=0.0, max_value=12.0,
                meta=_meta("Anomalies", "momentum/energy non-negative and below beam energy scale"),
            )
        )
    add(
        gxe.ExpectColumnValuesToBeBetween(
            column="m_pippim", min_value=0.27, max_value=3.0,
            meta=_meta("Anomalies", "pi+pi- invariant mass above 2*m_pi and within physical reach"),
        )
    )

    # --- 2. Understandability / provenance via fixed conditions ------------
    add(
        gxe.ExpectColumnDistinctValuesToBeInSet(
            column="run", value_set=[REFERENCE_RUN],
            meta=_meta("Provenance", "this batch should contain exactly the expected run number"),
        )
    )
    add(
        gxe.ExpectColumnDistinctValuesToBeInSet(
            column="kin_ndf", value_set=[7],
            meta=_meta("Standardization", "kinematic-fit ndf is fixed by the reaction topology"),
        )
    )

    # --- 3. Structural quality / schema ------------------------------------
    add(
        gxe.ExpectColumnValuesToBeBetween(
            column="kin_chisq", min_value=0.0, max_value=1.0e4,
            meta=_meta("Standardization", "fit chi^2 is non-negative"),
        )
    )
    add(
        gxe.ExpectTableRowCountToBeBetween(
            min_value=1, max_value=100_000_000,
            meta=_meta("Completeness", "batch must be non-empty"),
        )
    )

    # --- 4 + Comparable: drift-tracking aggregate bounds -------------------
    # These mean/median windows are seeded from the reference run. Re-deriving
    # them per run period and diffing is how 'Comparable' (data-drift tracking)
    # is realized with GE.
    add(
        gxe.ExpectColumnMeanToBeBetween(
            column="beam_E", min_value=8.2, max_value=8.7,
            meta=_meta("Comparable", "coherent-peak position should be stable across runs"),
        )
    )
    add(
        gxe.ExpectColumnMedianToBeBetween(
            column="kin_chisq_per_ndf", min_value=0.5, max_value=3.0,
            meta=_meta("Comparable", "kinematic-fit quality scale should be stable across runs"),
        )
    )
    return ExpectationSuite(name=name, expectations=expectations)
