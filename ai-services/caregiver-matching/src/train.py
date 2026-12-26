"""Train, select, evaluate and save the ranker.   Run:  python src/train.py"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
import xgboost as xgb
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

import baselines
from data import build_table, file_hashes
from features import FEATURE_SCHEMA_VERSION, FEATURE_SPEC, FEATURES, MONOTONE
from metrics import per_request, summarise

ROOT = Path(__file__).resolve().parents[1]
VERSION = "matching-ranker-v1.0.0"
SEED = 20261225
N_TRIALS = 30


def groups(df):
    return df.groupby("request_id", sort=True).size().to_numpy()


def fit(kind, params, rounds, tr, va=None, feats=FEATURES, signs=MONOTONE):
    """kind: lgb_lambdarank | xgb_ndcg | lgb_pointwise. Returns (predict_fn, booster, rounds)."""
    if kind == "xgb_ndcg":
        dtr = xgb.DMatrix(tr[feats], label=tr.relevance_grade, group=groups(tr))
        p = dict(objective="rank:ndcg", eval_metric="ndcg@5", seed=SEED, nthread=1,
                 monotone_constraints="(" + ",".join(map(str, signs)) + ")", **params)
        extra = {}
        if va is not None:
            extra = dict(evals=[(xgb.DMatrix(va[feats], label=va.relevance_grade, group=groups(va)), "va")],
                         early_stopping_rounds=50, verbose_eval=False)
        m = xgb.train(p, dtr, num_boost_round=rounds, **extra)
        n = m.best_iteration + 1 if va is not None else rounds
        m = m[:n]
        return lambda d: m.predict(xgb.DMatrix(d[feats])), m, n
    rank = kind == "lgb_lambdarank"
    p = dict(objective="lambdarank" if rank else "regression", metric="ndcg" if rank else "l2",
             eval_at=[5], seed=SEED, deterministic=True, force_row_wise=True, num_threads=1,
             verbosity=-1, monotone_constraints=list(signs), monotone_constraints_method="advanced", **params)
    dtr = lgb.Dataset(tr[feats], tr.relevance_grade, group=groups(tr) if rank else None, free_raw_data=False)
    extra = {}
    if va is not None:
        dva = lgb.Dataset(va[feats], va.relevance_grade, group=groups(va) if rank else None, reference=dtr)
        extra = dict(valid_sets=[dva], callbacks=[lgb.early_stopping(50, verbose=False)])
    m = lgb.train(p, dtr, num_boost_round=rounds, **extra)
    n = m.best_iteration or rounds
    return lambda d: m.predict(d[feats], num_iteration=n), m, n


def sample_params(kind, rng):
    lr = float(rng.choice([0.01, 0.02, 0.05, 0.1]))
    if kind == "xgb_ndcg":
        return dict(eta=lr, max_depth=int(rng.integers(2, 6)), min_child_weight=float(rng.choice([1, 5, 10])),
                    subsample=float(rng.choice([0.7, 0.85, 1.0])), colsample_bytree=float(rng.choice([0.7, 1.0])),
                    reg_lambda=float(rng.choice([0.5, 1, 5])))
    return dict(learning_rate=lr, num_leaves=int(rng.choice([7, 15, 31])), min_data_in_leaf=int(rng.choice([10, 20, 50, 100])),
                feature_fraction=float(rng.choice([0.7, 0.85, 1.0])), lambda_l2=float(rng.choice([0, 1, 5])),
                **({"lambdarank_truncation_level": int(rng.choice([5, 10]))} if kind == "lgb_lambdarank" else {}))


def select_score(df, pred):
    m = summarise(df, pred)
    return (m["ndcg@3"] + m["ndcg@5"]) / 2


def search(kind, tr, va, **kw):
    rng = np.random.default_rng(SEED)
    best = None
    for _ in range(N_TRIALS):
        params = sample_params(kind, rng)
        pred, booster, n = fit(kind, params, 1000, tr, va, **kw)
        score = select_score(va, pred(va))
        if best is None or score > best["val"]:
            best = dict(kind=kind, val=score, params=params, rounds=n, pred=pred, booster=booster)
    return best


def bootstrap_diff(df, a, b, metric="ndcg@5", n=5000):
    d = per_request(df, a)[metric] - per_request(df, b)[metric]
    d = d[~np.isnan(d)]
    means = np.random.default_rng(SEED).choice(d, (n, len(d))).mean(axis=1)
    return {"diff": round(float(d.mean()), 4), "ci95": [round(float(x), 4) for x in np.percentile(means, [2.5, 97.5])]}


def main(data_dir: Path, out_root: Path):
    t = build_table(data_dir)
    tr, va, te = (t[t.split == s].reset_index(drop=True) for s in ("train", "validation", "test"))

    dev = t[t.split != "test"].reset_index(drop=True)
    folds = list(GroupKFold(5).split(dev, groups=dev.request_id))

    def cross_validate(kind, params, rounds, feats=FEATURES, signs=MONOTONE):
        """Out-of-fold predictions on train+validation. The test split is never touched here."""
        oof = np.zeros(len(dev))
        for i, j in folds:
            f, _, _ = fit(kind, params, rounds, dev.iloc[i].reset_index(drop=True), feats=feats, signs=signs)
            oof[j] = f(dev.iloc[j])
        score = np.mean([select_score(dev.iloc[j].reset_index(drop=True), oof[j]) for _, j in folds])
        return float(score), oof

    found = {k: search(k, tr, va) for k in ("lgb_lambdarank", "xgb_ndcg", "lgb_pointwise")}
    candidates = [(k, v["params"], v["rounds"]) for k, v in found.items()]
    scored = []
    for kind, params, rounds in candidates:
        score, oof = cross_validate(kind, params, rounds)
        scored.append(dict(kind=kind, params=params, rounds=rounds, cv=score, oof=oof))
    top = {k: max((c for c in scored if c["kind"] == k), key=lambda c: c["cv"]) for k in found}
    # The shipped model must be a learning-to-rank model; pointwise is a reference only.
    best = max((top["lgb_lambdarank"], top["xgb_ndcg"]), key=lambda c: c["cv"])
    print("cv:", {k: round(v["cv"], 4) for k, v in top.items()}, "-> selected", best["kind"])

    abl, _ = cross_validate(best["kind"], best["params"], best["rounds"],
                            feats=FEATURES + ["past_case_similarity"], signs=MONOTONE + [1])

    # Final fit on train+validation with the selected settings.
    best["pred"], best["booster"], _ = fit(best["kind"], best["params"], best["rounds"], dev)
    point_pred, _, _ = fit("lgb_pointwise", top["lgb_pointwise"]["params"], top["lgb_pointwise"]["rounds"], dev)

    pred = best["pred"](te)
    scorers = {"model": pred, "platform_rule": baselines.platform_rule(te),
               "equal_weight_rule": baselines.equal_weight(te), "label_oracle_ceiling": baselines.label_oracle(te),
               "pointwise_reference": point_pred(te)}
    rand = [summarise(te, np.random.default_rng(i).random(len(te))) for i in range(50)]
    test_all = {"random": {k: round(float(np.mean([r[k] for r in rand])), 4) for k in rand[0]},
                **{n: summarise(te, s) for n, s in scorers.items()}}

    mask = te.eligible == 1
    el = te[mask].reset_index(drop=True)
    multi = el.groupby("request_id").caregiver_id.transform("size") >= 2
    el2 = el[multi].reset_index(drop=True)
    test_eligible = {n: summarise(el2, np.asarray(s)[mask.to_numpy()][multi.to_numpy()]) for n, s in scorers.items()}

    serving = build_table(data_dir, distance="serving")
    serving = serving[serving.split == "test"].reset_index(drop=True)

    # 5-fold cross-validation by request with the selected settings (tighter than one test split)
    cv = {"model": [], "platform_rule": [], "equal_weight_rule": [], "label_oracle_ceiling": []}
    for i, j in GroupKFold(5).split(t, groups=t.request_id):
        a, b = t.iloc[i].reset_index(drop=True), t.iloc[j].reset_index(drop=True)
        p, _, _ = fit(best["kind"], best["params"], best["rounds"], a)
        for name, s in (("model", p(b)), ("platform_rule", baselines.platform_rule(b)),
                        ("equal_weight_rule", baselines.equal_weight(b)), ("label_oracle_ceiling", baselines.label_oracle(b))):
            cv[name].append(summarise(b, s)["ndcg@5"])

    # Score in [0, 1] = expected relevance grade / 3, from one logistic curve per grade threshold.
    # Strictly increasing in the raw score, so the order is unchanged.
    curves = []
    for grade in (1, 2, 3):
        cal = LogisticRegression(C=1e6, max_iter=1000).fit(best["oof"].reshape(-1, 1), dev.relevance_grade >= grade)
        curves.append([float(cal.coef_[0, 0]), float(cal.intercept_[0])])
    assert all(a > 0 for a, _ in curves)

    out = out_root / VERSION
    out.mkdir(parents=True, exist_ok=True)
    model_file = "model.json" if best["kind"] == "xgb_ndcg" else "model.txt"
    best["booster"].save_model(str(out / model_file))

    contrib = (best["booster"].predict(xgb.DMatrix(te[FEATURES]), pred_contribs=True) if best["kind"] == "xgb_ndcg"
               else best["booster"].predict(te[FEATURES], pred_contrib=True, num_iteration=best["rounds"]))
    importance = dict(sorted(zip(FEATURES, np.round(np.abs(contrib[:, :-1]).mean(0), 4).tolist()), key=lambda x: -x[1]))

    meta = {
        "name": "caregiver-matching", "version": VERSION, "created": date.today().isoformat(),
        "algorithm": best["kind"], "params": best["params"], "rounds": best["rounds"], "seed": SEED, "fitted_on": "train+validation",
        "model_file": model_file, "model_sha256": hashlib.sha256((out / model_file).read_bytes()).hexdigest(),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "features": [dict(zip(("name", "type", "monotonic", "min", "max", "description"), f)) for f in FEATURE_SPEC],
        "imputation_medians": t.attrs["medians"], "score_calibration": {"meaning": "expected relevance grade / 3", "curves_a_b": curves},
        "training_data": {"version": "1.0.0", "synthetic": True, "sha256": file_hashes(data_dir),
                          "requests": {s: int(t[t.split == s].request_id.nunique()) for s in ("train", "validation", "test")}},
        "runtime": {"python": platform.python_version(), "lightgbm": lgb.__version__, "xgboost": xgb.__version__, "numpy": np.__version__},
        "evaluation": {
            "relevance": "NDCG gain 2^grade-1; precision counts grade >= 2",
            "selection_cv_train_val": {k: round(v["cv"], 4) for k, v in top.items()},
            "ablation_with_past_case_similarity_cv": round(abl, 4),
            "test_all_candidates": test_all,
            "test_requests_scored_ndcg": int(np.sum(~np.isnan(per_request(te, pred)["ndcg@5"]))),
            "test_requests_scored_precision": int(np.sum(~np.isnan(per_request(te, pred)["precision@5"]))),
            "test_eligible_only": test_eligible,
            "test_eligible_only_requests": int(el2.request_id.nunique()),
            "test_serving_distance": {"model": summarise(serving, best["pred"](serving))},
            "test_ndcg5_model_minus": {n: bootstrap_diff(te, pred, scorers[n]) for n in ("platform_rule", "equal_weight_rule", "label_oracle_ceiling")},
            "cv5_ndcg@5": {k: {"mean": round(float(np.mean(v)), 4), "std": round(float(np.std(v)), 4)} for k, v in cv.items()},
            "mean_abs_shap_test": importance,
        },
    }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta["evaluation"], indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT.parents[1] / "datasets" / "matching")
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts")
    args = ap.parse_args()
    main(args.data, args.out)
