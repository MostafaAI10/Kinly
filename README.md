# Kinly - Trusted Home Care, Continuous Care Records

> An AI-powered home-care platform that connects families with verified caregivers and helps maintain continuity of care through shared, permission-controlled records.

**Project:** ML Graduation Project  
**Institution:** Elsewedy University of Technology  
**Date:** December 2026

---

## 1. Project Overview

Kinly is a bilingual (Arabic/English) web platform designed to connect families in Egypt who need professional home care for an elderly relative with verified nurses and caregivers.

Families create a care file for the person receiving care, publish care requests, review caregiver recommendations and offers, and manage bookings. Caregivers create professional profiles, respond to requests, and record visit updates. Each authorised visit contributes to a shared care history, helping the next caregiver understand the patient's recorded situation.

Three AI/ML capabilities support the platform:

1. **Caregiver Matching and Ranking** — ranks eligible caregivers for a care request and provides human-readable reasons.
2. **Care-History Handoff Summary** — turns recent care records and visit notes into a structured handoff summary.
3. **Fee Recommendation** — estimates a low, median, and high fee range and indicates whether an offer is below, within, or above that range.

The project target is a complete MVP with documented datasets, preprocessing, trained and evaluated models, REST APIs, and an integrated bilingual web application.

> **Important:** MVP data is synthetic. The system provides decision support, not medical diagnosis or treatment advice. Final decisions remain with people.

---

## 2. Team & Responsibilities

The following table is the agreed task allocation for implementation.

| Team member | Role | Main responsibilities | Expected deliverables |
|---|---|---|---|
| **Mostafa Abdelhamed** | **Team Lead — Caregiver Matching and Ranking** | Lead project coordination and own the caregiver matching/ranking feature. Build the data preparation and feature pipeline for matching, establish a baseline, train and evaluate the ranking model, generate explainable match reasons, save/version all required model artifacts, and deploy the matching model as an API. Coordinate integration requirements with the platform team. | Matching dataset/preprocessing code; baseline and trained ranker; evaluation results (including NDCG@k and precision@k); explainability output; versioned model artifacts; API service and documentation; integration notes. |
| **Nayra Ahmed** | **Care-History Handoff Summary** | Own the handoff-summary system and its supporting components. Build the retrieval, identifier-redaction, LLM generation, structured-output validation, and rendering pipeline. Evaluate summary completeness and faithfulness, save any required prompts/configuration/schema or other reusable artifacts, and deploy the feature as an API. | Handoff pipeline; redaction and validation components; output schema and prompt/configuration artifacts; evaluation rubric/results; API service and documentation; integration notes. |
| **Omar Nasr** | **Fee Recommendation** | Own the fee recommendation system. Prepare the fee dataset and features, implement an area-median baseline, train and evaluate the regression model that predicts a low/median/high range, explain important pricing drivers, save/version model artifacts, and deploy the model as an API. | Fee dataset/preprocessing code; baseline and trained model; evaluation results (including MAE and interval coverage); SHAP driver output; versioned model artifacts; API service and documentation; integration notes. |
| **Momen Ayman** | **Platform Development — Front End, Back End, Database & Docker** | Work with Steven on the complete platform foundation: front-end implementation, system/business logic, database design and integration, Docker configuration, and preparation of the back end for the three AI/ML APIs and their artifacts. | Front-end and platform components; database schema/migrations; back-end integration points; Docker configuration; integration and test documentation. |
| **Steven Wael** | **Platform Development — Front End, Back End, Database & Docker** | Work with Momen on the complete platform foundation: front-end implementation, system/business logic, database design and integration, Docker configuration, and preparation of the back end for the three AI/ML APIs and their artifacts. | Front-end and platform components; database schema/migrations; back-end integration points; Docker configuration; integration and test documentation. |

### Shared responsibilities

- All five members contribute to testing, documentation, issue resolution, and the final demonstration.
- Each feature owner is responsible for delivering a working, documented API and the artifacts/configuration needed to run it.
- Momen and Steven own integration into the complete application; feature owners support integration and fix issues in their respective services.
- API contracts, request/response schemas, environment variables, ports, and artifact locations should be agreed upon before integration.
- Changes that affect another member's API, data schema, or integration contract should be communicated to the team before they are merged.

---

## 3. Product Scope

### Core platform features

- Authentication and role-based access control.
- Caregiver registration, profile management, and administrator verification workflow.
- Care-file management, including care needs and medication schedules.
- Care-request creation and caregiver search.
- Offers, booking management, and in-app messaging.
- Visit logging and a chronological care-history timeline.
- Family ratings and caregiver reviews.
- In-app notifications.
- Administrator console for verification and moderation.

### AI/ML features

| Feature | Purpose | Main output |
|---|---|---|
| Caregiver Matching and Ranking | Identify suitable caregivers for a request after eligibility filtering. | Ranked caregiver list, scores, and understandable reasons. |
| Care-History Handoff Summary | Help an authorised incoming caregiver review recent recorded care information. | Structured summary with references to source note IDs. |
| Fee Recommendation | Provide a pricing reference for the requested care. | Low, median, and high estimates plus a below/within/above signal. |

### Stretch features (only if time permits)

- Red-flag detection in visit notes.
- Free-text intake assistant for care-file fields.
- Cancellation or no-show prediction.
- OCR assistance for administrator verification.

### Out of scope for the MVP

- Real payment processing.
- Automatic verification against official syndicate or civil registries.
- Medical diagnosis, treatment recommendations, or emergency response.
- Native mobile applications (the web application should be responsive/mobile-first).

---

## 4. AI/ML Workstream Details

### 4.1 Caregiver Matching and Ranking — Mostafa Abdelhamed

**Proposed pipeline**

1. Apply hard eligibility filters: caregiver verification status, availability for requested dates, and maximum distance.
2. Calculate request–caregiver features.
3. Score eligible candidates using a learning-to-rank model.
4. Return ranked candidates with human-readable explanations.

**Candidate features**

- Specialty/required-skill coverage.
- Distance between patient and caregiver areas.
- Availability overlap.
- Caregiver fee relative to the request budget.
- Years of experience.
- Similarity between the care need and caregiver past cases.
- Rating and response rate, when available.
- Language fit.

**Model and evaluation direction**

- Candidate rankers: LightGBM LambdaRank or XGBoost `rank:ndcg`.
- Compare against a transparent weighted rule-based baseline.
- Evaluate using NDCG@k and precision@k on held-out requests.
- Where possible, report results on an independently labelled subset.
- Use SHAP contributions to produce concise recommendation reasons.
- Include a rule-based fallback for cold-start situations.

**Required handoff to the platform team**

- Versioned model artifact(s) and matching preprocessing/feature code.
- Exact feature names, types, ordering, and validation rules.
- Inference API contract and example request/response.
- Model version and loading instructions.
- Evaluation report and known limitations.

### 4.2 Care-History Handoff Summary — Nayra Ahmed

**Proposed pipeline**

1. Retrieve the care need, current medication list, and a configurable window of recent visit notes.
2. Remove or pseudonymise direct identifiers before sending content to an external LLM.
3. Generate a structured summary.
4. Validate the output schema and verify every referenced note ID.
5. Fill missing information with `not recorded` rather than guessing.
6. Return the summary in the requested language with links/references to source notes.

**Required summary fields**

- Current status.
- Medication changes.
- Things to watch.
- Changes since the last visit.
- Open questions.
- Source note IDs.

**Rules and evaluation**

- The summary must be grounded only in logged information.
- It must not provide medical advice.
- It must display a notice that it supports, but does not replace, direct handover.
- Compare against showing the last three notes unchanged and a simple extractive summary.
- Evaluate completeness, faithfulness, clarity, usefulness, hallucination count, and the share of statements with valid source references.

**Required handoff to the platform team**

- API service and request/response schema.
- Prompt/configuration and output schema versions.
- Redaction and validation implementation.
- Required environment variables (with secrets kept out of source control).
- Example responses, evaluation results, and operational limitations.

### 4.3 Fee Recommendation — Omar Nasr

**Proposed pipeline**

1. Prepare request and caregiver pricing features.
2. Establish a baseline using the median rate by area.
3. Train a gradient-boosted regression model with quantile outputs.
4. Predict low, median, and high fee estimates.
5. Compare a request or offer against the predicted interval and return a signal.

**Candidate features**

- Requested hours and shift type (day/night).
- Care complexity (mobility support, medication count, condition category, specialised skills).
- Area tier.
- Caregiver experience and certifications.
- Urgency.

**Model and evaluation direction**

- Example approach: LightGBM with quantile objectives.
- Evaluate MAE against the area-median baseline and measure predicted interval coverage.
- Use SHAP to show the main factors behind the recommendation.
- Return currency as EGP.
- Clearly communicate that the estimate is guidance, not a binding price.

**Required handoff to the platform team**

- Versioned model artifact(s) and preprocessing/feature code.
- Feature definitions and validation rules.
- Inference API contract and example request/response.
- Model version and loading instructions.
- Evaluation report and known limitations.

---

## 5. Platform Architecture & Integration

The proposed architecture uses the web client as the presentation layer and a server-side API as the trusted integration layer. The browser should not access model files, private storage, databases, or external LLM credentials directly.

### Proposed technology stack

| Layer | Proposed technology | Notes |
|---|---|---|
| Front end | React (Vite or Next.js), Tailwind CSS | Responsive, Arabic/English, including RTL support. |
| Back end | Python FastAPI | Main application API and/or integration gateway. |
| ML | scikit-learn, LightGBM or XGBoost, SHAP, sentence embeddings | Load versioned model artifacts on service startup. |
| Handoff LLM | External LLM API | Call from the server only; never expose API keys in the browser. |
| Database | PostgreSQL | Relational application data and audit log. |
| File storage | Private S3-compatible storage | Verification documents must not be public. |
| Authentication | JWT or session cookies | Role-based and case-based access control. |
| Deployment | Docker | Reproducible local and deployment environments. |

*The report describes this stack as proposed and subject to team confirmation. Record any final technology choices in the repository documentation.*

### Integration flow

1. The web client sends requests to the platform API over HTTPS.
2. The platform API authenticates the user and checks role, case authorisation, and access period.
3. The platform API retrieves the required application data.
4. It calls the relevant matching, handoff, or fee API.
5. The AI/ML service returns validated JSON.
6. The platform API returns the result to the client and records relevant audit/usage information.

### AI/ML API contracts

The following routes align with the project report. The individual feature owners should publish the final schemas and service URLs before integration.

| Feature owner | Suggested endpoint | Purpose |
|---|---|---|
| Mostafa Abdelhamed | `POST /match` | Receive a care request and return ranked caregiver candidates with scores and reasons. |
| Nayra Ahmed | `POST /handoff/{care_file_id}` | Generate a structured handoff for an authorised care file. |
| Omar Nasr | `POST /price` | Receive care-request details and return a fee range and pricing signal. |

**Example contracts from the project specification**

```http
POST /match
{
  "care_request_id": "...",
  "top_n": 10
}
```

```json
{
  "model_version": "...",
  "results": [
    {
      "caregiver_id": "...",
      "score": 0.0,
      "reasons": ["...", "..."]
    }
  ]
}
```

```http
POST /handoff/{care_file_id}
{
  "language": "ar",
  "window": 10
}
```

```json
{
  "current_status": [],
  "medication_changes": [],
  "watch_items": [],
  "changes_since_last_visit": [],
  "open_questions": [],
  "sources": ["note_id"]
}
```

```http
POST /price
{
  "care_request_id": "..."
}
```

```json
{
  "low": 0,
  "median": 0,
  "high": 0,
  "currency": "EGP",
  "signal": "below | within | above",
  "drivers": []
}
```

These are integration examples, not a substitute for the final OpenAPI specifications. Owners must document required fields, optional fields, error responses, authentication expectations, and versioning.

---

## 6. Data & Model Artifact Standards

### Dataset ownership and location

All team-owned synthetic datasets are maintained in a dedicated Git branch named **`Datasets`**. Each AI/ML owner should use the CSV files listed below as the starting dataset for their feature. The folder names and filenames are case-sensitive and should remain consistent so that preprocessing scripts and integrations can reference them reliably.

| Owner | AI/ML feature | Dataset directory in the `Datasets` branch | CSV files to use |
|---|---|---|---|
| **Mostafa Abdelhamed** | Caregiver Matching and Ranking | `matching/` | `caregivers.csv`, `care_requests.csv`, `matching_pairs.csv` |
| **Nayra Ahmed** | Care-History Handoff Summary | `handoff/` | `care_files.csv`, `visit_notes.csv`, `medication_records.csv`, `handoff_evaluations.csv` |
| **Omar Nasr** | Fee Recommendation | `fee_recommendation/` | `fee_requests.csv`, `area_pricing.csv`, `caregiver_pricing_history.csv` |

**Where to find the files**

After switching to the **`Datasets`** branch, open the relevant directory:

```text
Datasets branch
├── matching/
│   ├── caregivers.csv
│   ├── care_requests.csv
│   └── matching_pairs.csv
│
├── handoff/
│   ├── care_files.csv
│   ├── visit_notes.csv
│   ├── medication_records.csv
│   └── handoff_evaluations.csv
│
└── fee_recommendation/
    ├── fee_requests.csv
    ├── area_pricing.csv
    └── caregiver_pricing_history.csv
```

**Dataset usage notes**

- **Mostafa:** Use `matching_pairs.csv` as the main candidate-pair table for ranking experiments. Join it to `care_requests.csv` using `request_id` and to `caregivers.csv` using `caregiver_id`. Apply the hard eligibility filters before ranking. Keep all candidate pairs belonging to the same request in the same data split.
- **Nayra:** Use `care_files.csv` as the care-file context, `visit_notes.csv` as the source of visit history, and `medication_records.csv` for the recorded medication context. Use `handoff_evaluations.csv` as a synthetic evaluation reference only; its rubric values are not expert-reviewed annotations. Preserve and validate source note IDs in generated summaries.
- **Omar:** Use `fee_requests.csv` as the primary model dataset and prediction target source. Use `area_pricing.csv` for the synthetic area-median baseline and `caregiver_pricing_history.csv` for additional pricing context. All fee values are synthetic EGP estimates, not verified market prices.
- **Momen Ayman and Steven Wael:** Use the same branch when synthetic seed data is needed for database setup, API integration, and end-to-end testing. They do not need to duplicate the AI/ML owners' datasets in separate folders.

**Collaboration rules**

- Treat the `Datasets` branch as the shared source of truth for the released dataset version.
- Do not silently rename columns, IDs, or files. Discuss schema changes with the relevant feature owner and update `metadata/schema_dictionary.json`.
- Keep generated data synthetic. Never add real patient, caregiver, identity, or private pricing records to this branch.
- Record any dataset changes, generation seed, and version updates in the dataset documentation. Each feature owner should pin the dataset version used for experiments and report results against that version.

- Use synthetic data for development, training, and demonstrations. Do not use real patient information.
- The shared AI/ML CSV datasets are stored in the dedicated Git branch named `Datasets`; see the dataset ownership table above for each owner's exact files and paths.
- Keep a reproducible data-generation process with a fixed random seed and a data card documenting assumptions.
- Clean and validate generated records; standardise area, skill, and condition representations.
- Normalise Arabic text (including diacritics and letter variants) and handle mixed Arabic/English notes.
- Split training, validation, and test sets by request or care file—not by individual rows—to reduce data leakage.
- Store model artifacts with clear names and version identifiers.
- Keep preprocessing code, feature definitions, and inference code compatible with the saved model.
- Include a short README in each AI feature folder describing how to install dependencies, load artifacts, run inference, and start the API.
- Do not commit secrets, private credentials, or real identity documents.

Suggested artifact metadata:

| Metadata | Description |
|---|---|
| Model/service name | Matching, handoff, or fee recommendation. |
| Version | Explicit version identifier. |
| Training data version | Dataset version and data-card reference. |
| Feature/schema version | Input feature definitions and schema version. |
| Created date | Artifact creation date. |
| Evaluation | Metrics and baseline comparison. |
| Runtime requirements | Python/runtime and dependency versions. |

---

## 7. Suggested Repository Structure

The exact layout can be adapted to the team's implementation, but keep ownership boundaries and integration points clear.

```text
kinly/
├── README.md
├── .env.example
├── docker-compose.yml
├── docs/
│   ├── architecture.md
│   ├── api-contracts/
│   └── integration-guide.md
├── frontend/
│   └── ...
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── models/
│   │   ├── services/
│   │   └── ...
│   └── ...
├── ai-services/
│   ├── caregiver-matching/       # Mostafa Abdelhamed
│   │   ├── data/
│   │   ├── notebooks/
│   │   ├── src/
│   │   ├── artifacts/
│   │   ├── tests/
│   │   └── README.md
│   ├── handoff-summary/          # Nayra Ahmed
│   │   ├── prompts/
│   │   ├── schemas/
│   │   ├── src/
│   │   ├── tests/
│   │   └── README.md
│   └── fee-recommendation/       # Omar Nasr
│       ├── data/
│       ├── notebooks/
│       ├── src/
│       ├── artifacts/
│       ├── tests/
│       └── README.md
├── database/
│   ├── migrations/
│   └── seeds/
└── docker/
    └── ...
```

---

## 8. Suggested Development Sequence

| Phase | Main work | Primary owners |
|---|---|---|
| 0. Foundation | Confirm requirements, repository structure, schemas, API contracts, and interface wireframes. | Mostafa, Momen, Steven; all members review |
| 1. Data | Synthetic data generation, data cards, preprocessing, domain review, and baselines. | Mostafa, Nayra, Omar |
| 2. Core platform | Authentication, profiles, verification, care files, requests, offers, bookings, and visit logging. | Momen, Steven |
| 3. AI/ML development | Build, train, evaluate, document, and expose the three AI/ML features. | Mostafa, Nayra, Omar |
| 4. Integration | Connect AI APIs to platform logic and UI; complete feedback loop and admin console. | Momen, Steven, with all AI owners |
| 5. Hardening | Security review, tests, performance checks, bug fixing, and end-to-end scenarios. | All five |
| 6. Delivery | Final report, documentation, demo script, and presentation. | All five |

---

## 9. Security, Privacy & Responsible Use

Kinly handles care-related information, so privacy and access control are core requirements.

- Enforce role-based, case-based, and time-limited access to care files.
- Record consent before patient information is shared.
- Log access to care files and sensitive records.
- Use HTTPS, server-side input validation, password hashing, and rate limiting.
- Store secrets in environment variables or an appropriate secrets manager.
- Keep caregiver verification images in private encrypted storage and expose them only to authorised administrators through short-lived signed URLs.
- Never show verification documents to families; families should see only the verification status.
- Remove direct identifiers (such as names, phone numbers, and exact addresses) before sending notes to an external LLM.
- Use fake/sample identity images only in development and demo environments.
- Review applicable requirements of Egypt's Personal Data Protection Law (Law No. 151 of 2020) with an official or legal source.

**Responsible AI requirements**

- ML outputs are suggestions; users make the decisions.
- Matching should provide understandable reasons.
- Handoff summaries must cite source note IDs, use `not recorded` for missing information, and never invent facts.
- Handoff summaries must not be presented as medical advice or as a replacement for direct caregiver handover.
- Fee estimates are guidance, not binding prices.
- Clearly disclose that models are trained and evaluated using synthetic data and do not demonstrate proven real-world performance.

---

## 10. Testing & Evaluation

| Component | Evaluation | Baseline / reference |
|---|---|---|
| Matching | NDCG@k, precision@k, and an independently expert-labelled subset where available. | Transparent rule-based scoring. |
| Handoff | Completeness, faithfulness, clarity, usefulness, hallucination count, and valid source-reference rate. | Last-N notes and extractive summary. |
| Fee recommendation | MAE, predicted interval coverage, and SHAP drivers. | Median rate by area. |
| Complete system | API latency, automated test coverage, security checks, and end-to-end demo scenarios. | Project acceptance criteria. |

Set numerical success targets after measuring the baselines; do not report target values as achieved results before testing.

---

## 11. Getting Started

The final installation commands depend on the team's confirmed stack and Docker configuration. Once the initial implementation is merged:

1. Clone the repository.
2. Copy `.env.example` to `.env` and fill in local development values. Never commit `.env`.
3. Build and start the services using the repository's Docker Compose configuration.
4. Apply database migrations and load synthetic seed data.
5. Start or verify the three AI/ML APIs and confirm that their artifacts/configuration are available.
6. Run automated tests and verify the end-to-end user flows.

The team should add the exact commands, required environment variables, service ports, API documentation URLs, and demo credentials (synthetic accounts only) here when the implementation is ready.

---

## 12. Definition of Done

A feature is ready for integration when:

- [ ] Its code and dependencies are documented.
- [ ] Its input and output schemas are agreed and versioned.
- [ ] Its preprocessing and inference logic are reproducible.
- [ ] Required model artifacts/configuration are saved and load successfully.
- [ ] Its API starts successfully and returns validated responses.
- [ ] Unit tests and representative example requests pass.
- [ ] Evaluation results and limitations are documented.
- [ ] No secrets or real patient/identity data are included.
- [ ] The platform team has an integration example and can call the feature.
- [ ] The integrated feature is covered by an end-to-end test.

---

## 13. Project Members

| Name | Student ID |
|---|---:|
| Mostafa Abdelhamed | `240101077` |
| Momen Ayman | `240100371` |
| Nayra Ahmed | `240103182` |
| Omar Nasr | `240102682` |
| Steven Wael | `240102586` |

---

## 14. Project Reference

This README is based on the **Kinly - Trusted Home Care, Continuous Care Records** ML Graduation Project report (Elsewedy University of Technology, December 2026), with the implementation responsibilities updated to reflect the team's agreed task allocation.

---

<p align="center">
  <strong>Kinly</strong><br/>
  Trusted Home Care, Continuous Care Records
</p>
