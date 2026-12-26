# Caregiver Matching: Evaluation Report (matching-ranker-v1.0.0)

**All data is synthetic (dataset v1.0.0). These numbers show the pipeline works; they say nothing about real caregivers.**

## Setup
- 1,000 requests, 10 sampled caregivers each. Split by request: 700 train / 150 validation / 150 test.
- Relevance grade 0-3. NDCG uses gain 2^grade-1. P@k counts grade >= 2 as relevant.
- NDCG is defined for 145 test requests (those with any grade >= 1), precision for 93 (any grade >= 2).
- Model: xgb_ndcg (`rank:ndcg`), 240 trees, monotonic constraints, selected by 5-fold cross-validation on train+validation and refitted on both.

## Test set, all 10 candidates
| Scorer | NDCG@1 | NDCG@3 | NDCG@5 | P@1 | P@3 | P@5 |
|---|---:|---:|---:|---:|---:|---:|
| **XGBoost ranker (shipped)** | 0.904 | 0.906 | 0.934 | 0.871 | 0.502 | 0.336 |
| Platform rule (current back-end fallback) | 0.912 | 0.915 | 0.940 | 0.882 | 0.498 | 0.336 |
| Equal-weight rule (independent) | 0.557 | 0.607 | 0.682 | 0.570 | 0.398 | 0.301 |
| LightGBM pointwise regression (reference) | 0.897 | 0.911 | 0.934 | 0.871 | 0.505 | 0.336 |
| Ceiling: label formula without noise | 0.929 | 0.920 | 0.946 | 0.892 | 0.502 | 0.336 |
| Random order | 0.253 | 0.327 | 0.407 | 0.172 | 0.174 | 0.171 |

P@3 and P@5 are capped low because most requests have only one or two relevant caregivers.

NDCG@5, shipped model minus:
- platform rule: -0.006 (95% CI -0.016 to +0.002)
- equal-weight rule: +0.252 (95% CI +0.206 to +0.299)
- ceiling: -0.012 (95% CI -0.025 to -0.000)

## Test set, eligible candidates only (45 requests with 2 or more)
| Scorer | NDCG@1 | NDCG@3 | NDCG@5 | P@1 | P@3 | P@5 |
|---|---:|---:|---:|---:|---:|---:|
| **XGBoost ranker (shipped)** | 0.951 | 0.977 | 0.982 | 0.950 | 0.575 | 0.557 |
| Platform rule (current back-end fallback) | 0.951 | 0.974 | 0.981 | 0.950 | 0.575 | 0.557 |
| Equal-weight rule (independent) | 0.833 | 0.893 | 0.924 | 0.800 | 0.575 | 0.557 |
| LightGBM pointwise regression (reference) | 0.951 | 0.976 | 0.982 | 0.950 | 0.575 | 0.557 |
| Ceiling: label formula without noise | 0.951 | 0.974 | 0.981 | 0.950 | 0.575 | 0.557 |

This is closest to production but the sample is small, so differences between the top rows are not meaningful.

## Other checks
- 5-fold CV NDCG@5 (all 1,000 requests): model 0.913 +/- 0.004, platform rule 0.919, equal-weight 0.653, ceiling 0.919.
- Distance recomputed the way the live service does it: test NDCG@5 0.934.
- Adding `past_case_similarity` did not help in CV (0.8977 vs 0.8989), so it is left out.
- Candidates compared in CV (mean of NDCG@3 and @5): lgb_lambdarank 0.8969, xgb_ndcg 0.8989, lgb_pointwise 0.8936.
- The test split was evaluated more than once during development (three configurations). Selection was made on train/validation, but treat the test figures as slightly optimistic.

## What drives the ranking (mean |SHAP|, test)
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

## How to read the result
- The model beats an independent rule clearly and is statistically level with the platform rule.
- It cannot meaningfully beat the platform rule here: that rule uses nearly the same weights as the formula that generated the labels. This is the circular-evaluation risk the project report describes (section 6.1).
- The evidence that would settle it is an independent expert-labelled subset (below) and, later, real booking feedback.

## Dataset problems to raise with the team
1. **Fee units do not line up.** The median caregiver `hourly_fee_egp` is 245, the median request budget per hour is 67, and 99.8% of pairs have `fee_ratio` > 1. The fee dataset's median is about 87 EGP per hour. Fee therefore weighs heavily: among requests with 2+ eligible caregivers, the label formula's first choice is the cheapest one 67% of the time, and removing the fee term changes it 38% of the time.
2. **Too few eligible candidates.** Candidates were sampled at random: 428 of 1,000 requests have no eligible caregiver among their 10, and labels ignore eligibility. A next dataset version should sample mostly eligible candidates.
3. **`past_case_similarity` is simulated** from coverage and overlap plus noise. There is no past-case text, so the embedding similarity in the report is not implemented.
4. **`distance_km_proxy` is not geography.** It comes from the order of the area list.

## Expert-labelled subset (not done yet)
`data/expert_labelling_sheet.csv` holds 77 eligible pairs from 30 test requests, without model scores or synthetic grades. A nurse or experienced caregiver fills `expert_grade_0_to_3`, then:

    python scripts/expert_labels.py score data/expert_labelling_sheet.csv

## Limitations
- Synthetic data only; no fairness or real-world validity claim.
- Availability is by weekday and shift type, not calendar dates or existing bookings.
- No automatic retraining from `MatchFeedback` yet.
