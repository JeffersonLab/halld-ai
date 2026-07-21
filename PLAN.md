# Plan: from prototype to a maintainable proof of concept

Goal: reshape this repo from a research spike into a small, readable proof of
concept that validates several kinds of Hall D data with Great Expectations (GE)
and shows all results in one web UI. Scope stays proof-of-concept: a few
meaningful checks per data kind, not full coverage.

## 1. Current state

Works today:

- `src/halld_ge/convert.py` + `run_flat_tree.py`: GlueX flat ROOT tree →
  pandas → GE. On the reference tree (run 31000, 14,407 combos) 21/22
  expectations pass; the one failure is real (`pip_beta_time` null in 1.35% of
  rows).
- `gx/`: file-backed GE 1.x project (suites, checkpoints, validation
  definitions in git). Data Docs build locally.
- `suites.py` tags every expectation with the AI-readiness category it serves.

Problems:

- `run_flat_tree_duckdb.py` (SQL scale-out path) is blocked by a
  `duckdb-engine` dialect bug. Not needed for the proof of concept.
- No RCDB or CCDB validation exists yet.
- GE plumbing (context, datasource, checkpoint, run-id) is inlined in the
  runner script and would be copy-pasted for each new data kind.
- `docs/` carries ~470 lines of generated prose (`plan.md`, `policy.md`,
  `gluex_dataflow.md`); the useful facts occupy a fraction of that.
- This project looks like scattered LLM crap around repository

### 1.1 Verified 2026-07-20

Facts below were measured, not assumed. They fix connection strings and settle
the "one UI, many sources" question before any code is written.

Databases — both pairs exist on `hallddb.jlab.org`; the smaller-numbered name
is not always the current one:

| Database | Rows | Max run / last write | Verdict |
|---|---|---|---|
| `rcdb2` | 28,509 runs, 60 condition types | run 150,162, started 2026-07-20 13:46 | current, use this |
| `rcdb` | 24,890 runs, 57 condition types | run 130,197, 2025-01-13 | frozen |
| `ccdb` | 783,639 assignments, 682 type tables | written 2026-07-20 13:33 | current, use this |
| `ccdb1` | 637,326 assignments, 655 type tables | 2024-06-14 | frozen |

So `mysql://rcdb@hallddb.jlab.org/rcdb2` and
`mysql://ccdb_user@hallddb.jlab.org/ccdb` are both correct as the upstream
examples have them. No rename happened; `rcdb` is the older database.

Both paths were run end to end into this repo's `gx/` project:

- RCDB: 20 runs × 61 conditions fetched in 0.26 s, straight into GE with no
  exporter. All seven planned conditions exist (`event_count`,
  `beam_current`, `beam_energy`, `solenoid_current`, `target_type`,
  `is_valid_run_end`, `polarization_angle`).
- CCDB: `/PHOTON_BEAM/endpoint_energy` over runs 130000–130200 returns 201
  rows, one column `PHOTON_BEAM_ENDPOINT_ENERGY`, one distinct assignment
  (782459, created 2026-06-29) covering the whole range.
- Data Docs then showed all three validations — two flat-tree, one RCDB — in
  one sortable, filterable index with pass/fail status.

Units differ between the two databases for the same physical quantity: RCDB
`beam_energy` is 11686.2 (MeV), CCDB `PHOTON_BEAM_ENDPOINT_ENERGY` is 11.6866
(GeV). A range expectation written for one unit fails against the other; this
is a cross-database consistency check worth having, and it is what caught the
mistake here.

## 2. Target layout

No shared framework. Each data kind is a source module, an expectations
module, and a runnable example that reads top to bottom. The two things people
change often — where data comes from, and what is checked — are separate files
with no indirection between them.

```
halld-ai/
├── README.md
├── pyproject.toml
├── sources/                     each module returns a pandas DataFrame
│   ├── flat_tree.py             GlueX flat ROOT tree (today: convert.py)
│   ├── rcdb_conditions.py       runs × conditions
│   └── ccdb_constants.py        runs × assignment metadata + constants
├── expectations/                each module returns an ExpectationSuite
│   ├── flat_tree.py
│   ├── rcdb_conditions.py
│   ├── ccdb_constants.py
│   └── beam_energy_consistency.py   RCDB-vs-CCDB cross-check (§3.3)
├── examples/                    self-contained, numbered, runnable
│   ├── 01_flat_tree.py
│   ├── 02_rcdb_last_runs.py
│   ├── 03_rcdb_run_period.py
│   ├── 04_ccdb_constants.py
│   └── 05_beam_energy_consistency.py
├── halld_ge/
│   ├── validate.py              one function, ~40 lines (see below)
│   ├── results_table.py         one row per expectation per run → SQLite
│   ├── publish_docs.py          mirror the Data Docs site to a served path
│   └── prune_validations.py     bound result history, rebuild the site
├── grafana/                     provisioned trend dashboard (run_grafana.sh)
├── gx/                          GE project (suites/checkpoints in git)
├── attic/                       reference material, not maintained
└── docs/
    ├── design.md
    └── operations.md
```

`validate.py` holds the GE ceremony that is identical everywhere: get the file
context, register the dataframe asset, run a checkpoint under a given run
name, write the result JSON, rebuild the docs. One function,
`validate(df, suite, source, run_name)`. It is a helper, not a framework: no
registry, no plugin discovery, no config file, no CLI. An example that uses it
reads:

```python
df = rcdb_conditions.last_runs(20)
suite = expectations.rcdb_conditions.build()
validate(df, suite, source="rcdb", run_name="rcdb__last20runs")
```

The alternative is to inline those ~20 lines of GE setup in each example.
That keeps every example literally self-contained at the cost of four copies
that drift. Decide before step 1; the layout above assumes the helper.

Adding a check is one line in an `expectations/` module. Adding a data kind is
one file in `sources/`, one in `expectations/`, one in `examples/` — nothing
else registers or wires anything.

`run_flat_tree_duckdb.py` moves to `attic/` with a one-line README stating the
blocking bug; it is reference material, not a maintained path.

## 3. Work items

### 3.1 Sources and expectations split

Move `convert.py` → `sources/flat_tree.py` and `suites.py` →
`expectations/flat_tree.py` unchanged in behaviour, then extract
`validate.py` from `run_flat_tree.py`. `run_flat_tree.py` becomes
`examples/01_flat_tree.py`.

### 3.2 RCDB conditions validation

Source: `rcdb/python/examples/04_conditions_dataframe_run_period.py` (runs of
a run period) and `05_conditions_dataframe_last_runs.py` (last N runs — the
"as data comes in" mode). Connection `mysql://rcdb@hallddb.jlab.org/rcdb2`.

Verified: the DataFrame the RCDB Python API returns goes into GE unchanged.
No exporter, no schema work, 0.26 s for 20 runs × 61 conditions.

Initial suite, thresholds seeded from the chosen run period and recorded in
the suite:

| Check | Expectation |
|---|---|
| `event_count` present and positive for production runs | not-null + between, `mostly` |
| `beam_current` within the period's operating window | between, `mostly` |
| `beam_energy` within the period's setting, in MeV | between |
| `solenoid_current` stable across the period | column mean between (drift) |
| `target_type` in the period's allowed set | distinct values in set |
| `is_valid_run_end` true for most runs | values in set, `mostly` (DAQ-crash rate guard) |
| `polarization_angle` in known configurations | distinct values in set |

### 3.3 CCDB constants validation

Source: `ccdb/python/examples/example_run_period_to_pandas.py` (runs ×
assignment metadata + flattened constants; `--no-repeat` gives the
changes-only view). Connection `mysql://ccdb_user@hallddb.jlab.org/ccdb`.

Two tables, chosen to exercise both shapes:

- `/PHOTON_BEAM/endpoint_energy` — one column, one value per run. Checks:
  value inside the accelerator setting range **in GeV**; drift bound across
  the period; `variation == default`; assignment id not null.
- `/BCAL/TimeMeans` — 4 rows × 5 columns, flattened to `r0_PID` ... `r3_m4`.
  Checks: expected column set present after flattening; all values present
  and finite; number of distinct assignments over the period below a bound
  (constants should not churn); `created` timestamps inside the calibration
  campaign window. (Originally planned as `/BCAL/z_track_parameters`, which
  does not exist; the closest table, `/BCAL/z_track_parms`, is 768 rows ×
  3 columns — 2,304 flattened columns, unreadable as a contract page.)

Cross-database check (from §1.1): CCDB endpoint energy in GeV and RCDB
`beam_energy` in MeV must agree to within a tolerance for the same runs.

### 3.4 Web UI

The requirement is not a report after one run. Validation is expected to run
on every data movement — collection from the experiment, processing with
calibrations, flat-tree production — so results accumulate, and the UI has to
stay useful after thousands of runs while showing what is checked and letting
people extend it.

**What Data Docs already does** (verified in this repo, GE 1.18.0):

- Results accumulate automatically. The store path is
  `validations/<suite>/<run_name>/<run_time>/<asset>.json`; a repeat run of
  the same suite adds an entry rather than replacing one.
- The index is one table across all sources: run time, run name, asset, batch,
  suite, pass/fail, with per-column filters, a search box, and sortable
  columns. Three validations from two sources appeared in one index.
- Each suite gets a generated contract page: every expectation in plain
  language, grouped by column, with a table of contents and an edit link
  ("22 Expectations across 15 columns"). This is the surface physicists read
  to see what is checked and what to add.
- It is static HTML. No service, no database, works on `ifarm`.

**Ecosystem status, 2026-07** (this changes the risk calculus):

- GX Cloud shut down on 2026-06-01 after the FICO acquisition; the OSS project
  is now stewarded by Fivetran. GX Core 1.19.0 released 2026-07-13. Data Docs
  is therefore not a legacy surface being replaced by a hosted product — it is
  the only GX-native UI that still exists. The countervailing risk is that
  Fivetran's stewardship is two months old and unproven.
- GE 1.x dropped the S3/GCS/Azure store backends; only
  `TupleFilesystemStoreBackend` remains, and it is not user-configurable.
  Hosting means writing the site to a filesystem and serving or syncing that
  directory. All S3/GitHub-Pages how-tos found online are 0.18-era.

**Known limits that matter at this frequency:**

- A full `build_data_docs()` is O(all history). Issue #3732 (40 suites run
  daily → hours per build) is closed without resolution. Mitigations:
  `build_data_docs(resource_identifiers=[...])` for incremental builds,
  `validation_results_limit` in `site_index_builder`, and a pruning job. Note
  `validation_results_limit` only limits what is rendered, not what is stored,
  and the `great_expectations` CLI — which had `docs clean` — was removed in
  1.x, so pruning is our own cron job.
- Filtering and search on the index are client-side; the whole table ships in
  one page. Fine for hundreds of runs, not for tens of thousands.
- No trend view. Data Docs shows runs as rows, never a metric over time.
- Data Docs bundles jQuery 3.4.1, which has known CVEs. Raise this before the
  site is exposed on a lab network.

**Plan:**

1. Keep Data Docs for the two things it does well: the contract page (what we
   check, extendable) and per-run detail. Write the site to a shared path and
   serve it with the web server Hall D already runs; rebuild incrementally
   after each validation.
2. Add trends outside Data Docs. Two candidates, neither of which means
   building a dashboard:
   - **Grafana over a results table** (recommended for the proof of concept):
     a `ValidationAction` subclass appends one row per expectation per run
     (`run_id, time, stage, suite, expectation, success, observed_value`) to
     SQLite/Postgres; Grafana reads it. The code we own is an exporter of
     about 100 lines, not a UI, and Grafana is already standard at the lab.
   - **OpenMetadata**, the only maintained tool that ingests GX 1.x results
     and shows per-test history
     (`openmetadata-ingestion[great-expectations-1xx]`). It also brings a
     catalog. Rejected as the first step: it needs Elasticsearch, a database
     and Airflow to run, and its open issue #22929 reports that GX pandas
     dataframe assets are not fully covered — which is exactly how the flat
     tree and both databases are validated here. Revisit only if a catalog is
     wanted for its own sake, and test the pandas path first.

Not considered: DataHub (its GE plugin is still pinned below GX 1.0),
`dagster-ge` and `prefect-great-expectations` (both dead), Soda (replaces GE
and its history UI is SaaS-only), and any custom dashboard.

**Where GE attaches.** One checkpoint run per data movement, with the stage in
the run name so the index groups by it:

| Movement | Trigger | Suite |
|---|---|---|
| DAQ → RCDB | after run-conditions ingestion | `rcdb_conditions` |
| calibration → CCDB | after constants are published | `ccdb_<table>` |
| reconstruction → REST | after a pass completes | (later) |
| flat-tree production | after the tree is written | `gluex_flat_tree__*` |

The demo for the article and reviews is one index showing physics data, run
conditions and calibration constants side by side. That already works; §3.2
and §3.3 make it reproducible rather than a probe.

### 3.5 Repo reshuffle and documentation diet

- Restructure as in §2.
- Rewrite `README.md` to ≤60 lines: what this is, how to run each example,
  where results appear.
- Condense `docs/plan.md` + `docs/gluex_dataflow.md` into `docs/design.md`:
  engine choice, row grain per data kind, the DuckDB bug, what GE cannot
  cover. Drop the options narrative.
- Condense `docs/policy.md` into `docs/operations.md`: connections, run modes,
  where thresholds come from, review rule, docs hosting and pruning.
- Move `docs/_paper.txt` out of the repo.
- Every kept document follows the rules in §5 and §6.

### 3.6 Non-goals

Full check coverage per data kind; EVIO/HDDM exporters; DuckDB scale-out;
scheduled/CI execution; Rucio metadata writer; GE on simulation output;
OpenMetadata. Each becomes relevant only after the proof of concept is
reviewed.

## 4. Order of work

1. [x] §3.1 sources/expectations split, `validate.py` extracted
2. [x] §3.2 RCDB source + expectations + two examples
3. [x] §3.3 CCDB source + expectations + example
4. [x] §3.4 docs hosting: shared path, incremental rebuild, pruning job
5. [x] §3.4 trends: results table + Grafana panel
6. [x] §3.5 reshuffle + documentation rewrite
7. [x] review pass against §5/§6 rules

## 5. Rules for documentation and comments

Comments in code:

1. Comments serve a fresh developer reading the code — never narrate history.
   No "2026 modernization: we moved X to Y" changelogs. The one exception: a
   warning that earns its place by preventing a future mistake ("this looks
   like a bug but isn't", "do not simplify this arithmetic without
   re-baselining").
2. A comment must genuinely explain, or not exist. `madr0 — nominal module
   count (peak-count guard)` tells nothing; `madr0 — peak budget: a cluster of
   nadc hits may have at most madr0/nadc − 3 peaks` tells everything. If the
   comment restates the name or the next line, delete it.
3. Every public function is documented, including every parameter. `ia`,
   `id`, `lencl` are opaque until someone writes down what they hold, what
   units, what index base. Shared parameter conventions get one glossary
   block; separate public declarations from internal ones.
4. No invented jargon ("monster event", "arena") and no codebase slang the
   reader can't look up. A test comment states the mechanism: what could
   break, through which path, and how this test would expose it.
5. One declaration per line. `int *ia; double *id; int *lencl;` on one line
   is write-only code.
6. Format for clarity, not for the 80th column. Either one line, or one
   parameter per line with aligned comments — decide per case. A function
   ending in undocumented `*x2, *y2` is not serious.
7. Descriptive names in all new code — tests included, because tests are read
   as documentation. No `m`/`r`/`c`/`em`/`ep` letter-thrift. Historical
   algorithm internals are renamed gradually, not left forever and not
   churned all at once.

Documentation and prose (README, docs, website):

8. No editorializing about difficulty or quality. Never "the design rule is
   simple", "how to run it right", "with real numbers", "physics heart of the
   library". State the rule; the reader decides what's simple.
9. Plain factual titles. "Multithreading", not "Multithreading — how to run
   it right". If a title is information-free, move the informative part
   (e.g. "EIC B0") into the first sentence where it carries content.
10. No water. "Pick the route that matches how you work", "not merely safe — it is exact" — all deleted without
    loss. The test: remove the sentence; if nothing is lost, it was water.
11. Facts survive every cleanup. Numbers, guarantees, mechanisms, validated
    claims stay; only the packaging gets shorter.
12. Tutorials show the real thing: actual numbers from actual runs,
    raw-DAQ-order inputs (never imply sorting that isn't required), every
    cell class visible, and explicit interpretation of the outputs —
    including the ugly regimes (merged clusters, shared sizes).
13. Test/infrastructure documentation answers "where does this come from?" —
    an explicit map of who provides which helper, macro, and compile
    definition, plus the house rule (shared things live in one place). Frozen
    data formats are documented at the single boundary that converts them.

Discipline:

14. Apply at write time, not as a later cleanup pass — and any mechanical
    pass (types, formatting) is validated by the full test suite and
    byte-identity snapshots before it counts as done.

## 6. Writing rules from the article work

15. Plain register everywhere, titles most of all. Words rejected in review:
    "boom", "ad hoc", "siloed", "de facto", "hollow", "archaeology",
    "confrontation", "deserve", "guard". If a phrase reads clever, replace it
    with the boring equivalent; the facts carry the text.
16. Claims are verified at the source before they are written. Tool coverage
    claims come from reading the shipped code, not the tool's own
    description; database claims come from the live schema or the repo.
    Numbers carry their provenance (which run, which table, which version).
17. Nominal capability is not actual capability. If a package advertises a
    metric but implements a field-presence check or a Boolean flag, the text
    says what the code does. State it neutrally; the reader draws the
    conclusion.
18. Recommendations must be incremental and realistically fundable. Recommend
    the step that reuses what already exists at execution time, not the
    program nobody will be paid to build. Name adopted technology as adopted,
    not as proposed.
19. Deliberate design is not a defect. Before calling a property of an
    existing system a gap, state what the design intended (RCDB's automated,
    no-human-in-the-loop collection; CCDB's software-facing immutability) and
    frame the gap as a limit of extension to new uses.
20. Symbols and tables must read at a glance. A verdict scale is ordered and
    visually graded (filled → half → open → none), with the legend stating
    the order; letter codes that require the caption to decode are not
    acceptable.
21. Every result that constrains text elsewhere is cross-checked after edits:
    counts quoted in prose match the tables, section labels match their
    references, and a claim weakened in one place is weakened everywhere.
22. Sanitization: no personal names of non-authors, no private or
    collaboration-internal links in public text.

In general use Google developer documentation style guide
