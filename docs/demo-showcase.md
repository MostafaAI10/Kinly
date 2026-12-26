# Kinly — Live Showcase Accounts & Demo Script

> **100% synthetic demo accounts and records.** Seeded idempotently via `database/seeds/seed_showcase.py`.
>
> **Shared Password (all 15 accounts):** `KinlyDemo2026!`

## Quick Seed Command

```bash
docker compose exec backend python /app/database/seeds/seed_showcase.py
```

- **Local Web App (Vite dev):** `http://localhost:8080`
- **Dockerized Web App (Nitro SSR):** `http://localhost:3000` *(or `http://localhost:13000` when using local override ports)*
- **API Swagger Docs:** `http://localhost:8000/docs` *(or `http://localhost:18000/docs`)*

---

## 1. Showcase Account Credentials (`Password: KinlyDemo2026!`)

### Families (5)

| # | Email | Phone | Name | Pre-Seeded Showcase State |
|---|---|---|---|---|
| 1 | `family1@kinly.demo` | `+201000000101` | Salma El-Masry | **Main Showcase:** Care file `PAT-NASR-01` (3 meds, 3 EN/AR visit notes) + open Nasr City request `SHOW-REQ01` (`720 EGP/shift`, 1 pending offer from Mariam) |
| 2 | `family2@kinly.demo` | `+201000000102` | Karim Abdelrahman | **Flexible + Deferred Access:** Care file `PAT-MAADI-02` + future-dated (+5d) `flexible` 10h request `SHOW-REQ02` (`1050 EGP/shift`) |
| 3 | `family3@kinly.demo` | `+201000000103` | Noha Hassan | **Active Booking & Chat:** Care file `PAT-HELIO-03` + active `in_progress` booking & Arabic chat with `Nurse Ahmed Sherif` (`caregiver2`) |
| 4 | `family4@kinly.demo` | `+201000000104` | Tarek Mansour | **Ready to Rate:** Care file `PAT-NCAIRO-04` + `completed` booking with `Nurse Mona Ibrahim` (`caregiver1`) ready for 1–5★ rating |
| 5 | `family5@kinly.demo` | `+201000000105` | Heba Mostafa | **Fresh Clean Family:** Care file `PAT-DOKKI-05` with no requests yet (for creating a brand-new request live on stage) |

### Caregivers (5)

| # | Email | Phone | Name | Verification Status | Profile & Showcase Role |
|---|---|---|---|---|---|
| 1 | `caregiver1@kinly.demo` | `+201010000201` | Nurse Mona Ibrahim | `verified` | **#1 XGBoost Match (score `0.998`)** for `family1` — Nasr City, 11 yrs, `85 EGP/h`, 4.92★, 3/3 required skills |
| 2 | `caregiver2@kinly.demo` | `+201010000202` | Nurse Ahmed Sherif | `verified` | **#2 Match (score `0.989`)** — Heliopolis, 13 yrs, `95 EGP/h`, 4.85★; currently on `family3`'s active booking |
| 3 | `caregiver3@kinly.demo` | `+201010000203` | Mariam Youssef | `verified` | Maadi, 6 yrs, `68 EGP/h`, 4.72★; already sent a `680 EGP/shift` (`within`) pending offer on `SHOW-REQ01` |
| 4 | `caregiver4@kinly.demo` | `+201010000204` | Youssef Adel | `pending` | New Cairo; has **2 sample PNG docs in private MinIO** waiting in the Admin verification queue |
| 5 | `caregiver5@kinly.demo` | `+201010000205` | Dina Fawzy | `resubmission_required` | Dokki; hidden from family search; shows resubmission feedback & document re-upload flow |

### Platform Admins (5)

| # | Email | Phone | Name | Showcase Focus |
|---|---|---|---|---|
| 1 | `admin1@kinly.demo` | `+201010000001` | Omar El-Sherif (Lead Admin) | Verification queue (`Youssef Adel`'s 300s presigned docs) & platform overview |
| 2 | `admin2@kinly.demo` | `+201010000002` | Nadine Mansour (Trust & Safety) | Open moderation report triage |
| 3 | `admin3@kinly.demo` | `+201010000003` | Khaled Mostafa (Governance & Audit) | Audit logs & proving Admin `403` isolation from patient care files |
| 4 | `admin4@kinly.demo` | `+201010000004` | Yara Hossam (ML Operations) | `/admin/ml-monitoring` (learned vs. rule-fallback vs. baseline metrics) |
| 5 | `admin5@kinly.demo` | `+201010000005` | Tamer Nabil (Platform Support) | Backup admin account |

---

## 2. Step-by-Step End-to-End Showcase Script

### Scene 1 — Family AI Matching & Fee Guidance (`family1@kinly.demo`)
1. Sign in as `family1@kinly.demo` (`KinlyDemo2026!`).
2. Open **Requests -> Nasr City (`SHOW-REQ01`, `720 EGP/shift`)**.
3. Highlight the live **LightGBM CQR Fee Card**: `678 – 730 – 772 EGP` (**`within`**), SHAP pricing drivers, assumption notes, and `external_service` badge.
4. Highlight **Suggested Caregivers (XGBoost `matching-ranker-v1.0.0`)**: **`#1 Nurse Mona Ibrahim`** (`score 0.998`, *"Covers 3 of 3 required skills"*) out of **16 eligible verified caregivers**.
5. Click **Invite** on **Nurse Mona Ibrahim** and toggle **العربية** in the header to demonstrate full RTL layout and Arabic TreeSHAP reasons.

### Scene 2 — Caregiver Rate Check & Offer Submission (`caregiver1@kinly.demo`)
1. In an incognito/second browser window, sign in as `caregiver1@kinly.demo`.
2. Open **Requests** -> select `family1`'s Nasr City request (`SHOW-REQ01`).
3. Enter rate `710` EGP/shift and proposed schedule `Mon, Wed, Sat · 09:00 AM - 05:00 PM`.
4. Click **Check my rate** to show the live LightGBM guidance signal, then click **Send offer**.

### Scene 3 — Family Accepts Offer & Cements Booking (`family1@kinly.demo`)
1. Back in `family1`'s window, refresh `SHOW-REQ01`.
2. Compare Mariam's (`680 EGP`) and Mona's (`710 EGP`) offers and click **Accept** on Mona's offer.
3. On the resulting **Booking** page, show:
   - Preserved **Agreed schedule** (`Mon, Wed, Sat · 09:00 AM - 05:00 PM`).
   - Automatic **Messages** conversation thread.
   - Time-limited **Care-File access** granted to the caregiver.

### Scene 4 — Visit Logging, Care History & Grounded Handoff (`caregiver1@kinly.demo` or `caregiver2@kinly.demo`)
1. On the booking page, click **Log a visit** to record tasks, vitals, and Arabic/English notes.
2. Open the Care File -> **Handoff summary -> Generate handoff** to demonstrate:
   - Grounded statements citing exact source note IDs (`100%` valid source references).
   - PII redaction count before processing.
   - `"not recorded"` / `"غير مسجل"` enforcement for missing sections.
3. *(Shortcut: `family3@kinly.demo` + `caregiver2@kinly.demo` already have an active `in_progress` booking, visit note, and live Arabic chat thread ready.)*

### Scene 5 — Flexible Shift & Deferred Future Access (`family2@kinly.demo`)
1. Sign in as `family2@kinly.demo` and open `SHOW-REQ02` (`flexible` 10h shift starting in 5 days).
2. Show the live LightGBM CQR range (`908 – 1002 – 1033 EGP`, `external_service`) with the explicit `flexible` midpoint assumption note (zero silent `422` fallback).
3. If an offer is accepted on this future-dated request, care-file access is scheduled to open automatically at `start_date` rather than immediately.

### Scene 6 — Booking Completion & 5-Star Rating (`family4@kinly.demo`)
1. Sign in as `family4@kinly.demo` and open the `completed` booking with `Nurse Mona Ibrahim`.
2. Click **Rate caregiver** (1–5 stars + optional review) — the caregiver's rating average updates automatically while their care-file access remains expired.

### Scene 7 — Admin Verification, Private Presigned Docs & ML Monitoring (`admin1@kinly.demo`)
1. Sign in as `admin1@kinly.demo`.
2. Open **Overview** to show aggregate KPIs (zero patient health data) and the **Model monitoring** table (`Learned`, `Rule fallback`, `Baseline`, `p50`/`p95` latency, `Errors`).
3. Open **Verifications** -> inspect **`Youssef Adel`**'s 2 private MinIO documents via 300-second presigned URLs -> click **Approve** (raw ID images are auto-purged per retention policy and he immediately appears in caregiver search).
4. Open **Reports** and **Audit Logs** to show the open moderation report and immutable access log.
