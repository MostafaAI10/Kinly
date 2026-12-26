#!/usr/bin/env python3
from pathlib import Path
import pandas as pd, json
ROOT=Path(__file__).resolve().parents[1]
def load(rel): return pd.read_csv(ROOT/rel)
cg=load("matching/caregivers.csv"); rq=load("matching/care_requests.csv"); mp=load("matching/matching_pairs.csv")
cf=load("handoff/care_files.csv"); vn=load("handoff/visit_notes.csv"); med=load("handoff/medication_records.csv"); he=load("handoff/handoff_evaluations.csv")
fee=load("fee_recommendation/fee_requests.csv"); ap=load("fee_recommendation/area_pricing.csv"); ph=load("fee_recommendation/caregiver_pricing_history.csv")
checks={
 "matching_request_fk":bool(mp.request_id.isin(rq.request_id).all()),
 "matching_caregiver_fk":bool(mp.caregiver_id.isin(cg.caregiver_id).all()),
 "matching_exactly_10_candidates_per_request":bool((mp.groupby("request_id").size()==10).all()),
 "handoff_note_care_file_fk":bool(vn.care_file_id.isin(cf.care_file_id).all()),
 "medication_care_file_fk":bool(med.care_file_id.isin(cf.care_file_id).all()),
 "handoff_eval_care_file_fk":bool(he.care_file_id.isin(cf.care_file_id).all()),
 "fee_interval_order":bool(((fee.target_low_egp<=fee.target_median_egp)&(fee.target_median_egp<=fee.target_high_egp)).all()),
 "all_split_labels_valid":bool(set(fee.split)<= {"train","validation","test"})
}
print(json.dumps(checks,indent=2))
if not all(checks.values()): raise SystemExit("Validation failed")
print("PASS: dataset integrity checks")
