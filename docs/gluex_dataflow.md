# GlueX / Hall D data flow — and which repository owns each step

Sources: GlueX *Beamline and Detector* paper ([arXiv:2005.14272](https://arxiv.org/abs/2005.14272),
§13 Reconstruction/Analysis & Fig. 38, §14 Monte Carlo & Fig. 40) cross-checked
against the canonical [JeffersonLab](https://github.com/JeffersonLab) GitHub org.

Two production lanes (real data, Monte Carlo) **converge at REST** and share three
run-number-indexed services (CCDB, RCDB, HDDS). Data formats travel along the
edges: **EVIO** (raw) → **HDDM/REST** (reconstructed) → **ROOT TTree** (analysis/PART)
→ **ROOT flat tree** (final).

```mermaid
flowchart LR
    %% ---------- REAL DATA LANE ----------
    subgraph REAL["REAL DATA"]
        direction LR
        DET["Beam + Detector<br/>trigger / readout"]
        DAQ["DAQ event build<br/><i>CODA</i>"]
        TAPE[("FULL RAW DATA<br/>tape / MSS")]
        CAL["Calibration pass<br/>(10–20% subset)<br/><i>halld_recon</i>"]
        MON["Monitoring<br/>(first 5 files/run)<br/><i>halld_recon</i>"]
        RECO["Reconstruction<br/>hd_root · DANA plugins<br/><i>halld_recon / JANA2</i>"]
        ALAUNCH["Analysis launch<br/>analysis lib · ReactionFilter<br/><i>halld_recon</i>"]
        DSEL["DSelector<br/>flat trees<br/><i>gluex_root_analysis</i>"]
        PWA["Partial-wave analysis<br/><i>AmpTools</i>"]
    end

    DET -->|EVIO| DAQ
    DAQ -->|EVIO| TAPE
    TAPE -->|EVIO| CAL
    TAPE -->|EVIO| MON
    TAPE -->|EVIO| RECO
    MON -->|REST + hists| QA{{QA / validate}}
    RECO -->|REST · HDDM| ALAUNCH
    ALAUNCH -->|ROOT TTree<br/>PART| DSEL
    DSEL -->|ROOT flat tree| PWA

    %% ---------- SHARED SERVICES ----------
    subgraph SVC["SHARED SERVICES — indexed by run number"]
        direction LR
        CCDB[("CCDB<br/>calibrations · geometry<br/>variations · field maps<br/><i>ccdb</i>")]
        RCDB[("RCDB<br/>run conditions · EPICS<br/><i>rcdb</i>")]
        HDDS["HDDS geometry / material<br/>baseline XML<br/><i>hdds</i>"]
    end

    CAL -.publishes.-> CCDB
    RCDB -. run conditions .-> RECO
    CCDB -. constants .-> RECO
    HDDS -. geometry .-> CCDB

    %% ---------- MONTE CARLO LANE ----------
    subgraph MC["MONTE CARLO  ·  orchestrated by gluex_MCwrapper"]
        direction LR
        GEN["Event generators<br/>genr8 · bggen · genEtaRegge · gen_amp<br/><i>halld_sim</i>"]
        SIM["Simulation<br/>hdgeant / hdgeant4<br/><i>halld_sim · HDGeant4</i>"]
        SMEAR["Smearing + bg overlay<br/>mcsmear<br/><i>halld_sim</i>"]
    end

    GEN -->|HDDM| SIM
    SIM -->|HDDM| SMEAR
    SMEAR -->|HDDM| RECO
    CCDB -. fields / geometry .-> SIM
    RCDB -. run conditions .-> SMEAR
    BG[("random-trigger<br/>background")] -. pile-up .-> SMEAR

    classDef recon fill:#065A82,stroke:#063,color:#fff;
    classDef sim fill:#1C7293,stroke:#063,color:#fff;
    classDef db fill:#E08A1E,stroke:#7a4,color:#fff;
    classDef ana fill:#2E9E5B,stroke:#063,color:#fff;
    classDef store fill:#16213E,stroke:#000,color:#fff;
    class CAL,MON,RECO,ALAUNCH recon;
    class GEN,SIM,SMEAR sim;
    class CCDB,RCDB,HDDS db;
    class DSEL,PWA ana;
    class TAPE,BG store;
```

## Who owns what

| # | Step | What it does | Repository | Output format |
|---|------|--------------|------------|---------------|
| 1 | **DAQ / readout** | trigger, event building, raw write | CODA (JLab DAQ); format [`JeffersonLab/evio`](https://github.com/JeffersonLab/evio) | EVIO |
| 2 | **Run logging** | run #, timestamps, EPICS@prestart, comments | [`JeffersonLab/rcdb`](https://github.com/JeffersonLab/rcdb) | DB rows |
| 3 | **Calibration** | iterative constants (timing, gains, alignment) | [`JeffersonLab/halld_recon`](https://github.com/JeffersonLab/halld_recon) → [`ccdb`](https://github.com/JeffersonLab/ccdb) | CCDB tables |
| 4 | **Geometry / material** | detector spec XML, baseline + field maps | [`JeffersonLab/hdds`](https://github.com/JeffersonLab/hdds) (run-specific variations stored in CCDB) | HDDS XML |
| 5 | **Monitoring** | first 5 files/run, fast QA | [`JeffersonLab/halld_recon`](https://github.com/JeffersonLab/halld_recon) | REST + ROOT hists |
| 6 | **Reconstruction** | `hd_root` / DANA plugins: raw → reconstructed | [`halld_recon`](https://github.com/JeffersonLab/halld_recon) on [`JANA2`](https://github.com/JeffersonLab/JANA2) | REST (HDDM) |
| 7 | **Offsite workflow** | tape stage, transfer, OSG/NERSC/PSC submit | SWIF2 (JLab SciComp), CVMFS, containers | — |
| 8 | **Analysis launch** | analysis library + ReactionFilter: REST → combos + kin. fit | [`halld_recon`](https://github.com/JeffersonLab/halld_recon) | ROOT TTree (PART) |
| 9 | **Final analysis** | DSelector cuts → flat trees | [`JeffersonLab/gluex_root_analysis`](https://github.com/JeffersonLab/gluex_root_analysis) | ROOT flat tree |
| 10 | **PWA** | amplitude / partial-wave fits | [`mashephe/AmpTools`](https://github.com/mashephe/AmpTools) | fit results |
| 11 | **MC generators** | genr8, bggen (Pythia), genEtaRegge, gen_amp, particle gun | [`JeffersonLab/halld_sim`](https://github.com/JeffersonLab/halld_sim) | HDDM |
| 12 | **MC simulation** | Geant tracking: hdgeant (G3) / hdgeant4 (G4) | [`halld_sim`](https://github.com/JeffersonLab/halld_sim), [`HDGeant4`](https://github.com/JeffersonLab/HDGeant4) | HDDM |
| 13 | **MC smearing** | detector response + random-trigger bg overlay | [`halld_sim`](https://github.com/JeffersonLab/halld_sim) (`mcsmear`) | HDDM |
| 14 | **MC orchestration** | job splitting, OSG submission, software versioning | [`JeffersonLab/gluex_MCwrapper`](https://github.com/JeffersonLab/gluex_MCwrapper) | — |
| — | **Data model** | HDDM event format + REST schema (all intermediate streams) | schemas/tools in [`halld_recon`](https://github.com/JeffersonLab/halld_recon) | HDDM |
| — | **Environment / build** | green-field install, build & launch scripts | [`gluex_install`](https://github.com/JeffersonLab/gluex_install), [`hd_utilities`](https://github.com/JeffersonLab/hd_utilities) | — |

**Key:** the **same `hd_root` reconstruction** (step 6) processes both real raw
EVIO and smeared MC, which is why both lanes converge at REST — and why a GE suite
written for REST/PART validates real *and* simulated data unchanged.
