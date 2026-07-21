"""Fetch Hall D run conditions from RCDB as a pandas DataFrame.

Both entry points return one row per run and one column per RCDB condition
type (about 60 columns; missing values become NaN), with ``run`` as a regular
column so expectations can check it. The DataFrame the RCDB Python API builds
goes into Great Expectations unchanged — no exporter, no schema work.

Connection: ``mysql://rcdb@hallddb.jlab.org/rcdb2`` (read-only account).
``rcdb2`` is the live database; the ``rcdb`` database on the same host is
frozen at run 130,197 (2025-01-13).
"""

from __future__ import annotations

import pandas as pd
from rcdb.model import Run
from rcdb.provider import RCDBProvider

DEFAULT_CONNECTION = "mysql://rcdb@hallddb.jlab.org/rcdb2"

# A run is a production (physics) run when the DAQ ran a PHYSICS
# configuration: daq_run is PHYSICS_DIRC, PHYSICS_DIRC_TRD, ... The rest are
# EXPERT, calibration and cosmic runs whose conditions are legitimately
# outside physics bounds.
PRODUCTION_DAQ_PREFIX = "PHYSICS"


def last_runs(
    count: int = 20,
    connection: str = DEFAULT_CONNECTION,
    production_only: bool = False,
) -> pd.DataFrame:
    """Return conditions for the ``count`` most recent runs.

    This is the "as data comes in" mode: run it after new runs are taken to
    validate what just arrived.

    :param count: number of runs to fetch, counted back from the highest run
        number in the database.
    :param connection: RCDB connection string.
    :param production_only: if True, keep only production runs (see
        ``PRODUCTION_DAQ_PREFIX``); the DataFrame may then hold fewer than
        ``count`` rows.
    :return: one row per run, one column per condition type.
    """
    db = RCDBProvider(connection)
    runs = [
        run.number
        for run in db.session.query(Run).order_by(Run.number.desc()).limit(count).all()
    ]
    df = _select_all_conditions(db, runs=runs)
    df.attrs["mode"] = f"last{count}runs"
    return _maybe_production(df, production_only)


def run_period(
    name: str | None = None,
    connection: str = DEFAULT_CONNECTION,
    production_only: bool = False,
) -> pd.DataFrame:
    """Return conditions for every run of a run period.

    :param name: run period name, for example ``"RunPeriod-2026-06"``. If
        ``None``, the period with the highest ``run_max`` (the current one)
        is used. The resolved name is stored in ``df.attrs["run_period"]``.
    :param connection: RCDB connection string.
    :param production_only: if True, keep only production runs.
    :return: one row per run of the period, one column per condition type.
    """
    db = RCDBProvider(connection)
    periods = db.get_run_periods()
    if name is None:
        period = max(periods, key=lambda rp: rp.run_max)
    else:
        matches = [rp for rp in periods if rp.name == name]
        if not matches:
            known = ", ".join(sorted(rp.name for rp in periods))
            raise ValueError(f"Unknown run period {name!r}. Known: {known}")
        period = matches[0]
    df = _select_all_conditions(db, run_min=period.run_min, run_max=period.run_max)
    df.attrs["run_period"] = period.name
    return _maybe_production(df, production_only)


def _select_all_conditions(db: RCDBProvider, **select_kwargs) -> pd.DataFrame:
    """Select every known condition type for the given run selection.

    :param db: connected RCDBProvider.
    :param select_kwargs: run selection passed to ``db.select_values``:
        either ``runs=[...]`` or ``run_min=... run_max=...``.
    """
    condition_names = sorted(ct.name for ct in db.get_condition_types())
    table = db.select_values(condition_names, **select_kwargs)
    return pd.DataFrame(table.rows, columns=table.selected_conditions)


def _maybe_production(df: pd.DataFrame, production_only: bool) -> pd.DataFrame:
    """Filter to production runs when asked, preserving ``df.attrs``."""
    if not production_only:
        return df
    attrs = dict(df.attrs)
    filtered = df[df["daq_run"].astype(str).str.startswith(PRODUCTION_DAQ_PREFIX)]
    filtered = filtered.reset_index(drop=True)
    filtered.attrs.update(attrs)
    filtered.attrs["production_only"] = True
    return filtered
