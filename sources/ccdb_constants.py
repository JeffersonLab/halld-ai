"""Fetch CCDB calibration constants for a run range as a pandas DataFrame.

For every run in the range the current assignment of one CCDB type table is
resolved and flattened into a single row:

* the first column is ``run``, the run number;
* the first columns are assignment metadata: ``created`` (when the
  assignment was added to CCDB), ``assignment_id``, ``data_id`` and
  ``variation``;
* then come the table's constants. A CCDB type table is a small grid
  (rows x columns); a single-row table contributes columns named
  ``<column_name>``, a multi-row table contributes ``r0_<column_name>``,
  ``r1_<column_name>``, ... one block per table row.

Values are cast from CCDB's string storage to int/float/bool/str according
to each column's declared type. Runs without an assignment are skipped.

Connection: ``mysql://ccdb_user@hallddb.jlab.org/ccdb`` (read-only account).
``ccdb`` is the live database; ``ccdb1`` on the same host is frozen at
2024-06-14.

CCDB has no PyPI release. Put a checkout's ``python`` directory on
``PYTHONPATH``, or set ``CCDB_HOME`` to the checkout root:
https://github.com/JeffersonLab/ccdb
"""

from __future__ import annotations

import os
import sys

import pandas as pd

try:
    import ccdb
except ImportError:
    ccdb_home = os.environ.get("CCDB_HOME")
    if not ccdb_home:
        raise ImportError(
            "The ccdb package is not importable and CCDB_HOME is not set. "
            "Clone https://github.com/JeffersonLab/ccdb and either add its "
            "python/ directory to PYTHONPATH or set CCDB_HOME to the checkout."
        )
    sys.path.append(os.path.join(ccdb_home, "python"))
    import ccdb

from ccdb.errors import ObjectIsNotFoundInDbError
from sqlalchemy.orm.exc import NoResultFound

DEFAULT_CONNECTION = "mysql://ccdb_user@hallddb.jlab.org/ccdb"


def table_dataframe(
    table_path: str,
    run_min: int,
    run_max: int,
    variation: str = "default",
    no_repeat: bool = False,
    connection: str = DEFAULT_CONNECTION,
) -> pd.DataFrame:
    """Return one row per run with assignment metadata and flattened constants.

    :param table_path: CCDB type table path, for example
        ``"/PHOTON_BEAM/endpoint_energy"``.
    :param run_min: first run of the range, inclusive.
    :param run_max: last run of the range, inclusive.
    :param variation: CCDB variation to resolve assignments in.
    :param no_repeat: if True, keep a run only when its whole row differs
        from the previously kept run. Because the assignment ids are part of
        the row, this is the changes-only view: exactly the runs where a new
        constant set takes effect.
    :param connection: CCDB connection string.
    :return: DataFrame with one row per run that has an assignment and
        ``run`` as its first column. ``df.attrs["table_path"]`` records the
        table.
    """
    provider = ccdb.AlchemyProvider()
    provider.connect(connection)
    provider.authentication.current_user_name = "anonymous"

    table = provider.get_type_table(table_path)  # fail early on a bad path

    index: list[int] = []
    rows: list[dict] = []
    for run in range(run_min, run_max + 1):
        try:
            assignment = provider.get_assignment(table, run, variation)
        except (NoResultFound, ObjectIsNotFoundInDbError):
            continue
        row = _assignment_to_row(assignment)
        if no_repeat and rows and row == rows[-1]:
            continue
        index.append(run)
        rows.append(row)

    df = pd.DataFrame(rows)
    df.insert(0, "run", index)
    df.attrs["table_path"] = table_path
    df.attrs["variation"] = variation
    return df


def _assignment_to_row(assignment) -> dict:
    """Flatten one CCDB assignment into a column -> value dict.

    Metadata columns come first, then the constants in CCDB column order,
    with an ``r<i>_`` prefix per table row when the table has several rows.
    """
    row = {
        "created": assignment.created,
        "assignment_id": assignment.id,
        "data_id": assignment.constant_set.id,
        "variation": assignment.variation.name,
    }
    type_table = assignment.constant_set.type_table
    columns = type_table.columns
    data_table = assignment.constant_set.data_table
    single_row = len(data_table) == 1
    for row_index, data_row in enumerate(data_table):
        prefix = "" if single_row else f"r{row_index}_"
        for column, raw_value in zip(columns, data_row):
            row[prefix + column.name] = _convert_value(raw_value, column.type)
    return row


def _convert_value(value, column_type: str):
    """Cast CCDB's string storage to the column's declared python type.

    :param value: raw value from the constant set, usually a string.
    :param column_type: CCDB column type: int, uint, long, ulong, double,
        string or bool.
    :return: the cast value; the raw value if it cannot be parsed.
    """
    if value is None:
        return None
    try:
        if column_type in ("int", "uint", "long", "ulong"):
            return int(value)
        if column_type == "double":
            return float(value)
        if column_type == "bool":
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes")
            return bool(value)
    except (ValueError, TypeError):
        return value
    return value
