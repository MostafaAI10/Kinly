"""Load the pinned Datasets-branch CSVs and build the modelling table."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from features import FEATURES, pair_features

FILES = ("caregivers.csv", "care_requests.csv", "matching_pairs.csv")
LIST_COLS = ("required_skills", "requested_days", "specialties", "available_days", "available_shift_types", "languages")
# Never used as model inputs: they encode or derive from the label.
LEAKY = ("latent_suitability_score", "simulated_outcome", "relevance_grade")


def file_hashes(data_dir: Path) -> dict:
    return {f: hashlib.sha256((data_dir / f).read_bytes()).hexdigest() for f in FILES}


def load_tables(data_dir: Path):
    cg, req, pairs = (pd.read_csv(data_dir / f, keep_default_na=False) for f in FILES)
    for df in (cg, req):
        for col in LIST_COLS:
            if col in df:
                df[col] = df[col].map(lambda s: [x for x in s.split(";") if x])
    return cg, req, pairs


def validate(cg, req, pairs) -> None:
    assert cg.caregiver_id.is_unique and req.request_id.is_unique
    assert not pairs.duplicated(["request_id", "caregiver_id"]).any()
    assert pairs.request_id.isin(req.request_id).all() and pairs.caregiver_id.isin(cg.caregiver_id).all()
    assert pairs.groupby("request_id").split.nunique().max() == 1, "a request spans two splits"
    assert pairs.relevance_grade.between(0, 3).all()


def build_table(data_dir: Path, distance: str = "dataset") -> pd.DataFrame:
    """One row per pair. distance='dataset' uses the CSV proxy (labels were made from it);
    distance='serving' recomputes it exactly as the live service does."""
    cg, req, pairs = load_tables(data_dir)
    validate(cg, req, pairs)
    cgs = cg.set_index("caregiver_id").to_dict("index")
    reqs = req.set_index("request_id").to_dict("index")
    train_ids = pairs[pairs.split == "train"]
    medians = {
        "rating": float(cg.set_index("caregiver_id").loc[train_ids.caregiver_id.unique(), "rating"].median()),
        "fee_ratio": float(train_ids.fee_ratio.median()),
    }
    rows = [
        pair_features(reqs[p.request_id], cgs[p.caregiver_id], medians,
                      p.distance_km_proxy if distance == "dataset" else None)
        for p in pairs.itertuples()
    ]
    out = pd.concat([pairs[["request_id", "caregiver_id", "split", "relevance_grade"]],
                     pd.DataFrame(rows)[FEATURES]], axis=1)
    out["eligible"] = pairs.hard_filter_eligible
    for col in ("past_case_similarity", "latent_suitability_score"):
        out[col] = pairs[col]
    out["max_distance_km"] = pairs.request_id.map(req.set_index("request_id").max_distance_km)
    out["past_case_count"] = pairs.caregiver_id.map(cg.set_index("caregiver_id").past_case_count)
    out.attrs["medians"] = medians
    return out.sort_values(["request_id", "caregiver_id"], kind="stable").reset_index(drop=True)
