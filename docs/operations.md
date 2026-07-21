# Operations

## Connections

| Database | Connection | Note |
|---|---|---|
| RCDB | `mysql://rcdb@hallddb.jlab.org/rcdb2` | `rcdb2` is live (28,509 runs, run 150,162 written 2026-07-20); `rcdb` on the same host is frozen at run 130,197 (2025-01-13) |
| CCDB | `mysql://ccdb_user@hallddb.jlab.org/ccdb` | `ccdb` is live (783,639 assignments as of 2026-07-20); `ccdb1` is frozen at 2024-06-14 |

Both accounts are read-only. Row counts and freshness were measured against
the live servers on 2026-07-20.

## Run modes

- As data comes in: `examples/02_rcdb_last_runs.py` validates the newest N
  runs; the same pattern applies per data movement — one checkpoint run right
  after a stage produces output, with the stage in the run name.
- Backfill: `examples/03_rcdb_run_period.py` and
  `examples/04_ccdb_constants.py` validate a whole run period or run range.
  Results accumulate in the same store, so old and new runs sort into one
  index.

Re-using a run name adds a new timestamped entry to the store; nothing is
overwritten.

## Thresholds

Every expectation records in its `meta` the AI-readiness category it serves
and a rationale. Two threshold origins:

- Physics-derived: true for any run by construction (a confidence level is
  in [0,1]; a polarization angle is one of the known configurations). These
  rarely change.
- Data-derived: seeded from a chosen run period and recorded with their seed
  (`expectations/rcdb_conditions.py` and `expectations/ccdb_constants.py`
  are seeded from RunPeriod-2026-06 production runs, queried 2026-07-20).
  Re-seed per run period.

Review rule: suites change by pull request. A change that loosens or removes
an expectation states the threshold origin and the run period it was
re-seeded from; tightening on physics grounds needs no justification.

## Data Docs hosting

`validate()` rebuilds Data Docs incrementally: only the finished run's pages
and its suite's contract page are rendered, plus the index. The site is
static HTML — no service, no database.

- Publish: `uv run halld_ge/publish_docs.py <dir>` (or set
  `HALLD_GE_SITE_DIR`) mirrors the site to a directory an existing web
  server serves; files deleted locally are deleted from the target.
- Prune: `uv run halld_ge/prune_validations.py --keep N` deletes all but the
  newest N runs per suite and rebuilds the site from scratch. GE 1.x removed
  the CLI that had `docs clean`, so this runs from cron.
- Data Docs bundles jQuery 3.4.1, which has known CVEs. Resolve before the
  site is exposed on a lab network.
- The index filters client-side and ships as one page: fine for hundreds of
  runs, not tens of thousands — hence pruning, and trends live in Grafana,
  not in the index.

## Trends

`halld_ge/results_table.py` appends one row per expectation per run to
`results/validations.sqlite` (schema in the module docstring); `validate()`
calls it on every run. `sh grafana/run_grafana.sh` starts Grafana OSS 11.6
in Docker with the SQLite datasource (`frser-sqlite-datasource`) and the
dashboard in `grafana/dashboards/` provisioned: expectation pass rate per
run by suite, observed aggregate values (means, medians, stdevs, counts)
over time, and a table of failed expectations. For a lab deployment, point
the same provisioning files at the lab's Grafana and mount the SQLite file
from the shared filesystem.
