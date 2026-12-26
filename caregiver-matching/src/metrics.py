"""NDCG@k (gain 2^grade - 1, as LightGBM) and precision@k, averaged per request."""
from __future__ import annotations

import numpy as np


def _dcg(g):
    return float(np.sum((2.0 ** g - 1) / np.log2(np.arange(2, len(g) + 2))))


def per_request(df, scores, ks=(1, 3, 5), relevant_grade=2):
    """Requests with no relevant candidate are undefined and skipped (counted by the caller)."""
    out = {f"{m}@{k}": [] for m in ("ndcg", "precision") for k in ks}
    s = np.asarray(scores, dtype=float)
    for idx in df.groupby("request_id", sort=True).indices.values():
        g = df.relevance_grade.to_numpy()[idx]
        # ties are broken pessimistically so a constant scorer gets no free credit
        order = np.lexsort((g, -s[idx]))
        ranked, ideal = g[order], np.sort(g)[::-1]
        for k in ks:
            out[f"ndcg@{k}"].append(_dcg(ranked[:k]) / _dcg(ideal[:k]) if ideal[0] > 0 else np.nan)
            out[f"precision@{k}"].append(
                float(np.mean(ranked[:k] >= relevant_grade)) if ideal[0] >= relevant_grade else np.nan)
    return {m: np.array(v) for m, v in out.items()}


def summarise(df, scores, **kw):
    return {m: round(float(np.nanmean(v)), 4) for m, v in per_request(df, scores, **kw).items()}
