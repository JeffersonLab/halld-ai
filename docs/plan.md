# Integrating Hall D (GlueX) data into Great Expectations

**Status:** working prototype on real GlueX data + recommendation.
**Audience:** Hall D AI-readiness / data-quality effort (LDRD).
**Scope:** how to feed GlueX data at every data-taking and processing stage into
[Great Expectations](https://greatexpectations.io) (GE) and emit deterministic
quality metrics that map onto the AI-readiness framework (Quality → Completeness,
Anomalies, Duplication, …).

---

## 1. TL;DR / recommendation

* **Adopt GE 1.x (fluent API).** We are on `great_expectations==1.18`. The legacy
  `0.18` `DataContext`/CLI style is gone — all recipes here use the 1.x fluent API.
* **Primary path = uproot → pandas/Arrow → GE in-memory** (Option A). It is the
  simplest, has zero native dependencies (no ROOT install — works on Windows and
  `ifarm` alike), and it is **proven working in this repo** against a real GlueX
  flat tree (`src/halld_ge/run_flat_tree.py`).
* **Scale-out path = uproot → Parquet (partitioned by run) → DuckDB → GE SQL**
  (Option B) for whole-run-period validation without loading data into RAM. The
  data plumbing works today; the GE↔DuckDB *binding* is currently blocked by a
  third-party dialect bug (see §4.2) — pin/patch needed before production.
* **CSV (Option C) is a fallback only** — lossy on types, no nesting, slow. Use it
  for one-off interop, never as the standing pipeline.
* **The right answer is a mix:** one thin **exporter** per stage produces a
  flattened columnar extract (Arrow/Parquet); GE then runs on that extract via
  whichever engine (pandas for small/interactive, DuckDB-SQL for bulk). The
  expectation *suites are identical* across engines — only the datasource changes.

```
                                          ┌─ pandas DataFrame ──► GE (Option A)  ◄ proven
 EVIO / HDDM / ROOT ──► exporter ──► Arrow ┤
   (per stage)        (uproot, …)          └─ Parquet ─► DuckDB ─► GE SQL (Option B) ◄ scale
```

---

## 2. Why a flattened columnar extract is the seam

GE validates **rectangular, columnar** data (one row = one observation, typed
scalar columns). GlueX data is none of that natively: EVIO is a nested DAQ
container, HDDM/REST is a hierarchical event model, PART trees carry jagged
per-combo arrays and `TLorentzVector` objects. So every path begins by **flattening
to a typed table**, and the only question is *which engine consumes the table*.

This is also the FAIR-friendly move: the extract has an explicit, declared schema
(unlike the implicit one buried in C++ headers), which is exactly what the
LDRD doc calls out as missing under *Interoperable*.

Choosing the **row grain** per stage is the key design decision (see §5).

---

## 3. The three options, concretely

### Option A — in-memory pandas (RECOMMENDED default) ✅ working

`uproot` reads a ROOT TTree with **no ROOT install**. Flat (scalar) branches come
straight across; jagged branches (`library="ak"`) get flattened/exploded;
`TLorentzVector` branches are decomposed into `E, px, py, pz` and reduced to
derived scalars (momentum, invariant mass). Then hand the DataFrame to GE.

```python
import great_expectations as gx
import great_expectations.expectations as gxe

context = gx.get_context(mode="file")                 # versionable project under ./gx
ds   = context.data_sources.add_pandas("gluex_pandas")
asset = ds.add_dataframe_asset("flat_tree")
batch = asset.add_batch_definition_whole_dataframe("whole_frame")

suite = context.suites.add(my_suite)                  # gxe.ExpectColumn... objects
vd = context.validation_definitions.add(
    gx.ValidationDefinition(data=batch, suite=suite, name="vd"))
result = vd.run(batch_parameters={"dataframe": df})   # df from uproot
```

* **Pros:** trivial setup, every GE expectation works, Data Docs render, runs
  anywhere. Best for a single file / single run / interactive QA.
* **Cons:** the batch must fit in RAM. A single GlueX run's flat tree is fine;
  a whole run period is not.
* **See:** `src/halld_ge/convert.py` (+ `run_flat_tree.py`). Demonstrated on
  `pippimeta__B4_M17` (14 407 combos): **21/22 expectations pass**, and GE catches
  a real defect — `pip_beta_time` is null in 1.35 % of rows (TOF β missing).

### Option B — DuckDB → GE SQL (scale-out) ⚠ data path works, GE binding blocked

Write each run's extract to **Hive-partitioned Parquet** (`run=NNNNNN/part.parquet`),
expose it as a DuckDB view, and let GE push expectations down as SQL aggregates.
Only small aggregate rows return to Python, so validation is memory-bounded and
DuckDB prunes partitions/columns.

```python
# build once: a DuckDB view over the whole Parquet tree
con.execute("CREATE VIEW flat_tree AS "
            "SELECT * FROM read_parquet('data/parquet/run=*/*.parquet', hive_partitioning=true)")

ds    = context.data_sources.add_sql("gluex_duckdb", connection_string="duckdb:///data/gluex.duckdb")
asset = ds.add_table_asset("flat_tree", table_name="flat_tree")
batch = asset.add_batch_definition_whole_table("whole")
# ... same suite, same ValidationDefinition.run()
```

* **Pros:** scales past RAM, column/partition pushdown, one DuckDB file can hold
  views over every run period, **incremental** (point the suite at the newest
  `run=*` partition as files land), reads Parquet/CSV/Arrow directly.
* **Cons / blocker:** `duckdb-engine 0.17.0` derives from the **PostgreSQL**
  SQLAlchemy dialect; under SQLAlchemy 2.0.x GE's metric resolution triggers
  postgres-only post-exec code (`_log_notices`, `current_schema()`) against the
  DuckDB connection and raises `AttributeError`. GE swallows it and **every metric
  resolves to `{}`** → 0/N pass. The *data path is verified* (a plain SQLAlchemy
  `SELECT count(*), avg(beam_E)` returns the right numbers — see
  `run_flat_tree_duckdb.py`); only the GE binding is broken in this version combo.
* **Fixes to evaluate (next step):** pin a known-good `duckdb-engine`, try the
  alternative `duckdb-sqlalchemy` dialect, or use GE's SQLite/Postgres backend.
  This is the single most important Option-B follow-up.

### Option C — CSV conversion (fallback only)

`df.to_csv(...)` then a pandas/`read_csv` datasource. Works, but loses dtypes
(everything re-inferred), can't represent nesting, and is slow/large. Use only
for ad-hoc exchange with a tool that demands CSV. Prefer Parquet everywhere else.

| | A: pandas | B: DuckDB-SQL | C: CSV |
|---|---|---|---|
| Native deps | none | none | none |
| Scales past RAM | ✗ | ✓ | ✗ |
| Type fidelity | full | full | lost |
| Pushdown / partitions | ✗ | ✓ | ✗ |
| GE status here | ✅ working | ⚠ binding blocked | ✅ (lossy) |
| Use for | single run, interactive | run periods, bulk/backfill | one-off interop |

---

## 4. Reproduce the prototype

```bash
uv sync
# Option A — in-memory pandas (fully working)
uv run python -m halld_ge.run_flat_tree   data/gluex/flat_data.root
# Option B — Parquet + DuckDB (data path verified, GE binding diagnosed)
uv run python -m halld_ge.run_flat_tree_duckdb data/gluex/flat_data.root
```

Test data is a **real GlueX flat tree** committed publicly in
`JeffersonLab/gluex_workshops` (tutorial_2019/session0h/MakeFlatTrees):
γp → π⁺π⁻η p, run 31000, 14 407 combos, 173 branches. Downloaded to
`data/gluex/flat_data.root`. (The session2c "…flat…" files are *histogram*
outputs, not trees — "flat" there means flat amplitude weighting.)

Outputs: machine-readable metrics in `results/run31000__pippimeta__B4_M17.json`
(e.g. `unexpected_count: 195, unexpected_percent: 1.35` for the TOF-β gap) and
HTML Data Docs under `gx/uncommitted/data_docs/local_site/index.html`.

---

## 5. Per-stage roadmap — "all data taking and processing steps"

One exporter + one (or two) suite(s) per stage. Row grain matters most.

| Stage | Source | Reader | Row grain (1 row =) | Example expectations |
|---|---|---|---|---|
| **RCDB** run conditions | DB | SQL/pandas | one run | `run_number` not-null & **unique** & increasing; `run_type` in set; `num_events ≥ 0`; `beam_current` in range |
| **CCDB** constants | DB | SQL/pandas | one (table, run-range, variation) | `run_min ≤ run_max`; `variation` in set; `created` not-null; constants within physical bounds |
| **Raw EVIO** (DAQ) | EVIO4 | exporter¹ | one (event, channel hit) | `rocid/slot/channel` not-null & in valid set; fADC sample ∈ [0, 4095]; hit multiplicity per event in range; trigger-bit set membership |
| **REST / HDDM** (recon) | HDDM | exporter² | one reconstructed event | `event/run` not-null; `n_charged_tracks ∈ [0,40]`; `n_showers` in range; vertex z ∈ [target window]; per-event energy sums bounded |
| **PART** (ReactionFilter) | ROOT TTree | **uproot** | one particle-combo | `run/event/combo` not-null; `kin_chisq ≥ 0`; beam E in tagger range; `|p|` non-negative & < beam; `kin_cl ∈ [0,1]` |
| **DSelector / flat** (analysis) | ROOT flat tree | **uproot** | one accepted combo | **this prototype**: see `suites.py` — completeness, physics ranges, run/ndf provenance, mass window, drift means |
| **MC** (MCWrapper) | HDDM/ROOT | uproot/exporter² | one generated/recon event | truth present; generated vs reconstructed counts consistent; thrown kinematics in generator config bounds |

¹ EVIO4 reader needed — `pyevio` is **EVIO6-only**, so raw DAQ needs the existing
JLab EVIO4 tooling (or `hd_dump`) to emit a flat table; out of scope for now.
² HDDM has no uproot path; needs the built `hddm_*` python bindings or a small
`hd_root`-side dumper. Reconstruction-level suites depend on that exporter.

**"Comparable" / drift:** every stage keeps two suite tiers —
1. **physical-bounds** suite (hard limits, runs on every batch, never changes), and
2. **reference/drift** suite whose `ExpectColumnMeanToBeBetween` /
   `ExpectColumnKLDivergenceToBeLessThan` windows are seeded from a blessed
   reference run and **re-derived per run period**. Diffing observed aggregates
   across runs is how data drift gets tracked over time.

---

## 6. How GE results feed the AI-readiness framework

GE result JSON is already per-expectation `{success, observed_value,
unexpected_count, unexpected_percent, …}`. The mapping is direct:

| GE expectation family | Readiness sub-criterion |
|---|---|
| `expect_column_values_to_not_be_null` | 1.1 Completeness |
| `expect_column_values_to_be_between`, distributional | 1.2 Anomalies |
| `expect_*_unique`, compound uniqueness | 1.3 Duplication |
| `expect_column_values_to_be_of_type`, schema/column-set | 3.1/3.2 Standardization & schema |
| mean/median/KL drift vs reference | "Comparable" |

So each validation run emits a row of deterministic Quality metrics keyed by
`(run_number, recon_version, variation)` — ready to land in the **Rucio metadata
catalog (JSONB)** and surface in Data Docs / InvenioRDM. See `docs/policy.md`.

---

## 7. What GE does **not** cover (needs custom JLab tooling)

GE is a tabular contract checker. It is silent on, and we must build separately:

* **Provenance / lineage** (source→transform→sink graph, content hashes,
  software+CCDB versions). GE only stamps a `run_id`. → W3C PROV / Rucio.
* **The HDDM/REST schema itself** (typed event model, units, cardinality). GE can
  check a *flattened extract* but not the native hierarchical schema. → schema
  registry from the HDDM XML + EDM headers.
* **Security / access control / privacy.** Out of GE scope entirely.
* **Raw EVIO4 ingestion.** Needs an EVIO4→table exporter (pyevio is EVIO6-only).

These gaps are exactly the "custom implementation tied to nuclear physics data"
the LDRD framework anticipates.
