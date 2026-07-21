# Design

## Engine

GE validates rectangular, typed, columnar data. GlueX formats are not that
natively: EVIO is a nested DAQ container, HDDM/REST a hierarchical event
model, analysis trees carry jagged arrays and `TLorentzVector` objects. Every
validation therefore starts by flattening one data kind into a typed pandas
DataFrame; GE 1.x (fluent API, file-backed project under `gx/`) runs on that
frame in memory.

In-memory pandas covers the proof of concept: a run's flat tree (14,407
combos, 23 derived columns) validates in about a second, and RCDB returns
20 runs × 61 conditions in 0.26 s. The batch must fit in RAM, which holds for
single runs and run-period condition/constants tables, not for a run period
of combos.

The SQL scale-out attempt (Parquet partitioned by run → DuckDB → GE SQL) is
parked in `attic/`: `duckdb-engine` 0.17.0 derives from the PostgreSQL
SQLAlchemy dialect, and under SQLAlchemy 2.x GE's metric resolution triggers
postgres-only post-execution code (`_log_notices`, `current_schema()`) that
raises `AttributeError`; GE swallows the error and every metric resolves
empty, 0/N pass. The data path itself is verified — plain SQLAlchemy
aggregates return correct numbers — only the GE binding is broken in this
version pairing.

## Row grain per data kind

| Data kind | Source | One row is | Module |
|---|---|---|---|
| Flat tree | ROOT flat tree via uproot, no ROOT install | one particle combo surviving analysis cuts | `sources/flat_tree.py` |
| Run conditions | RCDB (`rcdb2` MySQL) | one run, one column per condition type | `sources/rcdb_conditions.py` |
| Calibration constants | CCDB (`ccdb` MySQL) | one run: assignment metadata + the table's constants, multi-row tables flattened with `r<i>_` column prefixes | `sources/ccdb_constants.py` |
| Cross-database consistency | RCDB + CCDB merged per run | one run with both beam-energy values and their ratio | built in `examples/05_beam_energy_consistency.py` |

Data kinds not yet covered, and what each needs first:

| Data kind | One row would be | Missing piece |
|---|---|---|
| Raw DAQ (EVIO) | one (event, channel hit) | an EVIO4-to-table exporter; `pyevio` reads only EVIO6 |
| Reconstruction (REST/HDDM) | one reconstructed event | the `hddm_*` python bindings or an `hd_root`-side dumper; no uproot path exists |
| Analysis launch (PART trees) | one particle combo | uproot reads these today; a suite is straightforward |
| Simulation (MC) | one generated/reconstructed event | same HDDM exporter; MC and real data converge at REST, so REST-level suites apply to both |

## Where validation attaches

One checkpoint run per data movement, with the stage in the run name so the
Data Docs index groups by it:

| Movement | Trigger | Suite |
|---|---|---|
| DAQ → RCDB | after run-conditions ingestion | `rcdb_run_conditions` |
| calibration → CCDB | after constants are published | `ccdb_<table>` |
| reconstruction → REST | after a pass completes | (needs the HDDM exporter) |
| flat-tree production | after the tree is written | `gluex_flat_tree__*` |

The full GlueX processing chain (EVIO → REST/HDDM → PART trees → flat trees,
with RCDB/CCDB/HDDS indexed by run number) is documented in the GlueX
detector paper, [arXiv:2005.14272](https://arxiv.org/abs/2005.14272) §13–14;
the software lives in the [JeffersonLab](https://github.com/JeffersonLab)
GitHub organization (`halld_recon`, `halld_sim`, `gluex_root_analysis`,
`rcdb`, `ccdb`, `hdds`).

## What GE does not cover

GE is a tabular contract checker. Out of its scope, and needed separately:

- Provenance and lineage (source→transform→sink graphs, content hashes,
  software and calibration versions). GE stamps only a run id.
- The native HDDM/REST schema. GE checks a flattened extract, not the
  hierarchical event model, its units or cardinality.
- Access control and security.
- Reading raw EVIO4 at all (see the exporter table above).
