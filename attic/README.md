# attic

Reference material, not maintained paths.

- `run_flat_tree_duckdb.py` — SQL scale-out variant of the flat-tree
  validation. Blocked by a `duckdb-engine` SQLAlchemy dialect bug (GE's
  column-descriptive metrics fail against DuckDB); kept for reference only.
  The `duckdb` / `duckdb-engine` dependencies were removed from
  `pyproject.toml` with it.
