# Kinly: Caregiver Matching and Ranking Explained

In order: **Data → Rules → Models → SHAP**.

## 1) Data

Only the **three matching files** from the `Datasets` branch were used:

| File | Contents | Used for |
|---|---|---|
| `caregivers.csv` | 300 caregivers: area, skills, days, fee, rating | Candidate information |
| `care_requests.csv` | 1,000 requests: required skills, days, budget | Request information |
| `matching_pairs.csv` | 10,000 rows (10 candidates per request) | Label, distance and data split |

**The label the model learns from** is `relevance_grade`, from 0 (not suitable) to 3 (very suitable). Counts for grades 0 to 3: 6,689 / 2,435 / 767 / 109.

**Steps:**

1. **Check:** no duplicates, and every ID matches a record.
2. **Join:** each row = one request + one caregiver.
3. **Compute 10 features** from the raw data (distance comes from the pairs file):

| Feature | Meaning |
|---|---|
| `specialty_coverage` | Share of required skills the caregiver has |
| `availability_overlap` | Share of requested days the caregiver is available |
| `shift_match` | Can work the shift? |
| `distance_km` | Approximate distance |
| `distance_ratio` | Distance ÷ maximum distance |
| `fee_ratio` | Hourly fee ÷ hourly budget |
| `experience_years` | Years of experience |
| `rating` | Rating |
| `response_rate` | Response rate |
| `language_fit` | Speaks the patient's language? |

4. **Split by request:** 700 train, 150 validation, 150 test. All candidates of one request stay in the same group.

**Columns kept away from the model:** `latent_suitability_score` and `simulated_outcome`, because they reveal the answer (this is called **data leakage**). `past_case_similarity` was also left out: it is artificially generated, and adding it did not improve the result.

## 2) Rule-based ranking

A formula whose weights are set by hand, with no learning. It serves as a **baseline**: a model that cannot compete with it is not worth using.

### A. The back-end rule

Written by the platform team. A copy of it is used for comparison and as the fallback:

| Factor | Weight |
|---|---:|
| Skills | 30% |
| Days | 18% |
| Shift | 13% |
| Distance | 12% |
| Experience | 10% |
| Rating and response rate | 7% |
| Language | 5% |
| Past cases | 5% |
| **Penalty** if the fee is above budget | 10% × the excess |

### B. The equal-weight rule

The average of 9 factors with the same weight, with no knowledge of how the data was generated. This is the **fair comparison**.

### Real example (request MR00485)

The request: 3 skills, Saturday, a 12-hour night shift, budget 856 EGP (**71.3 per hour**).

Candidate CG0072: has 2 of the 3 skills, is available, charges 259 per hour, has 20 years of experience and a 4.81 rating.

`0.200 + 0.180 + 0.130 + 0.079 + 0.100 + 0.062 + 0.050 + 0.041 = 0.842`

Fee penalty: `259 ÷ 71.3 = 3.63`, so `0.10 × 2.63 = 0.263`

**Result: 0.842 − 0.263 = 0.579**

## 3) Models

### First: hard filters

Before any ranking, a caregiver is removed if they are not verified, are too far, are available on none of the requested days, or cannot work the shift.

### The three models compared

| Model | How it learns | CV score |
|---|---|---:|
| LightGBM Regression | Predicts each candidate's grade on its own | 0.894 |
| LightGBM LambdaRank | Compares candidates of the same request | 0.897 |
| **XGBoost `rank:ndcg`** | Compares them and focuses on mistakes that affect NDCG | **0.899** |

### How XGBoost `rank:ndcg` works

- **Boosting:** small decision trees built one after another, each correcting the errors of the earlier ones.
- **Ranking:** it looks at pairs within one request and corrects the order when the less suitable candidate is higher. Mistakes near the top cost more.
- **Settings:** 240 trees, depth 3, learning rate 0.1.
- **Monotonic constraints:** more skill coverage can never lower the score, and a higher fee can never raise it.

### How it was selected

1. 30 settings were tried for each model on the validation set.
2. The best ones were compared with **5-fold cross-validation** on the 850 train + validation requests: split into 5 parts, train on 4 and test on the fifth, 5 times.
3. Criterion: the average of NDCG@3 and NDCG@5.
4. The winner was trained on all 850 and measured on the test set.

The differences between the three are **very small**. XGBoost was chosen because it scored highest among the ranking models, and the project report asks for ranking.

### NDCG by example

For MR00485 the model ordered the grades `3, 2, 1`, which is the ideal order, so NDCG = 1. An order of `2, 3, 1` would give **0.84**.

**Precision@1:** is the first caregiver in the list really suitable (grade 2 or 3)?

### Model against the rules

| Candidate | True grade | Model | Back-end rule |
|---|---:|---:|---:|
| CG0072 | 3 | 0.703 | 0.579 |
| CG0006 | 2 | 0.425 | 0.441 |
| CG0217 | 1 | 0.347 | 0.397 |

On the whole test set:

| Ranker | NDCG@5 | P@1 |
|---|---:|---:|
| Model | 0.934 | 0.871 |
| Back-end rule | 0.940 | 0.882 |
| Equal weights | 0.682 | 0.570 |
| Best possible | 0.946 | 0.892 |

**Why is the back-end rule slightly higher?** Its weights are almost the same as the formula that generated the grades (plus some randomness). The difference is not statistically significant.

## 4) SHAP

**Purpose:** the model is 240 trees, so nobody can see directly why it recommended someone. SHAP shows **how much each feature raised or lowered the score**.

**Equation:** `raw model score = fixed starting value + sum of feature contributions`

**CG0072:**

| Feature | Contribution |
|---|---:|
| Starting value | +0.116 |
| Skills | **+1.365** |
| Distance (both features together) | +0.931 |
| Days | +0.653 |
| Experience | +0.337 |
| Rating | +0.186 |
| Shift, language and response | +0.134 |
| Fee | **−0.312** |
| **Total** | **3.41** |

The 3.41 is then converted to 0.703 on a 0 to 1 scale.

**CG0217** has none of the required skills, so its skills contribution is **−1.584**, which is why it ranked last.

**From SHAP to a sentence:**

1. Take only the **positive** contributions.
2. Sort them from largest to smallest.
3. Check that each sentence is true (for example, "within your budget" is never said if the fee is higher).
4. Return up to 3 reasons.

Output: *"Covers 2 of 3 required skills"*, *"About 7 km from the patient's area (estimate)"* and *"Available on 1 of 1 requested days"*.

## What drives the ranking (SHAP)
| Feature | Mean abs. SHAP |
|---|---:|
| `fee_ratio` | 1.280 |
| `specialty_coverage` | 1.268 |
| `availability_overlap` | 0.768 |
| `shift_match` | 0.247 |
| `experience_years` | 0.218 |
| `distance_ratio` | 0.184 |
| `distance_km` | 0.137 |
| `rating` | 0.132 |
| `language_fit` | 0.049 |
| `response_rate` | 0.028 |

**Note:** SHAP explains **how the model reasoned**, not what is correct in real life.

- **What is the biggest limitation?** The data is synthetic.
