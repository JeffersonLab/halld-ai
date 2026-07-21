"""Option B demo: GlueX flat tree -> Parquet -> DuckDB -> Great Expectations (SQL).

Same suite logic as the in-memory pandas path, but expectations are pushed down
into DuckDB as SQL aggregate queries instead of being computed in Python. This is
the path that scales to whole run periods (millions of combos) without loading
them into RAM, and it is how we would validate a Hive-partitioned Parquet tree
(``run=NNNNNN/*.parquet``) in place.

Parked: blocked by the duckdb-engine dialect bug described in
``attic/README.md``, and ``duckdb``/``duckdb-engine`` are no longer project
dependencies. Kept as the starting point for a future scale-out path.

Note the StaticPool / single-connection trick: GE opens several SQLAlchemy
connections while resolving metrics, so the DuckDB connection that holds our
registered view must be reused across all of them, otherwise the view vanishes
and metrics come back empty (GE issue #10738).
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import great_expectations as gx
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from sources.flat_tree import flat_tree_to_dataframe
from expectations.flat_tree import build as build_flat_tree_suite

REPO = Path(__file__).resolve().parents[2]
PARQUET_DIR = REPO / "data" / "parquet"


def main(root_path: str) -> int:
    df = flat_tree_to_dataframe(root_path)
    run_number = int(df["run"].iloc[0]) if len(df) else -1
    tree_name = df.attrs["tree_name"]

    # 1. Persist as Hive-partitioned Parquet (run=NNNNNN/part.parquet).
    part_dir = PARQUET_DIR / f"run={run_number}"
    part_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = part_dir / "part.parquet"
    df.to_parquet(parquet_path, index=False)
    print(f"[parquet] {parquet_path.relative_to(REPO)}  ({len(df)} rows)")

    # 2. Persistent DuckDB file holding a VIEW over the whole Parquet tree.
    #    A view (not a table) means DuckDB re-reads Parquet at query time and
    #    prunes partitions/columns -- new run=*/ partitions are picked up with no
    #    re-import.
    db_path = REPO / "data" / "gluex.duckdb"
    if db_path.exists():
        db_path.unlink()
    glob = (PARQUET_DIR / "run=*" / "*.parquet").as_posix()
    con = duckdb.connect(str(db_path))
    con.execute("CREATE OR REPLACE VIEW flat_tree AS "
                f"SELECT * FROM read_parquet('{glob}', hive_partitioning=true)")
    (n,) = con.execute("SELECT count(*) FROM flat_tree").fetchone()
    con.close()
    print(f"[duckdb]  {db_path.relative_to(REPO)} :: view flat_tree -> {n} rows")

    # 2b. Sanity-check that a *fresh* SQLAlchemy connection (what GE uses) reads
    #     the data correctly. This isolates the pushdown plumbing from the GE bug.
    conn_str = f"duckdb:///{db_path.as_posix()}"
    engine = create_engine(conn_str, poolclass=StaticPool)
    with engine.connect() as c:
        from sqlalchemy import text
        rows, mean_e = c.execute(
            text("SELECT count(*), avg(beam_E) FROM flat_tree")
        ).fetchone()
    print(f"[sqlalchemy] pushdown OK: {rows} rows, mean beam_E={mean_e:.4f} GeV")

    # 3. Hand the suite to GE over the DuckDB SQL datasource.
    #    KNOWN ISSUE (this version combo): duckdb-engine 0.17 derives from the
    #    PostgreSQL dialect, so SQLAlchemy 2.0.x runs postgres-only post-exec code
    #    (_log_notices / current_schema()) against the DuckDB DBAPI connection and
    #    raises AttributeError; GE swallows it and every metric resolves to {}.
    #    Until duckdb-engine is pinned/patched, run the SQL path against the
    #    sqlite/postgres backends, or use the in-memory pandas path
    #    (run_flat_tree.py), which is fully working.
    context = gx.get_context(mode="ephemeral")
    try:
        datasource = context.data_sources.add_sql(
            name="gluex_duckdb", connection_string=conn_str
        )
        asset = datasource.add_table_asset(name="flat_tree", table_name="flat_tree")
        batch_def = asset.add_batch_definition_whole_table("whole")
        suite = build_flat_tree_suite(name="gluex_flat_tree__pippim__sql")
        suite = context.suites.add(suite)
        vd = context.validation_definitions.add(
            gx.ValidationDefinition(data=batch_def, suite=suite, name="sql_vd")
        )
        result = vd.run()
        stats = result.describe_dict().get("statistics", {})
        passed = stats.get("successful_expectations")
        evaluated = stats.get("evaluated_expectations")
        print(f"[validate] success={result.success}  {passed}/{evaluated} passed")
        if evaluated and passed == 0:
            print("[validate] WARNING: 0 passed -> duckdb-engine dialect bug "
                  "(empty metric results). See attic/README.md.")
            return 2
        return 0 if result.success else 1
    except Exception as exc:  # noqa: BLE001 - surface the known dialect failure
        print(f"[validate] BLOCKED by duckdb-engine/SQLAlchemy dialect bug: "
              f"{type(exc).__name__}: {exc}")
        print("[validate] Data plumbing above is verified; GE SQL path needs a "
              "patched duckdb-engine. Use run_flat_tree.py (pandas) meanwhile.")
        return 2


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "data/gluex/flat_data.root"
    raise SystemExit(main(path))
