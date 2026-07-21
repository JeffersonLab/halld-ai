"""Convert a GlueX flattened analysis ROOT tree into a flat pandas DataFrame.

The flat trees produced by the GlueX analysis chain (ReactionFilter -> DSelector
-> "flat tree", or the FSRoot-style ``MakeFlatTrees`` output) store one row per
*particle combo* that survives the analysis cuts. Most branches are already
scalar (``run``, ``event``, ``kin_chisq``, dE/dx, timing chi^2, ...). A handful
of branches are stored as ``TLorentzVector`` objects; we read their components
with awkward-array and derive a few physics scalars (momentum, energy, invariant
mass) so the whole row is rectangular and Great-Expectations-friendly.

No ROOT installation is required: everything runs through ``uproot`` + ``awkward``,
which is the supported path on Windows.
"""

from __future__ import annotations

from pathlib import Path

import awkward as ak
import numpy as np
import pandas as pd
import uproot
from scipy.stats import chi2 as _chi2

# Particle rest masses (GeV), PDG.
M_PI = 0.13957039

# Scalar branches we copy through verbatim. Keeping an explicit allow-list makes
# the resulting schema stable and self-documenting (important for FAIR/AI-ready
# provenance) rather than depending on whatever happens to be in the file.
SCALAR_BRANCHES = [
    "run",
    "event",
    "weight",
    "kin_chisq",
    "kin_ndf",
    "pip_dedx_cdc",
    "pim_dedx_cdc",
    "p_dedx_cdc",
    "pip_chisq_time",
    "pip_ndf_time",
    "pip_beta_time",  # known to be ~1% NaN in the reference file -> completeness demo
    "pim_beta_time",
]

# TLorentzVector branches we expand into derived scalars.
P4_BRANCHES = {
    "beam": "beam_p4_kin",
    "pip": "pip_p4_kin",
    "pim": "pim_p4_kin",
    "p": "p_p4_kin",
}


def _p4_components(arr: ak.Array) -> dict[str, np.ndarray]:
    """Return E, px, py, pz, |p| numpy arrays from a TLorentzVector branch."""
    e = ak.to_numpy(arr["fE"]).astype(np.float64)
    px = ak.to_numpy(arr["fP"]["fX"]).astype(np.float64)
    py = ak.to_numpy(arr["fP"]["fY"]).astype(np.float64)
    pz = ak.to_numpy(arr["fP"]["fZ"]).astype(np.float64)
    p = np.sqrt(px * px + py * py + pz * pz)
    return {"E": e, "px": px, "py": py, "pz": pz, "p": p}


def flat_tree_to_dataframe(
    root_path: str | Path,
    tree_name: str | None = None,
) -> pd.DataFrame:
    """Read a GlueX flat tree and return one row per combo as a DataFrame.

    Parameters
    ----------
    root_path:
        Path to the ``.root`` file holding the flat tree.
    tree_name:
        Name of the TTree. If ``None``, the single TTree in the file is used
        (and an error is raised if the file holds zero or several trees).
    """
    root_path = Path(root_path)
    with uproot.open(root_path) as f:
        if tree_name is None:
            trees = [
                k.split(";")[0]
                for k, v in f.items(recursive=True)
                if "TTree" in str(getattr(v, "classname", ""))
            ]
            trees = sorted(set(trees))
            if len(trees) != 1:
                raise ValueError(
                    f"Expected exactly one TTree in {root_path.name}, found {trees}"
                )
            tree_name = trees[0]
        tree = f[tree_name]

        cols: dict[str, np.ndarray] = {}

        present = set(tree.keys())
        for br in SCALAR_BRANCHES:
            if br in present:
                cols[br] = tree[br].array(library="np")

        p4: dict[str, dict[str, np.ndarray]] = {}
        for label, br in P4_BRANCHES.items():
            if br in present:
                p4[label] = _p4_components(tree[br].array())

    # Derived per-particle kinematics.
    for label, comp in p4.items():
        cols[f"{label}_E"] = comp["E"]
        cols[f"{label}_p"] = comp["p"]

    # Derived: pi+ pi- invariant mass (a physics observable with a known range).
    if "pip" in p4 and "pim" in p4:
        a, b = p4["pip"], p4["pim"]
        e = a["E"] + b["E"]
        px = a["px"] + b["px"]
        py = a["py"] + b["py"]
        pz = a["pz"] + b["pz"]
        m2 = e * e - (px * px + py * py + pz * pz)
        cols["m_pippim"] = np.sqrt(np.clip(m2, 0.0, None))

    # Derived: kinematic-fit confidence level (uniform on [0,1] for good fits).
    if "kin_chisq" in cols and "kin_ndf" in cols:
        cols["kin_cl"] = _chi2.sf(
            cols["kin_chisq"].astype(np.float64),
            cols["kin_ndf"].astype(np.float64),
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            cols["kin_chisq_per_ndf"] = cols["kin_chisq"].astype(np.float64) / np.where(
                cols["kin_ndf"] == 0, np.nan, cols["kin_ndf"]
            )

    df = pd.DataFrame(cols)
    df.attrs["source_file"] = str(root_path)
    df.attrs["tree_name"] = tree_name
    return df


if __name__ == "__main__":
    import sys

    path = sys.argv[1] if len(sys.argv) > 1 else "data/gluex/flat_data.root"
    frame = flat_tree_to_dataframe(path)
    print(f"tree: {frame.attrs['tree_name']}  rows: {len(frame)}  cols: {len(frame.columns)}")
    with pd.option_context("display.max_columns", None, "display.width", 200):
        print(frame.describe(include="all").T)
