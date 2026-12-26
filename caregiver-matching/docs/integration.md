# Caregiver Matching: Integration Guide (platform team)

`POST /match`, port **8001** (proposed), JSON, called by the back end only.

## Connect it
The payload is the one `backend/app/services/ml_matching_service.py` (branch `feature/app`) already sends, so no back-end code change is needed. Add to `docker-compose.yml`:

```yaml
  matching:
    build: ./ai-services/caregiver-matching
    environment:
      ML_INTERNAL_API_KEY: ${ML_INTERNAL_API_KEY:-kinly_internal_ml_dev_key}
    networks: [kinly_net]
```
and set `MATCHING_SERVICE_URL=http://matching:8001` in `.env`.

Check it worked: the back-end response must show `source_mode: "external_service"`. On any error the back end silently uses its own baseline.

## Request
| Field | Type | Notes |
|---|---|---|
| `care_request_id` | string | echoed back |
| `top_n` | 1-50, default 10 | |
| `language` | `en` / `ar` | language of the reasons |
| `request` | object | area, governorate, required_skills, requested_days (`Mon`..`Sun`), requested_shift_type (`day`/`night`/`overnight`/`flexible`), hours_per_shift 1-24, max_distance_km (0-100], budget_egp > 0 (**per shift**), patient_language |
| `candidates[]` | up to 5000 | caregiver_id, area, governorate, experience_years 0-60 (required); specialties, available_days, available_shift_types, languages, hourly_fee_egp (0 = unset), rating (0 = unrated), response_rate, past_case_count, verification_status |

Full examples: `example_request.json`, `example_response.json`. OpenAPI: `/docs`.

The minimal form in the root README (`care_request_id` and `top_n` only) works only as a demo against the synthetic CSVs (`DEMO_DATA_DIR=data`), because the service has no database access.

## Response
`care_request_id`, `model_version`, `eligible_count` (before `top_n`), `disclaimer`, `results[]` = `caregiver_id`, `score` (0-1, expected relevance grade / 3; **not** a probability of a good match), `reasons` (2-3 sentences, occasionally fewer).

## Rules applied before ranking
`verification_status` is `verified` (when sent) · distance <= `max_distance_km` · at least one requested day · shift match (a `flexible` request or caregiver matches any shift).

## Errors
| Code | Meaning |
|---|---|
| 401 | missing or wrong `X-Internal-API-Key` |
| 404 | unknown id (demo mode) |
| 422 | invalid input; the body names the field |

No eligible caregiver is **not** an error: `results` is empty.

## Operations
`GET /health` (`degraded` = rule fallback in use) · `GET /model-info` (needs the key).
Env: `ML_INTERNAL_API_KEY` (required), `ARTIFACT_DIR`, `DEMO_DATA_DIR`, `ALLOW_UNAUTHENTICATED=1` (local testing only).

## Things to fix on the platform side
- The back end sets `eligible_count` to the number of results returned (after `top_n`). Use the service's `eligible_count`.
- Its built-in baseline treats a `flexible` caregiver and a `flexible` request as matching anything, as this service does. The dataset generator did not for requests; no action needed.
- Show the budget field as "EGP per shift" and caregiver fees as "EGP per hour", and confirm with the team that these are the intended units.
