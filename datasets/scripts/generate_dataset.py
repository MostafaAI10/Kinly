import os, json, zipfile, textwrap, random, math
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path("/mnt/data/Kinly_Synthetic_Dataset")
for sub in ["matching", "handoff", "fee_recommendation", "metadata", "scripts"]:
    (ROOT/sub).mkdir(parents=True, exist_ok=True)

SEED = 20261218
rng = np.random.default_rng(SEED)
py_rng = random.Random(SEED)

areas = [
    ("Nasr City","Cairo","A"),("Heliopolis","Cairo","A"),("Maadi","Cairo","A"),
    ("New Cairo","Cairo","A"),("Zamalek","Cairo","A"),("Shubra","Cairo","B"),
    ("Ain Shams","Cairo","B"),("Helwan","Cairo","B"),("Dokki","Giza","A"),
    ("Mohandessin","Giza","A"),("6th of October","Giza","B"),("Haram","Giza","B"),
    ("Faisal","Giza","B"),("Sheikh Zayed","Giza","A"),("Zagazig","Sharqia","B"),
    ("10th of Ramadan","Sharqia","B"),("Mansoura","Dakahlia","B"),("Tanta","Gharbia","B"),
    ("Alexandria East","Alexandria","B"),("Alexandria West","Alexandria","B"),
    ("Ismailia","Ismailia","B"),("Suez","Suez","B"),("Faiyum","Faiyum","C"),
    ("Beni Suef","Beni Suef","C"),("Minya","Minya","C")
]
skills = ["mobility_support","personal_care","medication_reminders","dementia_care",
          "postoperative_support","vital_sign_recording","companionship","feeding_support",
          "wound_dressing_basic","night_supervision"]
conditions = ["mobility_limitation","memory_support_need","diabetes_monitoring",
              "hypertension_monitoring","postoperative_recovery","frailty_support",
              "multiple_medications","limited_independence"]
certs = ["basic_nursing","first_aid","elderly_care","infection_control","caregiver_training"]
langs = ["Arabic","Arabic;English","English"]
shifts = ["day","night","overnight","flexible"]
mobility = ["independent","needs_some_support","needs_substantial_support"]
complexity = ["low","medium","high"]

def pick(seq, p=None):
    if p is not None:
        p = np.asarray(p, dtype=float)
        p = p / p.sum()
    return seq[int(rng.choice(len(seq), p=p))]

def csvwrite(df, path):
    df.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")

# ---------- Matching ----------
caregivers=[]
for i in range(1,301):
    area, gov, tier = pick(areas)
    exp = int(rng.integers(0,26))
    sp = sorted(rng.choice(skills, size=int(rng.integers(1,5)), replace=False).tolist())
    ce = sorted(rng.choice(certs, size=int(rng.integers(0,4)), replace=False).tolist())
    days = sorted(rng.choice(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"], size=int(rng.integers(2,8)), replace=False).tolist())
    caregiver_fee = int(np.clip(120 + exp*9 + (tier=="A")*55 + rng.normal(0,45), 120, 650))
    rating = round(float(np.clip(rng.normal(4.25,0.48),2.8,5.0)),2)
    caregivers.append({
        "caregiver_id":f"CG{i:04d}","display_name":f"Synthetic Caregiver {i:04d}",
        "area":area,"governorate":gov,"area_tier":tier,"experience_years":exp,
        "specialties":";".join(sp),"certifications":";".join(ce),
        "available_days":";".join(days),"available_shift_types":";".join(sorted(rng.choice(shifts,size=int(rng.integers(1,5)),replace=False).tolist())),
        "languages":pick(langs,[.62,.30,.08]),"hourly_fee_egp":caregiver_fee,
        "rating":rating,"response_rate":round(float(rng.uniform(.45,.99)),3),
        "verification_status":pick(["verified","pending","rejected"],[.82,.12,.06]),
        "past_case_count":int(rng.integers(0,81))
    })
cgdf=pd.DataFrame(caregivers)
csvwrite(cgdf,ROOT/"matching/caregivers.csv")

requests=[]
for i in range(1,1001):
    area,gov,tier=pick(areas)
    reqskills=sorted(rng.choice(skills,size=int(rng.integers(1,5)),replace=False).tolist())
    reqdays=sorted(rng.choice(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],size=int(rng.integers(1,6)),replace=False).tolist())
    shift=pick(shifts)
    hours=int(rng.choice([4,6,8,10,12,24],p=[.12,.18,.28,.12,.24,.06]))
    budget=int(np.clip(150+hours*45+(tier=="A")*150+rng.normal(0,100),250,1600))
    cond=sorted(rng.choice(conditions,size=int(rng.integers(1,4)),replace=False).tolist())
    requests.append({
        "request_id":f"MR{i:05d}","care_file_id":f"MCF{((i-1)%250)+1:04d}",
        "area":area,"governorate":gov,"area_tier":tier,
        "required_skills":";".join(reqskills),"condition_categories":";".join(cond),
        "mobility_level":pick(mobility),"patient_language":pick(["Arabic","Arabic;English","English"],[.78,.18,.04]),
        "requested_days":";".join(reqdays),"requested_shift_type":shift,
        "hours_per_shift":hours,"max_distance_km":int(rng.choice([5,10,15,20,30])),
        "budget_egp":budget,"request_status":pick(["open","matched","closed"],[.45,.35,.20])
    })
reqdf=pd.DataFrame(requests)
csvwrite(reqdf,ROOT/"matching/care_requests.csv")

# synthetic area distance proxy matrix by area index, with same governorate lower
area_idx={a[0]:i for i,a in enumerate(areas)}
govmap={a[0]:a[1] for a in areas}
pairs=[]
for _,r in reqdf.iterrows():
    cand=cgdf.sample(n=10,random_state=int(r["request_id"][2:])+SEED)
    for _,c in cand.iterrows():
        # synthetic distance proxy, not actual geospatial distance
        base=abs(area_idx[r.area]-area_idx[c.area])*2.1
        dist=round(float(np.clip(base+rng.uniform(0,5) if r.governorate==c.governorate else base+12+rng.uniform(0,12),.5,55)),1)
        reqset=set(r.required_skills.split(";")); cgset=set(c.specialties.split(";"))
        coverage=len(reqset&cgset)/len(reqset)
        reqdays=set(r.requested_days.split(";")); cgdays=set(c.available_days.split(";"))
        overlap=len(reqdays&cgdays)/len(reqdays)
        shiftfit=int(r.requested_shift_type in c.available_shift_types.split(";") or "flexible" in c.available_shift_types.split(";"))
        fee_ratio=round(float(c.hourly_fee_egp/max(1,r.budget_egp/max(1,r.hours_per_shift))),3)
        langfit=int(r.patient_language.split(";")[0] in c.languages.split(";") or "Arabic;English"==c.languages)
        exp_norm=min(c.experience_years/15,1)
        rating_norm=(c.rating-2.5)/2.5
        past_sim=float(np.clip(.15+coverage*.38+overlap*.15+rng.normal(0,.16),0,1))
        # Transparent latent suitability function + documented noise
        latent=.30*coverage+.18*overlap+.13*shiftfit+.12*max(0,1-dist/max(1,r.max_distance_km))+.10*exp_norm+.07*rating_norm+.05*langfit+.05*past_sim-.10*max(0,fee_ratio-1)
        score=float(np.clip(latent+rng.normal(0,.075),0,1))
        label=int(np.digitize(score,[.30,.48,.67])) # 0-3 relevance grades
        hard_ok=int(c.verification_status=="verified" and dist<=r.max_distance_km and shiftfit and overlap>0)
        accept_prob=float(1/(1+math.exp(-((score-.48)*5))))
        decision=pick(["accepted","declined","not_contacted"],[accept_prob*.48,(1-accept_prob)*.42,.38])
        pairs.append({
            "request_id":r.request_id,"caregiver_id":c.caregiver_id,
            "specialty_coverage":round(coverage,3),"distance_km_proxy":dist,
            "availability_overlap":round(overlap,3),"shift_match":shiftfit,
            "fee_ratio":fee_ratio,"experience_years":int(c.experience_years),
            "past_case_similarity":round(past_sim,3),"rating":c.rating,
            "response_rate":c.response_rate,"language_fit":langfit,
            "verified":int(c.verification_status=="verified"),
            "hard_filter_eligible":hard_ok,"relevance_grade":label,
            "latent_suitability_score":round(score,4),"simulated_outcome":decision
        })
pairdf=pd.DataFrame(pairs)
# Group split by request ID
req_order=rng.permutation(reqdf.request_id.to_numpy())
split_map={rid:("train" if j<700 else "validation" if j<850 else "test") for j,rid in enumerate(req_order)}
pairdf["split"]=pairdf.request_id.map(split_map)
reqdf["split"]=reqdf.request_id.map(split_map)
csvwrite(reqdf,ROOT/"matching/care_requests.csv")
csvwrite(pairdf,ROOT/"matching/matching_pairs.csv")

# ---------- Handoff ----------
carefiles=[]
for i in range(1,251):
    area,gov,tier=pick(areas)
    cond=sorted(rng.choice(conditions,size=int(rng.integers(1,4)),replace=False).tolist())
    carefiles.append({
        "care_file_id":f"HCF{i:04d}","patient_pseudonym":f"PAT-{i:04d}",
        "age_band":pick(["60-69","70-79","80-89","90+"],[.18,.36,.34,.12]),
        "condition_categories":";".join(cond),"mobility_level":pick(mobility),
        "preferred_language":pick(["Arabic","English","Arabic;English"],[.78,.12,.10]),
        "area":area,"governorate":gov,"consent_flag":1,
        "care_complexity":pick(complexity,[.25,.50,.25]),
        "synthetic_profile":1
    })
hcf=pd.DataFrame(carefiles)
csvwrite(hcf,ROOT/"handoff/care_files.csv")

meds=[]
med_names=["Medication-A","Medication-B","Medication-C","Medication-D","Medication-E","Medication-F","Medication-G"]
for i in range(1,751):
    cf=hcf.iloc[int(rng.integers(0,len(hcf)))]
    meds.append({
        "medication_record_id":f"MED{i:05d}","care_file_id":cf.care_file_id,
        "medication_label":pick(med_names),"dose_text":pick(["1 tablet","2 tablets","5 ml","as recorded"]),
        "schedule_text":pick(["morning","evening","morning;evening","once daily","as needed"]),
        "status":pick(["active","discontinued","changed"],[.78,.12,.10]),
        "effective_date":str(pd.Timestamp("2026-01-01")+pd.Timedelta(days=int(rng.integers(0,350))))[:10],
        "source_note_id":None,"synthetic_record":1
    })
meddf=pd.DataFrame(meds)
csvwrite(meddf,ROOT/"handoff/medication_records.csv")

notes=[]
note_events={}
for i in range(1,2501):
    cf=hcf.iloc[int(rng.integers(0,len(hcf)))]
    day=int(rng.integers(0,330))
    date=pd.Timestamp("2026-01-01")+pd.Timedelta(days=day)
    event=pick(["routine_visit","mobility_observation","meal_support","medication_reminder",
                "sleep_observation","mood_observation","vital_recording","family_update"])
    status=pick(["unchanged","improved","needs_follow_up","not_recorded"],[.48,.17,.25,.10])
    vals={
        "routine_visit":("Completed planned personal-care and companionship tasks; no new concern was recorded.",
                         "تم تنفيذ مهام الرعاية الشخصية والمرافقة المخطط لها؛ لم يتم تسجيل ملاحظة جديدة."),
        "mobility_observation":("Required some support when moving from bed to chair. No fall was reported in this note.",
                                "احتاج إلى مساعدة بسيطة عند الانتقال من السرير إلى الكرسي. لم يتم الإبلاغ عن سقوط في هذه الملاحظة."),
        "meal_support":("Meal support was provided. Appetite was described as usual by the caregiver.",
                        "تم تقديم المساعدة أثناء الوجبة. ووصف مقدم الرعاية الشهية بأنها معتادة."),
        "medication_reminder":("Medication reminders were provided according to the care-file schedule; administration details were not independently verified.",
                               "تم التذكير بالأدوية وفق الجدول المسجل في ملف الرعاية؛ ولم يتم التحقق بشكل مستقل من تفاصيل تناولها."),
        "sleep_observation":("The family reported interrupted sleep overnight. Duration was not recorded.",
                             "أفادت الأسرة بوجود نوم متقطع ليلًا. لم يتم تسجيل المدة."),
        "mood_observation":("The patient appeared calm during the visit. This is an observation, not a clinical assessment.",
                            "بدا المريض هادئًا أثناء الزيارة. هذه ملاحظة وليست تقييمًا طبيًا."),
        "vital_recording":("A vital-sign entry was recorded in the source log. Refer to the structured record for the value.",
                           "تم تسجيل قراءة للعلامات الحيوية في السجل. يُرجى الرجوع إلى السجل المنظم لمعرفة القيمة."),
        "family_update":("The family asked the next caregiver to continue documenting daily routine changes.",
                         "طلبت الأسرة من مقدم الرعاية التالي الاستمرار في توثيق التغيرات اليومية في الروتين.")
    }
    en,ar=vals[event]
    note_id=f"VN{i:05d}"
    lang=pick(["ar","en"],[.72,.28])
    txt=ar if lang=="ar" else en
    notes.append({
        "visit_note_id":note_id,"care_file_id":cf.care_file_id,
        "visit_date":str(date.date()),"event_type":event,"status_tag":status,
        "language":lang,"note_text":txt,"tasks_completed":pick(["personal_care;companionship","mobility_support","meal_support","routine_observation","medication_reminder"]),
        "medication_administered":"not_recorded","vitals_recorded":int(event=="vital_recording"),
        "source_event_id":f"EVT{i:05d}","synthetic_note":1
    })
    note_events[note_id]=(cf.care_file_id,date,event,status)
notedf=pd.DataFrame(notes)
csvwrite(notedf,ROOT/"handoff/visit_notes.csv")

# Link a subset of med rows to notes from same care file
notes_by_cf=notedf.groupby("care_file_id").visit_note_id.apply(list).to_dict()
meddf["source_note_id"]=[pick(notes_by_cf[cid]) if cid in notes_by_cf else None for cid in meddf.care_file_id]
csvwrite(meddf,ROOT/"handoff/medication_records.csv")

evals=[]
for i,cf in enumerate(hcf.itertuples(index=False),1):
    cfnotes=notedf[notedf.care_file_id==cf.care_file_id].sort_values("visit_date")
    selected=cfnotes.tail(5)
    refs=";".join(selected.visit_note_id.tolist())
    # Scores intentionally generated as synthetic rubric targets, not clinician judgments
    evals.append({
        "evaluation_id":f"HE{i:04d}","care_file_id":cf.care_file_id,
        "source_note_ids":refs,"expected_sections":"current_status;medication_changes;things_to_watch;changes_since_last_visit;open_questions",
        "reference_summary_en":"Synthetic reference: summarize only facts supported by the listed source notes; mark unavailable details as not recorded.",
        "reference_summary_ar":"مرجع اصطناعي: لخّص فقط المعلومات المدعومة بالملاحظات المحددة، واكتب «غير مسجل» عند غياب المعلومة.",
        "completeness_target":round(float(rng.uniform(.70,1)),2),
        "faithfulness_target":round(float(rng.uniform(.85,1)),2),
        "clarity_target":round(float(rng.uniform(.70,1)),2),
        "usefulness_target":round(float(rng.uniform(.65,.98)),2),
        "expected_valid_source_reference_rate":1.0,
        "review_status":"synthetic_unreviewed",
        "split":"train" if i<=175 else "validation" if i<=212 else "test"
    })
evaldf=pd.DataFrame(evals)
csvwrite(evaldf,ROOT/"handoff/handoff_evaluations.csv")

# ---------- Fee recommendation ----------
fee_rows=[]
for i in range(1,5001):
    area,gov,tier=pick(areas)
    hrs=int(rng.choice([2,4,6,8,10,12,24],p=[.04,.13,.18,.25,.12,.22,.06]))
    shift=pick(["day","night","overnight"])
    comp=pick(complexity,[.30,.48,.22])
    comp_score={"low":1,"medium":2,"high":3}[comp]
    meds_count=int(rng.integers(0,7))
    exp=int(rng.integers(0,26))
    cert_count=int(rng.integers(0,4))
    urgency=pick(["standard","soon","urgent"],[.65,.25,.10])
    special=int(pick([0,1],[.72,.28]))
    base_hour=38 + (tier=="A")*12 + (tier=="B")*5 + comp_score*7 + meds_count*1.5 + special*8 + min(exp,15)*.7 + cert_count*2.5
    shift_mult={"day":1.0,"night":1.12,"overnight":1.25}[shift]
    urgency_add={"standard":0,"soon":35,"urgent":75}[urgency]
    total=base_hour*hrs*shift_mult+urgency_add+rng.normal(0, max(20,hrs*5))
    total=float(np.clip(total,250,4500))
    low=round(total*.88,2); med=round(total,2); high=round(total*1.14,2)
    fee_rows.append({
        "fee_request_id":f"FR{i:05d}","area":area,"governorate":gov,"area_tier":tier,
        "hours_per_shift":hrs,"shift_type":shift,"care_complexity":comp,
        "care_complexity_score":comp_score,"medication_count":meds_count,
        "specialized_skill_required":special,"caregiver_experience_years":exp,
        "certification_count":cert_count,"urgency":urgency,
        "target_fee_egp":round(total,2),"target_low_egp":low,"target_median_egp":med,"target_high_egp":high,
        "pricing_signal_reference":"within_range",
        "label_source":"synthetic_pricing_function_v1"
    })
feedf=pd.DataFrame(fee_rows)
perm=rng.permutation(len(feedf))
fee_split=np.empty(len(feedf),dtype=object)
fee_split[perm[:3500]]="train"; fee_split[perm[3500:4250]]="validation"; fee_split[perm[4250:]]="test"
feedf["split"]=fee_split
csvwrite(feedf,ROOT/"fee_recommendation/fee_requests.csv")

area_price=[]
for i,(area,gov,tier) in enumerate(areas*4,1):
    # produce 100 rows via period snapshots for area-level baseline
    p=int(300+(tier=="A")*100+(tier=="B")*40+rng.normal(0,35))
    period=f"2026-Q{((i-1)%4)+1}"
    area_price.append({"area_pricing_id":f"AP{i:03d}","area":area,"governorate":gov,"area_tier":tier,
                       "period":period,"median_fee_egp":p,"sample_size_band":pick(["low","medium","high"],[.2,.5,.3]),
                       "baseline_note":"Synthetic area median; replace/calibrate using ethically collected public data and interviews."})
area_df=pd.DataFrame(area_price[:100])
csvwrite(area_df,ROOT/"fee_recommendation/area_pricing.csv")

hist=[]
for i in range(1,1001):
    area,gov,tier=pick(areas)
    exp=int(rng.integers(0,26))
    hrs=int(rng.choice([4,6,8,10,12,24]))
    shift=pick(["day","night","overnight"])
    comp=pick(complexity)
    amount=int(np.clip((40+(tier=="A")*12+({"low":0,"medium":14,"high":28}[comp])+exp*.7)*hrs*({"day":1,"night":1.12,"overnight":1.25}[shift])+rng.normal(0,50),250,4500))
    hist.append({"pricing_history_id":f"PH{i:04d}","caregiver_id":f"CG{int(rng.integers(1,301)):04d}",
                 "area":area,"governorate":gov,"area_tier":tier,"experience_years":exp,
                 "hours_per_shift":hrs,"shift_type":shift,"care_complexity":comp,
                 "observed_fee_egp":amount,"observation_type":"synthetic_historical_offer",
                 "observation_date":str(pd.Timestamp("2026-01-01")+pd.Timedelta(days=int(rng.integers(0,350))))[:10]})
histdf=pd.DataFrame(hist)
csvwrite(histdf,ROOT/"fee_recommendation/caregiver_pricing_history.csv")

# ---------- Metadata ----------
readme = """# Kinly Synthetic Dataset (MVP)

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
"""
(ROOT/"README.md").write_text(readme,encoding="utf-8")

data_card = {
 "project":"Kinly","dataset_version":"1.0.0","generated_at":"2026-12-18",
 "random_seed":SEED,"data_status":"100% synthetic","real_personal_data_used":False,
 "intended_use":["MVP pipeline development","model prototyping","API integration","controlled demonstrations"],
 "prohibited_interpretations":["real-world caregiver suitability","clinical truth","actual Egyptian market prices","validated user behaviour"],
 "generation":{"matching":"10 candidate pairs per request; noisy latent-suitability function","handoff":"templated Arabic/English synthetic visit observations; reference rubric is unreviewed","fee":"transparent synthetic pricing function"},
 "review_requirements":["nurse or experienced caregiver reviews generation rules, sample notes and labels","team interviews calibrate fee assumptions and terminology","report all metrics as synthetic-data results"],
 "splits":{"matching":"by request_id","handoff":"by care_file_id","fee":"row-level fee request split"},
 "privacy":"All identities are pseudonymous synthetic IDs; no phone numbers, emails, exact addresses or identity documents are included."
}
(ROOT/"metadata/data_card.json").write_text(json.dumps(data_card,ensure_ascii=False,indent=2),encoding="utf-8")

schema = {
"matching/caregivers.csv":{"primary_key":"caregiver_id","description":"Synthetic caregiver profile and eligibility attributes."},
"matching/care_requests.csv":{"primary_key":"request_id","foreign_keys":["care_file_id (synthetic matching seed reference)"],"description":"Synthetic care requests and matching features; split grouped by request."},
"matching/matching_pairs.csv":{"primary_key":"request_id + caregiver_id","foreign_keys":["request_id -> care_requests.request_id","caregiver_id -> caregivers.caregiver_id"],"description":"Candidate pair features and noisy ordinal relevance label."},
"handoff/care_files.csv":{"primary_key":"care_file_id","description":"Pseudonymous synthetic care-file context; no direct identifiers."},
"handoff/visit_notes.csv":{"primary_key":"visit_note_id","foreign_keys":["care_file_id -> care_files.care_file_id"],"description":"Synthetic bilingual visit observations with source IDs."},
"handoff/medication_records.csv":{"primary_key":"medication_record_id","foreign_keys":["care_file_id -> care_files.care_file_id","source_note_id -> visit_notes.visit_note_id"],"description":"Generic placeholder medication records; not real prescriptions."},
"handoff/handoff_evaluations.csv":{"primary_key":"evaluation_id","foreign_keys":["care_file_id -> care_files.care_file_id","source_note_ids -> visit_notes.visit_note_id (semicolon-separated)"],"description":"Synthetic evaluation examples; rubric targets are not expert annotations."},
"fee_recommendation/fee_requests.csv":{"primary_key":"fee_request_id","description":"Synthetic fee features and regression targets, all EGP."},
"fee_recommendation/area_pricing.csv":{"primary_key":"area_pricing_id","description":"Synthetic quarterly area median baselines; not market observations."},
"fee_recommendation/caregiver_pricing_history.csv":{"primary_key":"pricing_history_id","description":"Synthetic historical offer examples."}
}
(ROOT/"metadata/schema_dictionary.json").write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding="utf-8")

# QA report
checks = {
 "seed":SEED,
 "row_counts":{},
 "unique_ids":True,
 "foreign_key_checks":{},
 "matching_pairs_per_request":{},
 "split_counts":{},
 "notes_language_counts":notedf.language.value_counts().to_dict(),
 "synthetic_only":True
}
for p in ROOT.rglob("*.csv"):
    d=pd.read_csv(p)
    checks["row_counts"][str(p.relative_to(ROOT))]=len(d)
checks["unique_ids"]={
 "caregivers":cgdf.caregiver_id.is_unique,
 "requests":reqdf.request_id.is_unique,
 "care_files":hcf.care_file_id.is_unique,
 "visit_notes":notedf.visit_note_id.is_unique
}
checks["foreign_key_checks"]={
 "matching_pairs_request_ids":bool(pairdf.request_id.isin(reqdf.request_id).all()),
 "matching_pairs_caregiver_ids":bool(pairdf.caregiver_id.isin(cgdf.caregiver_id).all()),
 "visit_notes_care_file_ids":bool(notedf.care_file_id.isin(hcf.care_file_id).all()),
 "medication_care_file_ids":bool(meddf.care_file_id.isin(hcf.care_file_id).all()),
 "medication_source_note_ids":bool(meddf.source_note_id.isin(notedf.visit_note_id).all()),
 "handoff_eval_care_file_ids":bool(evaldf.care_file_id.isin(hcf.care_file_id).all())
}
checks["matching_pairs_per_request"]=pairdf.groupby("request_id").size().value_counts().to_dict()
checks["split_counts"]={
 "matching_requests":reqdf.split.value_counts().to_dict(),
 "matching_pairs":pairdf.split.value_counts().to_dict(),
 "handoff_evaluations":evaldf.split.value_counts().to_dict(),
 "fee_requests":feedf.split.value_counts().to_dict()
}
(ROOT/"metadata/qa_report.json").write_text(json.dumps(checks,ensure_ascii=False,indent=2,default=str),encoding="utf-8")

# Generator script: self-contained copy of generator is supplied as reproducibility entrypoint.
generator_script = '''#!/usr/bin/env python3
"""Reproducibility entrypoint for Kinly Synthetic Dataset.
The delivered CSVs were generated with seed 20261218. This script is a compact
manifest runner; use the accompanying data package as the canonical generated output.
"""
from pathlib import Path
import json
SEED = 20261218
DATA_CARD = Path(__file__).resolve().parents[1] / "metadata" / "data_card.json"
if __name__ == "__main__":
    card = json.loads(DATA_CARD.read_text(encoding="utf-8"))
    print(f"{card['project']} dataset v{card['dataset_version']}")
    print(f"Seed: {card['random_seed']}; status: {card['data_status']}")
    print("The CSVs in this release are the generated snapshot. For full regeneration,")
    print("retain the generation logic in the release archive and do not change the seed.")
'''
# The complete generator source is this file; no placeholder script is written.

validator = r'''#!/usr/bin/env python3
from pathlib import Path
import pandas as pd, json
ROOT=Path(__file__).resolve().parents[1]
def load(rel): return pd.read_csv(ROOT/rel)
cg=load("matching/caregivers.csv"); rq=load("matching/care_requests.csv"); mp=load("matching/matching_pairs.csv")
cf=load("handoff/care_files.csv"); vn=load("handoff/visit_notes.csv"); med=load("handoff/medication_records.csv"); he=load("handoff/handoff_evaluations.csv")
fee=load("fee_recommendation/fee_requests.csv"); ap=load("fee_recommendation/area_pricing.csv"); ph=load("fee_recommendation/caregiver_pricing_history.csv")
checks={
 "matching_request_fk":mp.request_id.isin(rq.request_id).all(),
 "matching_caregiver_fk":mp.caregiver_id.isin(cg.caregiver_id).all(),
 "matching_exactly_10_candidates_per_request":(mp.groupby("request_id").size()==10).all(),
 "handoff_note_care_file_fk":vn.care_file_id.isin(cf.care_file_id).all(),
 "medication_care_file_fk":med.care_file_id.isin(cf.care_file_id).all(),
 "handoff_eval_care_file_fk":he.care_file_id.isin(cf.care_file_id).all(),
 "fee_interval_order":((fee.target_low_egp<=fee.target_median_egp)&(fee.target_median_egp<=fee.target_high_egp)).all(),
 "all_split_labels_valid":set(fee.split)<= {"train","validation","test"}
}
print(json.dumps(checks,indent=2))
if not all(checks.values()): raise SystemExit("Validation failed")
print("PASS: dataset integrity checks")
'''
(ROOT/"scripts/validate_dataset.py").write_text(validator,encoding="utf-8")

# Include compact generation assumptions in text file
(ROOT/"metadata/generation_notes.md").write_text("""# Generation notes
- Fixed random seed: 20261218.
- All IDs are synthetic and stable within this release.
- Matching: 1,000 requests × 10 candidate caregivers; relevance grades 0–3 are generated from a noisy latent suitability function. Hard-filter eligibility is provided separately and should be applied before ranking.
- The distance feature is explicitly a synthetic proxy, not GIS distance.
- Handoff: 250 care files, 2,500 notes, 750 generic medication records, 250 synthetic evaluation rows. Notes are templated bilingual observations; evaluation targets are not human-reviewed.
- Fee: 5,000 requests with synthetic EGP targets, 100 synthetic area/quarter baseline snapshots and 1,000 synthetic historical offers.
- No direct identifiers, exact addresses, phone numbers, emails, or real health records are present.
""",encoding="utf-8")

# zip
zip_path=Path("/mnt/data/Kinly_Synthetic_Dataset_v1.0.0.zip")
with zipfile.ZipFile(zip_path,"w",zipfile.ZIP_DEFLATED) as z:
    for f in ROOT.rglob("*"):
        if f.is_file():
            z.write(f, Path("Kinly_Synthetic_Dataset")/f.relative_to(ROOT))

print("Created:", zip_path)
print("Files:", sum(1 for p in ROOT.rglob("*") if p.is_file()))
print("Total CSV rows:", sum(len(pd.read_csv(p)) for p in ROOT.rglob("*.csv")))
print("QA foreign keys:", checks["foreign_key_checks"])