# Kinly Synthetic Dataset (MVP)

Version: 1.0.0  
Generated: 2026-12-18  
Seed: 20261218  
Scope: Synthetic-only data for the Kinly ML Graduation Project.

## Important
Every row in this package is synthetic. Names and IDs are fabricated; medication labels are generic placeholders. No real patient, caregiver, booking, price quote, or medical record is represented. Do not present model metrics from this data as evidence of real-world clinical or commercial performance.

## Folder map
- `matching/`: caregiver profiles, care requests, request-caregiver candidate pairs.
- `handoff/`: care-file profiles, visit notes in Egyptian Arabic/English, medication records, synthetic evaluation references.
- `fee_recommendation/`: fee-request feature/target table, area-level baseline snapshots, synthetic offer history.
- `metadata/`: this data card, schema dictionary, generation manifest and QA report.
- `scripts/generate_dataset.py`: deterministic generator.
- `scripts/validate_dataset.py`: integrity checks.

## Dataset sizes
| Feature | File | Rows |
|---|---|---:|
| Matching | caregivers.csv | 300 |
| Matching | care_requests.csv | 1,000 |
| Matching | matching_pairs.csv | 10,000 |
| Handoff | care_files.csv | 250 |
| Handoff | visit_notes.csv | 2,500 |
| Handoff | medication_records.csv | 750 |
| Handoff | handoff_evaluations.csv | 250 |
| Fee | fee_requests.csv | 5,000 |
| Fee | area_pricing.csv | 100 |
| Fee | caregiver_pricing_history.csv | 1,000 |

## Methodology
- Matching candidates are sampled 10 per request. Relevance grades are generated from a documented latent-suitability function using specialty coverage, distance proxy, availability, shift fit, fee ratio, experience, rating, response rate, language fit and past-case similarity, with added noise. Simulated outcomes are not observed user behaviour.
- `distance_km_proxy` is a synthetic proxy derived from area ordering and governorate, not a real geographic calculation.
- Handoff notes are templated synthetic observations in Arabic or English. They are linked to care files and carry note IDs. They are not clinical advice and do not assert medication administration unless recorded (the dataset uses `not_recorded`).
- Handoff rubric values are synthetic target placeholders and are marked `synthetic_unreviewed`. They are not nurse/expert annotations. The report's recommended domain review is still required.
- Fee labels are produced by a transparent synthetic pricing function. They are not market quotes. The area baseline table is synthetic and must be calibrated using ethically collected public information and interviews before any market claim.

## Splits and leakage control
- Matching: split is assigned at request level (700 train / 150 validation / 150 test). All candidate pairs for one request share a split.
- Handoff: evaluation examples split by care file (175 train / 37 validation / 38 test). Notes and medication rows remain attached by care_file_id; do not randomly split individual notes.
- Fee: 3,500 train / 750 validation / 750 test rows.
- Fit encoders, normalizers, imputers and feature transformations on training data only.

## Suggested use
- Matching: hard-filter on verified status, requested dates/availability and maximum distance before ranking. Compare LightGBM LambdaRank or XGBoost rank:ndcg against a transparent weighted baseline. Evaluate NDCG@k and precision@k. Use `relevance_grade` as synthetic relevance label; report an independently reviewed subset separately.
- Handoff: retrieve care-file details, active medication records and a configurable window of recent notes. Redact direct identifiers before any external LLM call. Validate all cited note IDs; missing facts must be rendered as `not recorded`. Evaluate completeness, faithfulness, clarity, usefulness, hallucinations and valid-source-reference rate. Keep human handover notice.
- Fee: predict low/median/high quantiles; compare MAE against median-by-area baseline and report interval coverage. `target_fee_egp` is a synthetic point target; `target_low_egp`, `target_median_egp`, `target_high_egp` are generated interval targets.

## Limitations
The dataset demonstrates pipeline behaviour under documented assumptions. It does not establish external validity, fairness, clinical safety, real-world pricing accuracy, or model readiness for deployment. Obtain domain review and ethical price calibration before final evaluation.
