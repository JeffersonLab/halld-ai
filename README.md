# halld-ai

Great Expectations (GE) data validation for Jefferson Lab **Hall D / GlueX**, as
part of the AI-readiness (LDRD) effort. Turns GlueX data products into validated,
deterministic **quality metrics** that map onto the AI-readiness framework
(Completeness, Anomalies, Duplication, …).

## What's here

| Path | What |
|---|---|
| [`docs/plan.md`](docs/plan.md) | Integration plan: 3 options (pandas / DuckDB-SQL / CSV), recommendation, per-stage roadmap, what GE can't cover |
| [`docs/policy.md`](docs/policy.md) | Draft governance policy: repo layout, run modes (new + backfill), thresholds, review, Rucio hand-off |
| `src/halld_ge/convert.py` | Exporter: GlueX flat ROOT tree → typed pandas DataFrame (uproot, **no ROOT install**) |
| `src/halld_ge/suites.py` | The GlueX flat-tree expectation suite (the reviewable contract) |
| `src/halld_ge/run_flat_tree.py` | **Option A** — in-memory pandas → GE (fully working) |
| `src/halld_ge/run_flat_tree_duckdb.py` | **Option B** — Parquet + DuckDB → GE SQL (data path verified; GE binding blocked, see plan §3) |

## Quickstart

```bash
uv sync

# get the real GlueX test tree (public, JeffersonLab/gluex_workshops): gamma p -> pi+ pi- eta p
curl -sL -o data/gluex/flat_data.root \
  https://raw.githubusercontent.com/JeffersonLab/gluex_workshops/master/tutorial_2019/session0h/MakeFlatTrees/flat_data.root

# Option A: pandas path (works) — validates 14,407 combos, 22 expectations
uv run python -m halld_ge.run_flat_tree data/gluex/flat_data.root

# Option B: DuckDB/SQL path (data plumbing verified, GE binding diagnosed)
uv run python -m halld_ge.run_flat_tree_duckdb data/gluex/flat_data.root
```

Option A produces machine-readable metrics in `results/` and HTML Data Docs under
`gx/uncommitted/data_docs/local_site/index.html`. On the reference tree it reports
**21/22 expectations pass** and catches a real defect: `pip_beta_time` (TOF β) is
null in 1.35 % of rows.

## Environment

`uv` + Python 3.12 (GE 1.18 is not yet validated on 3.14). Key deps:
`great-expectations`, `uproot`, `awkward`, `pandas`, `duckdb`, `scipy`.

## Status

- [x] Real GlueX flat tree → pandas → GE, end-to-end, with Data Docs + JSON metrics
- [x] Parquet-partition + DuckDB pushdown plumbing
- [ ] Option B GE binding (duckdb-engine dialect bug — `docs/plan.md` §3)
- [ ] Exporters for raw EVIO4, REST/HDDM; RCDB/CCDB suites; Rucio metadata writer
