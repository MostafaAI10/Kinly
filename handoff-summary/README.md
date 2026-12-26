# Kinly Care-History Handoff

A bilingual handoff API for dataset version 1.1.0. Python deterministically builds every section and
its evidence IDs, redacts common English/Arabic direct identifiers, and asks an OpenAI-compatible LLM
only to translate and lightly rephrase opaque text items. Python attaches evidence IDs and enforces
language, number, medication-name, and safety checks before returning a summary.

## Project structure

- `src/kinly_handoff/data.py`: reads the extracted dataset directory and checks its version.
- `src/kinly_handoff/service.py`: deterministically builds sections/evidence and validates each translation.
- `src/kinly_handoff/provider.py`: provider adapter; no API key is ever sent to the browser.
- `src/kinly_handoff/schemas.py`: strict response models (prompt `1.5.0`, schema `1.5.0`).
- `src/kinly_handoff/api.py`: FastAPI endpoint.
- `src/kinly_handoff/evaluation.py`: baselines, automatic metrics, resumable bilingual testing, and human-review export.
- `test_handoff.py` and `stress_cases.json`: network-free pytest coverage.

## Setup

Use Python 3.11 or newer. Set `KINLY_DATASET_PATH` to the extracted dataset directory; it must have
`metadata/data_card.json` declaring version `1.1.0`. The bundled upload dataset is at `..\..\..\datasets`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Set the provider and dataset settings in the server environment. `.env.example` is a blank template;
put real credentials in an untracked `.env.local` or secret manager. The app intentionally does not load
`.env` files implicitly:

```powershell
$env:LLM_API_KEY = "your-server-side-key"
$env:LLM_MODEL = "your-selected-model"
$env:LLM_BACKUP_MODEL = "optional-backup-model"
$env:LLM_BASE_URL = "https://your-provider.example/v1"
$env:LLM_TOTAL_TIMEOUT_SECONDS = "90"
$env:KINLY_DATASET_PATH = "..\..\..\datasets"
uvicorn kinly_handoff.api:app --app-dir src --reload
```

The provider must support OpenAI-compatible `POST /chat/completions`. Other OpenAI-compatible
providers receive strict JSON Schema `response_format`; Gemini's OpenAI-compatible endpoint receives
JSON-object mode because it does not reliably accept that schema wrapper. Pydantic and grounding
validation are enforced locally for both. On primary-model 429, 5xx, or timeout, the provider retries
within one `LLM_TOTAL_TIMEOUT_SECONDS` deadline (default 90 seconds, hard maximum 120) and then tries
optional `LLM_BACKUP_MODEL` if time remains. Non-rate-limit 4xx responses do not trigger model fallback.
The response's `model` lists the model ID(s) that returned output (comma-separated if item retries
used both), or `null` if neither model returned output;
`degraded` is true when a backup or code-built original-text fallback was needed. If both configured
models are unavailable because of rate limits, server errors, or timeouts, the API still returns 200
with original redacted text and `translated: false`. Provider
HTTP failures log only status, a sanitized body marker, and exception typeâ€”never credentials, request
headers, or note text. Never commit `.env` or `.env.local`; `.gitignore` excludes them.

## API

`POST /handoff/{care_file_id}` with JSON body `{"language":"ar","window":10}`.
`language` is `ar` or `en`; `window` defaults to 10 and is bounded from 1 to 30. An optional
`X-Request-ID` header is echoed; otherwise the service generates a request ID.
Items already in the requested language (after excluding preserved medication names) are kept
verbatim and are not sent to the LLM. Tablet-dose equivalences (`Ù‚Ø±Øµ ÙˆØ§Ø­Ø¯`/`1 tablet` and
`Ù‚Ø±ØµÙŠÙ†` or `Ù‚Ø±ØµØ§Ù†`/`2 tablets`) are normalized for quantity validation; different quantities still fail.

The response exposes `current_status`, `medication_changes`, `watch_items`,
`changes_since_last_visit`, `open_questions`, and unique `sources` at top level. Each section item is
`{"text": ..., "source_note_ids": [...], "date": "YYYY-MM-DD"|null, "translated": true|false, "translation_check": string|null}`.
Python fills the date from the latest cited source note; items without a source have a null date.
`translated: false` means a translation validation check failed after one item retry, so Python
returned that item's original redacted source text and records the failed check in `translation_check`.
Provider-failure fallbacks also name their `provider_*` check and set `degraded`.
Response metadata includes `notice`, nullable `model`, `degraded`, `generated_at`,
`request_id`, `prompt_version`, `schema_version`, and `older_notes_excluded`.

## Deterministic content and translation

Python, not the LLM, selects section contents and evidence. `current_status` uses the newest note for
each event type in the requested window. `watch_items` and `open_questions` use only those newest notes
whose `status_tag` is `needs_follow_up`. `medication_changes` uses medication records with status
`changed` or `discontinued`, and includes only records whose linked source note names that medication.
`changes_since_last_visit` compares latest-date notes to earlier notes of the same event type and is
`not recorded` when the latest notes do not explicitly indicate a change.

The LLM receives only a JSON list of `{"item_id": ..., "text": ...}`. It never receives section names,
note IDs, or medication-record IDs. It returns only translated `{item_id, text}` pairs; Python maps
those opaque item IDs to its prebuilt sections and source IDs. Each translated item is checked for
requested language, exact numeric-token preservation (Arabic-Indic digits are normalized for comparison),
exact medication-name preservation, and safety. The model is instructed to keep dates, times, and numbers
exactly as written, including digit style and time format.
An item that fails is retried once by itself; if that retry fails, the item falls back to its original
redacted note text and is marked `translated: false`. Failures log only the check name and opaque item ID.

Errors: 404 unknown care file; 403 missing consent; 502 non-rate-limit HTTP 4xx or invalid provider
output when no code fallback applies; 503 missing provider configuration or unavailable/wrong-version
dataset. Transient provider exhaustion uses the degraded response fallback described above.
When no notes exist, every section is `not recorded` / `ØºÙŠØ± Ù…Ø³Ø¬Ù„` and no
provider call is made. The inference reader loads only care files, visit notes and medication records;
it never reads `handoff_evaluations.csv`. It sends the latest `window` notes plus medication source
notes (deduplicated and ordered by `(visit_date, visit_note_id)`). Older notes outside those sets are
excluded; the response flags that exclusion.

## Integration and safety boundary

- This service does **not** implement authentication or case-level authorization. The backend must
  verify the caller is authorized for the care file before forwarding the request; do not expose this
  endpoint directly to the public internet.
- Consent is checked from the care file (`consent_flag == "1"`) before retrieval is sent to the model.
- Redaction covers common labeled names, titles, phones and address patterns in English and Arabic;
  it is not a guarantee of de-identification for arbitrary free text. Review redaction against the
  production note format before sending real patient information to an external provider.
- Keep the LLM key server-side and choose provider retention/training settings with the team.
- The profile is supplied only as context and the model is instructed not to make profile-based claims;
  rendered facts must be grounded in cited visit notes. The API cannot semantically prove that a cited
  note entails the sentence, so human review remains required.
- The summary supports, and does not replace, a direct handover. It must never be treated as medical
  advice or as a record that medication was administered unless the source says so.
- The dataset is synthetic and the `handoff_evaluations.csv` labels are not expert-reviewed. Report
  rubric outcomes as synthetic-data pipeline results, not clinical accuracy.

## Evaluation

The resumable test evaluation selects 20 care files from the test split using fixed seed `351` (the
current v1.1 split yields 15 Arabic-source and 5 English-source files). Each selected care file is run
in both requested output languages, Arabic and English, for 40 runs total. Evaluation disables both
model backup and original-text fallback: failed runs are recorded as failed and are retried on the next
invocation, while completed runs are skipped. A final `translated: false` validation fallback is a
completed result, recorded with its `translation_check` and included in `translated_false_by_check`
metrics. Provider errors and degraded outputs remain failed and are eligible for retry. It waits 2
seconds between provider requests by default.
Each completed response is saved under `evaluation_outputs/test_responses/`; the manifest prevents
mixing a different sample, window, model, prompt, or schema into the same run.

Automatic metrics include response success rate, `translated: false` rate, number-token preservation,
medication-name preservation, valid-source rate, and latency, overall and by language. Responses, both
extractive baselines, metrics, and per-care-file outputs are saved in `evaluation_outputs/`. The script
also writes `human_review.csv`, with source notes, Kinly summary, last-three-notes baseline, extractive
baseline, and blank `faithfulness_1_5`, `completeness_1_5`, `clarity_1_5`, `usefulness_1_5`, and
`hallucination_count` columns. The evaluator never fills these human scores and preserves them if the
CSV is regenerated during a resumed run.

For translation debugging, the diagnostic CLI samples only consented care files labeled
`validation` in `handoff_evaluations.csv`; it sends each selected file to the provider in Arabic
and English and never selects test-split files. Each rejected item (including a second-attempt
rejection) is appended as one JSON object per line with the check name, redacted source text, and
model translation. The default output, `evaluation_outputs/translation_diagnostics.jsonl`, is
covered by `.gitignore`; do not move it into a tracked location. The CLI prints progress and counts,
not note contents. `--count` is the number of distinct validation care files and `--delay-seconds`
controls spacing between requests.

Run from `D:\Projects\KINLY_upload\code\ai-services\handoff-summary`. The evaluation CLI accepts `--env-file .env` and loads it
silently; values already set in the process environment take precedence. `.env.example` contains blank
placeholders only. The test command uses a fake provider and does not require environment settings.

```powershell
.venv\Scripts\python.exe -m pytest -q test_handoff.py
.venv\Scripts\python.exe -m kinly_handoff.evaluation --phase test --env-file .env --window 10 --test-count 20 --seed 351 --delay-seconds 2
.venv\Scripts\python.exe -m kinly_handoff.diagnostics --env-file .env --count 5 --delay-seconds 2
```

To resume, rerun the exact evaluation command. Keep the prompt/model/window fixed after inspecting test
results; use a new output directory for a separately configured run. The optional validation phase can
still be run as `python -m kinly_handoff.evaluation --phase validation`, but the held-out bilingual test
command above uses its explicit window and does not consume a validation selection.

## Pytest

Tests use a fake provider and local temporary CSVs only; they do not call the LLM or need an API key.

```powershell
python -m pytest -q test_handoff.py
```

## Docker

Build the image from this directory, and mount the extracted dataset read-only. Put real provider
settings in an untracked `.env.local` in this service directory with `LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL`.

```powershell
docker build -t kinly-handoff:local .
docker run --rm -p 8000:8000 --env-file .env.local -e KINLY_DATASET_PATH=/data/Kinly-Datasets -v "D:/Projects/KINLY_upload/datasets:/data/Kinly-Datasets:ro" kinly-handoff:local
```

Open `http://localhost:8000/docs` for the API contract. The mounted dataset must be version 1.1.0.

## Dataset paths

`KINLY_DATASET_PATH` is required and may point to the extracted `Kinly-Datasets` folder or its
`KINLY_DATASET_PATH` is required and may point to the extracted dataset root or its `handoff` subfolder.
From this service directory, the bundled upload dataset root is `..\..\..\datasets`; `.env.example` leaves this setting blank, so set it explicitly as shown above.
