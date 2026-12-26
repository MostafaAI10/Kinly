# Fee Recommendation — Integration Guide (for the platform team)

Service: `POST /price` · proposed port **8003** (to be agreed with the team) · JSON over HTTP, called from the back end only.

## 1. Rules
- **All money is EGP for the whole shift** (not per hour). If the platform stores an hourly rate, send `rate x hours_per_shift`.
- The service knows nothing about the database. The back end reads the care request and care file, builds the JSON below, and calls the service.
- Every answer is a **suggestion**. People make the decision.

## 2. Request fields
| Field | Type / allowed values | Required | Where it comes from |
|---|---|---|---|
| `care_request_id` | string | no | CareRequest.id (returned unchanged) |
| `hours_per_shift` | number, 0 < x <= 24 | yes | CareRequest hours |
| `shift_type` | `day` / `night` / `overnight` | yes | CareRequest shifts |
| `care_complexity_score` | 1, 2, 3 (low, medium, high) | yes | derived from CareFile (see 4) |
| `medication_count` | integer 0 to 30 | yes | number of Medication rows |
| `specialized_skill_required` | 0 or 1 | yes | CareRequest required_skills |
| `urgency` | `standard` / `soon` / `urgent` | yes | CareRequest urgency field (add it to the request form, or send `standard` if the platform has none) |
| `area_tier` | `A` / `B` / `C` | yes | tier of the patient's area (see 4) |
| `caregiver_experience_years` | number >= 0 | no | CaregiverProfile (leave out if no caregiver yet) |
| `certification_count` | integer >= 0 | no | CaregiverProfile (leave out if no caregiver yet) |
| `proposed_rate` | number > 0 (EGP per shift) | no | family budget or caregiver offer; if sent, `signal` is returned |

## 3. Response fields
| Field | Meaning |
|---|---|
| `low`, `median`, `high` | suggested range, EGP per shift (integers, `low <= median <= high`) |
| `signal` | `below` / `within` / `above`, or `null` if no `proposed_rate` was sent |
| `drivers` | 3 short sentences explaining the main price factors (show them in the UI) |
| `notes` | warnings and assumptions (e.g. caregiver details assumed). Show them if not empty |
| `model_version` | store it with the result, for audit |
| `care_request_id` | echo of the request value |

## 4. Mapping decisions to agree on (platform team)
- **Area tier:** the platform maps the patient area to a tier A/B/C (the tier is used, not the exact area). The model was trained on these 25 areas only:

| Tier | Areas |
|---|---|
| A | Dokki, Heliopolis, Maadi, Mohandessin, Nasr City, New Cairo, Sheikh Zayed, Zamalek |
| B | 10th of Ramadan, 6th of October, Ain Shams, Alexandria East, Alexandria West, Faisal, Haram, Helwan, Ismailia, Mansoura, Shubra, Suez, Tanta, Zagazig |
| C | Beni Suef, Faiyum, Minya |

For any other area, the platform team must agree what to send (for example the tier of the closest area above).
- **Care complexity score (1 = low, 2 = medium, 3 = high):** the training data has only this final label, with no rule behind it. Options: (a) the family chooses a care level when creating the care file (simplest), or (b) the back end derives it from the care file (mobility, conditions, medications) with a rule the team agrees.
- **Skills:** `specialized_skill_required = 1` when the request needs any specialized skill.

## 5. When to call it
| Moment | Send | Use the answer for |
|---|---|---|
| Family creates a request | no caregiver fields | show the suggested range; add `proposed_rate` = budget to show the signal |
| Caregiver writes an offer | that caregiver's experience and certifications, `proposed_rate` = offer | show fee guidance and the signal |
| Family compares offers | same call per offer | show a signal badge next to each offer |

## 6. Errors
| Code | Meaning |
|---|---|
| 200 | OK |
| 422 | Invalid input (wrong value, out of range or missing field). The body lists the problem fields |
| 500 | Unexpected server error. Retry once, then show the request without guidance |

Fee guidance should never block the booking flow: if the service fails, continue without it.

## 7. Operations
- `GET /health` for the Docker health check.
- `GET /model-info` returns version, metrics and feature schema.
- Environment variable: `ARTIFACT_DIR` (default: `artifacts/` next to `src/`).
- Start-up loads the model once (a few seconds). Each request takes milliseconds.
- Interactive docs: `/docs`.

## 8. Example (Python)
```python
import requests
body = {"hours_per_shift": 8, "shift_type": "day", "care_complexity_score": 2, "medication_count": 3,
        "specialized_skill_required": 0, "urgency": "standard", "area_tier": "B", "proposed_rate": 650}
print(requests.post("http://fee-service:8003/price", json=body, timeout=5).json())
```

## 9. Changes
Any change to field names, units or the artifact files must be announced to the team before merging (feature schema version is in `/model-info`).
