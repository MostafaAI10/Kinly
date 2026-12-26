"""Build handoff dataset v1.1.0 from v1.0.0. Usage: python fix_handoff_data.py <v1.0 handoff dir> <out dir>
Synthetic only. IDs, column names, visit dates and splits are preserved."""
import sys, json, random
import pandas as pd

SEED = 20261225
rng = random.Random(SEED)
src, out = sys.argv[1], sys.argv[2]
read = lambda f: pd.read_csv(f"{src}/{f}.csv", dtype=str, keep_default_na=False)
notes, meds, ev, care = map(read, ["visit_notes", "medication_records", "handoff_evaluations", "care_files"])

# event -> three levels (0 = needs attention, 2 = good), (en, ar)
L = {
 "sleep_observation": [("Sleep was interrupted {n} times overnight", "النوم كان متقطع، وصحي {n} مرات بالليل"),
    ("Slept with one brief awakening, about {m} minutes", "نام وصحي مرة واحدة حوالي {m} دقيقة"),
    ("Slept through the night, about {h} hours", "نام طول الليل حوالي {h} ساعات")],
 "meal_support": [("Ate only about a quarter of the meal", "أكل حوالي ربع الوجبة بس"),
    ("Ate about half of the meal", "أكل حوالي نص الوجبة"),
    ("Finished most of the meal", "أكل معظم الوجبة")],
 "mobility_observation": [("Needed two-person help moving from bed to chair", "احتاج مساعدة شخصين للانتقال من السرير للكرسي"),
    ("Needed one-person help moving from bed to chair", "احتاج مساعدة شخص واحد للانتقال من السرير للكرسي"),
    ("Moved from bed to chair with supervision only", "انتقل من السرير للكرسي مع المتابعة بس")],
 "mood_observation": [("Appeared upset and declined conversation for about {m} minutes", "كان متضايق ورفض الكلام حوالي {m} دقيقة"),
    ("Was quiet and answered briefly", "كان هادي وردوده قصيرة"),
    ("Was cheerful and talked with the family", "كان مبسوط واتكلم مع الأسرة")],
}
# events without a trend
F = {
 "routine_visit": [("Completed personal care and {a}", "تمت العناية الشخصية و{b}")],
 "family_update": [("The family asked the next caregiver to document {a}", "الأسرة طلبت من مقدم الرعاية التالي يسجل {b}")],
 "vital_recording": [("Recorded blood pressure {s}/{d} and pulse {p}", "تم تسجيل الضغط {s}/{d} والنبض {p}")],
 "medication_reminder": [("A medication reminder was given at {t}; intake was not verified", "تم التذكير بالدوا الساعة {t}، ولم يتم التأكد من تناوله")],
}
ACT = [("light walking in the home", "مشي خفيف في البيت"), ("reading together", "قراءة مع بعض"),
       ("changing the bed linen", "تغيير ملاية السرير"), ("sitting on the balcony", "القعدة في البلكونة"), ("hydration prompts", "التذكير بشرب المية")]
ASK = [("daily water intake", "كمية المية اليومية"), ("night-time awakenings", "مرات الصحيان بالليل"),
       ("how much of each meal is eaten", "كمية الأكل في كل وجبة"), ("help needed when standing", "المساعدة المطلوبة وقت الوقوف")]
UNK = [("The cause was not recorded.", "السبب غير مسجل."), ("Duration of the problem was not recorded.", "مدة المشكلة غير مسجلة.")]
TIME = [("in the morning", "الصبح"), ("around noon", "وقت الضهر"), ("in the evening", "بالليل"), ("during the afternoon visit", "في زيارة العصر")]
CMP = {"improved": ("This is better than the previous record.", "ده أحسن من التسجيل اللي فات."),
       "unchanged": ("No change from the previous record.", "مفيش تغيير عن التسجيل اللي فات."),
       "needs_follow_up": ("Please follow up at the next visit.", "محتاج متابعة في الزيارة الجاية."),
       "not_recorded": ("", "")}
SCHED = {"morning": "الصبح", "evening": "بالليل", "morning;evening": "الصبح وبالليل", "as needed": "عند اللزوم", "once daily": "مرة يوميًا"}
DOSE = {"1 tablet": "قرص واحد", "2 tablets": "قرصين", "5 ml": "5 مل", "as recorded": "حسب المسجل"}

# attach every medication record to a note of the same care file, with matching date
notes = notes.sort_values(["care_file_id", "visit_date", "visit_note_id"]).reset_index(drop=True)
attached = {}
for cf, g in meds.groupby("care_file_id"):
    ids = list(notes.index[notes.care_file_id == cf])
    picks = rng.sample(ids, len(g)) if len(g) <= len(ids) else [rng.choice(ids) for _ in range(len(g))]
    labels = rng.sample([f"Medication-{c}" for c in "ABCDEFG"], min(len(g), 7))
    for k, (mi, ni) in enumerate(zip(g.index, picks)):
        meds.loc[mi, "medication_label"] = labels[k % len(labels)]
        meds.loc[mi, "effective_date"] = notes.at[ni, "visit_date"]
        meds.loc[mi, "source_note_id"] = notes.at[ni, "visit_note_id"]
        attached.setdefault(ni, []).append(meds.loc[mi])

last, unknown = {}, {}
for i, r in notes.iterrows():
    k = 1 if r.language == "ar" else 0
    e = r.event_type
    if i in attached:
        e, tag, parts, given = "medication_reminder", "not_recorded", [], []
        for m in attached[i]:
            n, d, s = m.medication_label, m.dose_text, m.schedule_text
            parts.append({"active": (f"{n} is on the current list: {d}, {s}.", f"{n} موجود في القائمة الحالية: {DOSE[d]}، {SCHED[s]}."),
                          "changed": (f"The family reported that {n} was changed to {d}, {s}.", f"الأسرة بلغت إن {n} اتغير وبقى: {DOSE[d]}، {SCHED[s]}."),
                          "discontinued": (f"The family reported that {n} was stopped.", f"الأسرة بلغت إن {n} اتوقف.")}[m.status][k])
        text = " ".join(parts) + (" Intake was not recorded." if k == 0 else " تناول الدوا غير مسجل.")
    else:
        v = dict(n=rng.randint(2, 5), m=rng.choice([10, 15, 20, 30]), h=rng.randint(6, 9),
                 s=rng.randrange(110, 156, 5), d=rng.randrange(65, 96, 5), p=rng.randint(62, 96), t=f"{rng.randint(8,21)}:{rng.choice(['00','30'])}")
        if e in L:
            prev = last.get((r.care_file_id, e))
            lvl = rng.randint(0, 2)
            last[(r.care_file_id, e)] = lvl
            if prev is None: tag = "needs_follow_up" if lvl == 0 else "not_recorded"
            else: tag = "improved" if lvl > prev else "needs_follow_up" if (lvl < prev or lvl == 0) else "unchanged"
            body = L[e][lvl][k].format(**v)
        else:
            tag = "not_recorded"
            a = rng.choice(ACT if e == "routine_visit" else ASK)
            body = F[e][0][k].format(a=a[0], b=a[1], **v)
        text = f"{body} {rng.choice(TIME)[k]}."
        if tag == "needs_follow_up" and rng.random() < .5:
            u = rng.choice(UNK)[k]; text += " " + u; unknown[r.visit_note_id] = u
        if CMP[tag][k]: text += " " + CMP[tag][k]
    notes.at[i, "event_type"] = e
    notes.at[i, "status_tag"] = tag
    notes.at[i, "note_text"] = text
    notes.at[i, "tasks_completed"] = {"meal_support": "meal_support", "mobility_observation": "mobility_support",
        "medication_reminder": "medication_reminder", "routine_visit": "personal_care;companionship"}.get(e, "routine_observation")
    notes.at[i, "vitals_recorded"] = "1" if e == "vital_recording" else "0"
    notes.at[i, "medication_administered"] = "not_recorded"

# gold references: latest 10 notes plus medication source notes
for i, row in ev.iterrows():
    g = notes[notes.care_file_id == row.care_file_id]
    mm = meds[meds.care_file_id == row.care_file_id]
    win = g.tail(10)
    ids = set(win.visit_note_id) | set(mm.source_note_id)
    used = g[g.visit_note_id.isin(ids)]
    def ref(lang):
        col = f"note_text"
        item = lambda n: {"text": n[col], "source_note_ids": [n.visit_note_id]}
        latest = [n for _, n in win[win.event_type != "medication_reminder"].groupby("event_type").tail(1).iterrows()]
        sec = {"current_status": [item(n) for n in latest],
               "medication_changes": [], "watch_items": [item(n) for n in latest if n.status_tag == "needs_follow_up"],
               "changes_since_last_visit": [item(n) for n in latest if n.status_tag in ("improved", "needs_follow_up") and n.visit_date == win.visit_date.iloc[-1]],
               "open_questions": [{"text": unknown[n.visit_note_id], "source_note_ids": [n.visit_note_id]} for n in latest if n.visit_note_id in unknown]}
        for _, m in mm[mm.status != "active"].iterrows():
            sec["medication_changes"].append({"text": f"{m.medication_label}: {m.status} ({m.effective_date})", "source_note_ids": [m.source_note_id]})
        return json.dumps(sec, ensure_ascii=False)
    ev.at[i, "source_note_ids"] = ";".join(used.visit_note_id)
    ev.at[i, "expected_sections"] = "current_status;medication_changes;watch_items;changes_since_last_visit;open_questions"
    # facts keep the source note language; ar and en columns hold the same fact list
    ev.at[i, "reference_summary_en"] = ev.at[i, "reference_summary_ar"] = ref("x")
    for c in ["completeness_target", "faithfulness_target", "clarity_target", "usefulness_target"]:
        ev.at[i, c] = ""

# checks
j = meds.merge(notes, left_on="source_note_id", right_on="visit_note_id", suffixes=("", "_n"))
assert len(j) == len(meds) and (j.care_file_id == j.care_file_id_n).all() and (j.effective_date == j.visit_date).all()
assert all(a in b for a, b in zip(j.medication_label, j.note_text))
owner = dict(zip(notes.visit_note_id, notes.care_file_id))
assert all(owner[x] == r.care_file_id for r in ev.itertuples() for x in r.source_note_ids.split(";"))

for name, df in [("visit_notes", notes.sort_values("visit_note_id")), ("medication_records", meds), ("handoff_evaluations", ev), ("care_files", care)]:
    df.to_csv(f"{out}/{name}.csv", index=False, encoding="utf-8")
print("notes", len(notes), "unique texts", notes.note_text.nunique(), notes.status_tag.value_counts().to_dict())
