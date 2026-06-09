# Hall D data-validation policy (Great Expectations)

Draft governance policy for running Great Expectations (GE) across GlueX/Hall D
data taking and processing. Companion to `docs/plan.md`. This is a starting
policy for review by the Hall D software / offline group — not yet ratified.

---

## 1. Principles

1. **Validate every stage, every run.** Each data-taking and processing step
   (RCDB, CCDB, raw, REST, PART, analysis, MC) has a GE suite. New runs are
   validated as they fill; old runs are back-filled.
2. **Deterministic & defensible.** Every readiness verdict traces to either the
   underlying data (a computed metric) or a recorded rule (an expectation with a
   documented threshold and a threshold *origin*).
3. **Suites are source; results are outputs.** Author once, review, version. Never
   commit regenerated artifacts.
4. **Engine-agnostic suites.** The same suite runs on pandas (small) or DuckDB-SQL
   (bulk). Only the datasource changes.

---

## 2. Repository layout (versioned in git)

```
halld-ai/
├── pyproject.toml / uv.lock        # pinned env (uv) — REVIEWED dependency bumps
├── src/halld_ge/
│   ├── convert.py                  # exporter: ROOT flat tree -> typed DataFrame
│   ├── suites.py                   # expectation suites (the reviewable contract)
│   ├── run_flat_tree.py            # pandas runner (Option A)
│   └── run_flat_tree_duckdb.py     # DuckDB/SQL runner (Option B)
├── gx/                             # file-backed GE context
│   ├── expectations/               # ✔ VERSION (suite JSON)
│   ├── checkpoints/                # ✔ VERSION (checkpoint config)
│   ├── validation_definitions/     # ✔ VERSION
│   └── uncommitted/                # ✘ GITIGNORE (results, Data Docs, local store)
├── docs/                           # ✔ VERSION (plan, policy, per-stage notes — md)
├── data/                           # ✘ GITIGNORE (ROOT, Parquet, .duckdb)
└── results/                        # ✘ GITIGNORE (per-run JSON metrics → Rucio)
```

**Version (`git`):** expectation suites, checkpoints, validation definitions,
exporters, runners, docs, pinned env.
**Do NOT version (outputs):** validation result JSON, Data Docs HTML, the local
metadata store, and all data files. These are regenerated and routed to Rucio /
object store / InvenioRDM.

---

## 3. Running modes

### 3.1 New data (as it fills)
The offline processing / monitoring workflow invokes **one checkpoint per run**
right after a stage produces its output:

```bash
uv run python -m halld_ge.run_flat_tree /path/to/<run>/flat_tree.root
```

Emits `results/run<N>__<tree>.json` and updates Data Docs. Wire this into the
launch/monitoring system (or a cron over the incoming spool).

### 3.2 Old data (backfill)
The **same** checkpoint is looped over a manifest of existing run periods/files.
No new code — iterate paths, run the checkpoint per file. Results accumulate in
the same store keyed by run, so old and new are directly comparable.

### 3.3 Run identity
Every validation `run_id` is keyed by the Hall D natural key:

```
(run_number, reconstruction/launch version e.g. "recon-2023_01-ver03",
 CCDB/calibration variation e.g. "default" | "mc")
```

This is what makes results joinable to RCDB/CCDB and trackable over time.

---

## 4. Thresholds: provenance is a first-class field

Every expectation must declare **why** its threshold is what it is. Two origins:

* **Physics-derived** — true for any run by construction (beam E inside the
  tagger range; `|p| ≥ 0`; confidence level ∈ [0,1]; `kin_ndf` fixed by topology).
  These are *hard* and rarely change.
* **Data-derived** — profiled from a blessed **reference/golden run** (mean
  coherent-peak energy, χ²/ndf scale, completeness floor). These are *soft*,
  **re-derived per run period**, and changes are reviewed.

In this repo the origin is recorded in each expectation's `meta`
(`ai_readiness_category`, `rationale`). Data-derived windows must cite the
reference run they came from.

---

## 5. Suite authorship & review

* **Authors:** detector/working-group experts own the suite for their stage
  (e.g. BCAL group owns BCAL-hit expectations). A data-quality coordinator owns
  the cross-cutting identity/provenance expectations.
* **Process:** suites change via **pull request**. A PR that loosens or removes an
  expectation, or moves a threshold, must state the origin (§4) and the reference
  run. Tightening on physics grounds is encouraged; loosening needs justification.
* **Naming convention:**
  `gluex_<stage>__<detector-or-reaction>[__<engine>]`, e.g.
  `gluex_flat_tree__pippim`, `gluex_rest__bcal`, `gluex_rcdb__runlevel`.
* **CI:** run the suites against a small committed reference extract on every PR so
  a broken exporter or suite is caught before merge.

---

## 6. Results → Rucio → readiness metrics

GE result JSON is the deterministic Quality layer. Per run, extract
`{expectation_type, column, success, observed_value, unexpected_percent}` and
write it to the **Rucio metadata catalog (JSONB)** under the run's DID, plus the
readiness category from the expectation `meta`. Data Docs HTML goes to an object
store / InvenioRDM record so a human (or an AI agent) can read the context.
The mapping GE-family → readiness sub-criterion is in `docs/plan.md` §6.

---

## 7. Out of scope for GE (tracked elsewhere)

Provenance/lineage graphs, the native HDDM/REST schema, security & access
control, and raw **EVIO4** ingestion (pyevio is EVIO6-only) are **not** GE's job.
They need custom JLab tooling (W3C PROV / Rucio, a schema registry, the
filesystem/auth layer, and an EVIO4→table exporter respectively). See
`docs/plan.md` §7.

---

## 8. Open items

* [ ] **Option B blocker:** resolve `duckdb-engine`↔SQLAlchemy-2.x dialect bug
      (pin/patch duckdb-engine, or evaluate `duckdb-sqlalchemy`). Blocks bulk SQL
      validation. (`docs/plan.md` §3 Option B.)
* [ ] EVIO4→table exporter for raw-stage suites.
* [ ] HDDM/REST exporter (python `hddm_*` bindings or `hd_root` dumper).
* [ ] RCDB/CCDB datasource + suites.
* [ ] Define the blessed reference run per run period; automate threshold
      re-derivation + PR.
* [ ] Rucio JSONB writer for result JSON.
