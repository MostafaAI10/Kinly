"""Independent expert labelling (avoids judging the model only against synthetic labels).

  python scripts/expert_labels.py make      -> blind sheet for a nurse / caregiver to fill in
  python scripts/expert_labels.py score FILE -> NDCG / precision of model and rules on those labels
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import baselines  # noqa: E402
from data import build_table, load_tables  # noqa: E402
from metrics import summarise  # noqa: E402
from predictor import Ranker  # noqa: E402

SHEET = ROOT / "data" / "expert_labelling_sheet.csv"


def make(n=30, seed=7):
    table = build_table(ROOT / "data")
    cg, req, _ = load_tables(ROOT / "data")
    test = table[table.split == "test"]
    size = test[test.eligible == 1].groupby("request_id").size()
    pool = sorted(size[size >= 2].index)
    ids = np.random.default_rng(seed).choice(pool, min(n, len(pool)), replace=False)
    rows = test[test.request_id.isin(ids) & (test.eligible == 1)][["request_id", "caregiver_id"]]
    rows = rows.merge(req.drop(columns=["split", "care_file_id", "request_status"]), on="request_id")
    rows = rows.merge(cg.drop(columns=["display_name", "verification_status"]), on="caregiver_id", suffixes=("_patient", "_caregiver"))
    for col in rows.columns:
        rows[col] = rows[col].map(lambda v: ";".join(v) if isinstance(v, list) else v)
    rows["expert_grade_0_to_3"] = ""
    rows.sample(frac=1, random_state=seed).sort_values("request_id", kind="stable").to_csv(SHEET, index=False)
    print(f"{len(rows)} pairs from {len(ids)} test requests -> {SHEET}")


def score(path):
    labels = pd.read_csv(path)[["request_id", "caregiver_id", "expert_grade_0_to_3"]].dropna()
    t = build_table(ROOT / "data").drop(columns="relevance_grade")
    t = t.merge(labels.rename(columns={"expert_grade_0_to_3": "relevance_grade"}), on=["request_id", "caregiver_id"])
    if t.empty or not t.relevance_grade.isin([0, 1, 2, 3]).all():
        raise SystemExit("fill expert_grade_0_to_3 with 0, 1, 2 or 3")
    ranker = Ranker(ROOT / "artifacts" / "matching-ranker-v1.0.0")
    import xgboost as xgb
    from features import FEATURES
    preds = {"model": ranker.booster.predict(xgb.DMatrix(t[FEATURES])),
             "platform_rule": baselines.platform_rule(t), "equal_weight_rule": baselines.equal_weight(t)}
    print(f"{t.request_id.nunique()} requests, {len(t)} labelled pairs")
    for name, p in preds.items():
        print(name, summarise(t, p))


if __name__ == "__main__":
    if sys.argv[1:2] == ["make"]:
        make()
    elif sys.argv[1:2] == ["score"] and len(sys.argv) == 3:
        score(sys.argv[2])
    else:
        raise SystemExit(__doc__)
