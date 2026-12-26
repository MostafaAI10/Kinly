"""Transparent rule-based scorers used for comparison and as the service fallback."""
from __future__ import annotations

import numpy as np


def equal_weight(df):
    """Independent rule: every signal counts the same. No knowledge of how labels were made."""
    return (df.specialty_coverage + df.availability_overlap + df.shift_match + df.language_fit
            + (1 - df.distance_ratio).clip(0) + (1 / df.fee_ratio).clip(0, 1)
            + (df.experience_years / 15).clip(0, 1) + ((df.rating - 2.5) / 2.5).clip(0, 1)
            + df.response_rate).to_numpy() / 9


def platform_rule(df):
    """Replica of the back end's built-in baseline (ml_matching_service.py on feature/app).

    Its weights are almost identical to the synthetic label formula, so on this data it is
    close to an oracle rather than an independent baseline.
    """
    past = np.round(0.55 * df.specialty_coverage + 0.45 * (df.past_case_count / 40).clip(upper=1), 3)
    s = (0.30 * df.specialty_coverage + 0.18 * df.availability_overlap + 0.13 * df.shift_match
         + 0.12 * (1 - df.distance_ratio).clip(0) + 0.10 * (df.experience_years / 15).clip(upper=1)
         + 0.07 * (0.65 * ((df.rating - 2.5) / 2.5).clip(0, 1) + 0.35 * df.response_rate)
         + 0.05 * df.language_fit + 0.05 * past - 0.10 * (df.fee_ratio - 1).clip(0))
    return np.clip(s.to_numpy(), 0, 1)


def label_oracle(df):
    """The generator's formula WITHOUT its noise: the best any model can do on these labels."""
    return (0.30 * df.specialty_coverage + 0.18 * df.availability_overlap + 0.13 * df.shift_match
            + 0.12 * (1 - df.distance_km / df.max_distance_km).clip(0)
            + 0.10 * (df.experience_years / 15).clip(upper=1) + 0.07 * (df.rating - 2.5) / 2.5
            + 0.05 * df.language_fit + 0.05 * df.past_case_similarity
            - 0.10 * (df.fee_ratio - 1).clip(0)).to_numpy()
