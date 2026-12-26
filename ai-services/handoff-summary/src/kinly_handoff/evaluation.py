"""Offline rubric-support evaluation; inference code never imports this module."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import re
import time
from collections import defaultdict
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from .data import HandoffRepository
from .provider import OpenAICompatibleProvider, ProviderUnavailableError
from .schemas import HandoffClaim, HandoffSummary, NOT_RECORDED_EN, PROMPT_VERSION, SCHEMA_VERSION
from .service import HandoffService

WINDOW_CANDIDATES = (3, 5, 10)
SECTIONS = (
    "current_status",
    "medication_changes",
    "watch_items",
    "changes_since_last_visit",
    "open_questions",
)
DEFAULT_TEST_COUNT = 20
DEFAULT_TEST_SEED = 351
DEFAULT_REQUEST_DELAY_SECONDS = 2.0
_NUMBER_TOKEN = re.compile(r"(?<![\w])\d+(?:[.,:/-]\d+)*(?![\w])")
_DIGIT_TRANSLATION = str.maketrans(
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
    "\u06F0\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9",
    "01234567890123456789",
)


def last_three_notes(context) -> HandoffSummary:
    """Baseline A: pass through the three latest notes without generated paraphrase."""
    window_ids = set(context.window_note_ids)
    notes = [note for note in context.notes if not window_ids or note["visit_note_id"] in window_ids]
    notes = sorted(notes, key=lambda row: (row["visit_date"], row["visit_note_id"]))[-3:]
    claims = [
        HandoffClaim(
            text=note["note_text"],
            source_note_ids=[note["visit_note_id"]],
            date=note.get("visit_date") or None,
        )
        for note in notes
        if note.get("note_text", "").strip()
    ]
    return HandoffSummary(current_status=claims or [HandoffClaim(text=NOT_RECORDED_EN)])


def extractive_summary(context) -> HandoffSummary:
    """Baseline B: select up to five original sentences using a fixed care-keyword score."""
    keywords = re.compile(
        r"(?i)medicat|dose|miss|fall|pain|sleep|mobility|change|follow.?up|"
        r"دواء|جرعة|نسي|سقط|ألم|نوم|حركة|تغير|متابعة"
    )
    candidates: list[tuple[int, str, str]] = []
    window_ids = set(context.window_note_ids)
    notes = [note for note in context.notes if not window_ids or note["visit_note_id"] in window_ids]
    for note in notes:
        for sentence in re.split(r"(?<=[.!؟])\s+|\n+", note.get("note_text", "")):
            sentence = sentence.strip()
            if sentence:
                candidates.append((len(keywords.findall(sentence)), sentence, note["visit_note_id"]))
    candidates.sort(key=lambda item: (-item[0], item[2], item[1]))
    selected = candidates[:5]
    note_dates = {note["visit_note_id"]: note.get("visit_date") or None for note in notes}
    claims = [
        HandoffClaim(text=text, source_note_ids=[note_id], date=note_dates.get(note_id))
        for _, text, note_id in selected
    ]
    return HandoffSummary(current_status=claims or [HandoffClaim(text=NOT_RECORDED_EN)])


def _expected_ids(row: dict[str, str]) -> set[str]:
    return {value for value in row.get("source_note_ids", "").split(";") if value}


def _summarize(summary: HandoffSummary) -> tuple[list[str], list[str]]:
    cited = [
        note_id
        for section in SECTIONS
        for claim in getattr(summary, section)
        for note_id in claim.source_note_ids
    ]
    return cited, list(dict.fromkeys(cited))


def _score_row(row: dict[str, str], summary: HandoffSummary, context) -> dict:
    cited, unique_cited = _summarize(summary)
    allowed = {note["visit_note_id"] for note in context.notes}
    expected = _expected_ids(row)
    valid_count = sum(note_id in allowed for note_id in cited)
    return {
        "care_file_id": row["care_file_id"],
        "split": row["split"],
        "valid_source_count": valid_count,
        "source_count": len(cited),
        "valid_source_rate": valid_count / len(cited) if cited else None,
        "expected_source_count": len(expected),
        "covered_source_count": len(expected & set(unique_cited)),
        "fact_coverage": len(expected & set(unique_cited)) / len(expected) if expected else None,
        "fact_coverage_by_source_note_id": [
            {"source_note_id": note_id, "covered": note_id in unique_cited}
            for note_id in sorted(expected)
        ],
        "review_status": row.get("review_status", "unknown"),
    }


def _claims(summary: HandoffSummary) -> list[HandoffClaim]:
    return [claim for section in SECTIONS for claim in getattr(summary, section)]


def _has_provider_error_fallback(result: dict) -> bool:
    """Identify completed records that carry an explicit provider failure or degradation."""
    if result.get("status") != "completed":
        return False
    summary = result.get("summary")
    if isinstance(summary, dict):
        claims = [
            claim
            for section in SECTIONS
            for claim in summary.get(section, [])
            if isinstance(claim, dict)
        ]
        if any(
            isinstance(claim.get("translation_check"), str)
            and claim["translation_check"].startswith("provider_")
            for claim in claims
        ):
            return True
        # A false translation with a validation check is a completed result,
        # even when older code marked any original-text fallback as degraded.
        if any(claim.get("translated") is False for claim in claims):
            return False
    return bool(result.get("degraded"))


def _preservation_metrics(summary: HandoffSummary, context) -> dict[str, float | int | None]:
    """Compare returned tokens/names with the notes cited by each returned claim."""
    note_by_id = {note["visit_note_id"]: note for note in context.notes}
    known_medications = [
        row.get("medication_label", "").strip()
        for row in context.medications
        if row.get("medication_label", "").strip()
    ]
    number_expected: list[str] = []
    number_actual: list[str] = []
    names_expected: list[str] = []
    names_actual: list[str] = []
    for claim in _claims(summary):
        cited = [note_by_id[note_id] for note_id in claim.source_note_ids if note_id in note_by_id]
        source_text = " ".join(
            note.get("note_text", "").strip() or note.get("tasks_completed", "").strip()
            for note in cited
        )
        expected_numbers = _NUMBER_TOKEN.findall(source_text.translate(_DIGIT_TRANSLATION))
        actual_numbers = _NUMBER_TOKEN.findall(claim.text.translate(_DIGIT_TRANSLATION))
        number_expected.extend(expected_numbers)
        number_actual.extend(actual_numbers)

        for label in known_medications:
            expected_count = len(re.findall(re.escape(label), source_text, flags=re.IGNORECASE))
            names_expected.extend([label] * expected_count)
        for label in known_medications:
            actual_count = len(re.findall(re.escape(label), claim.text, flags=re.IGNORECASE))
            names_actual.extend([label] * actual_count)

    def rate(expected: list[str], actual: list[str]) -> float | None:
        if not expected and not actual:
            return None
        expected_counts = Counter(expected)
        actual_counts = Counter(actual)
        matching = sum((expected_counts & actual_counts).values())
        return matching / max(len(expected), len(actual), 1)

    return {
        "number_token_count": len(number_expected),
        "number_preservation_rate": rate(number_expected, number_actual),
        "medication_name_count": len(names_expected),
        "medication_name_preservation_rate": rate(names_expected, names_actual),
    }


def _evaluation_language(context) -> str:
    notes = sorted(context.notes, key=lambda row: (row.get("visit_date", ""), row.get("visit_note_id", "")))
    language = notes[-1].get("language", "en").strip().casefold() if notes else "en"
    return "ar" if language.startswith("ar") else "en"


def select_bilingual_test_rows(
    repository: HandoffRepository,
    rows: list[dict[str, str]],
    *,
    count: int = DEFAULT_TEST_COUNT,
    seed: int = DEFAULT_TEST_SEED,
) -> list[dict[str, str]]:
    """Choose a stable, balanced Arabic/English sample from the held-out test split."""
    if count <= 0:
        raise ValueError("test count must be positive")
    candidates: dict[str, list[dict[str, str]]] = {"ar": [], "en": []}
    seen: set[str] = set()
    for row in sorted((row for row in rows if row.get("split") == "test"), key=lambda item: item["care_file_id"]):
        care_file_id = row["care_file_id"]
        if care_file_id in seen:
            continue
        seen.add(care_file_id)
        context = repository.get_context(care_file_id, 30)
        if context is not None:
            candidates[_evaluation_language(context)].append(row)
    available = sum(len(items) for items in candidates.values())
    if available < count:
        raise ValueError(f"test split has {available} care files; {count} were requested")
    populated = {language: items for language, items in candidates.items() if items}
    if len(populated) < 2 or count < 2:
        raise ValueError("test split must contain both Arabic and English care files")
    exact = {language: count * len(items) / available for language, items in populated.items()}
    allocation = {language: int(value) for language, value in exact.items()}
    remaining = count - sum(allocation.values())
    for language in sorted(populated, key=lambda lang: (-(exact[lang] - allocation[lang]), lang))[:remaining]:
        allocation[language] += 1
    for language in populated:
        if allocation[language] == 0:
            donor = max(allocation, key=allocation.get)
            allocation[donor] -= 1
            allocation[language] = 1
    rng = random.Random(seed)
    selected = [
        (language, row)
        for language, items in populated.items()
        for row in rng.sample(items, allocation[language])
    ]
    return [row for _, row in sorted(selected, key=lambda item: (item[0], item[1]["care_file_id"]))]


def _aggregate(model_name: str, split: str, records: list[dict]) -> dict:
    valid_rates = [record["valid_source_rate"] for record in records if record["valid_source_rate"] is not None]
    coverage_rates = [record["fact_coverage"] for record in records if record["fact_coverage"] is not None]
    return {
        "model_or_baseline": model_name,
        "split": split,
        "care_file_count": len(records),
        "valid_source_rate": mean(valid_rates) if valid_rates else None,
        "fact_coverage": mean(coverage_rates) if coverage_rates else None,
        "by_care_file": records,
        "human_scoring_required": ["faithfulness", "clarity", "usefulness"],
        "warning": "Automated targets are synthetic and not expert reviewed.",
    }


def _load_evaluation_rows(repository: HandoffRepository) -> list[dict[str, str]]:
    path = repository.data_dir / "handoff_evaluations.csv"
    if not path.is_file():
        raise FileNotFoundError("Evaluation requires handoff_evaluations.csv")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    split_by_care_file: dict[str, str] = {}
    for row in rows:
        care_file_id = row["care_file_id"]
        prior_split = split_by_care_file.setdefault(care_file_id, row["split"])
        if prior_split != row["split"]:
            raise ValueError(f"Care file {care_file_id} appears in multiple evaluation splits")
    return rows


def _evaluate_baselines(repository, rows, split: str, window: int) -> list[dict]:
    reports = []
    for name, baseline in (("last_3_notes", last_three_notes), ("extractive", extractive_summary)):
        records = []
        for row in rows:
            if row["split"] != split:
                continue
            context = repository.get_context(row["care_file_id"], window)
            if context is None:
                continue
            records.append(_score_row(row, baseline(context), context))
        reports.append(_aggregate(name, split, records))
    return reports


def _evaluate_model(repository, rows, split: str, window: int, service: HandoffService) -> dict:
    records = []
    for row in rows:
        if row["split"] != split:
            continue
        context = repository.get_context(row["care_file_id"], window)
        if context is None:
            continue
        language = "ar" if context.notes and context.notes[-1].get("language") == "ar" else "en"
        summary, _, _, _ = service.generate(row["care_file_id"], language, window)
        records.append(_score_row(row, summary, context))
    return _aggregate("llm", split, records)


def run_validation(repository, rows, service: HandoffService) -> dict:
    candidates = []
    for window in WINDOW_CANDIDATES:
        report = _evaluate_model(repository, rows, "validation", window, service)
        candidates.append({"window": window, "fact_coverage": report["fact_coverage"], "report": report})
    chosen = max(
        candidates,
        key=lambda item: (
            item["fact_coverage"] if item["fact_coverage"] is not None else -1,
            -item["window"],
        ),
    )
    selected_window = chosen["window"]
    baselines = _evaluate_baselines(repository, rows, "validation", selected_window)
    return {
        "selected_window": selected_window,
        "selection_metric": "validation mean fact_coverage; smaller window wins ties",
        "candidate_windows": candidates,
        "baselines": baselines,
    }


def _atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _human_review_row(repository, care_file_id: str, window: int, result: dict) -> dict[str, str]:
    context = repository.get_context(care_file_id, window)
    if context is None:
        raise ValueError(f"Care file disappeared from dataset: {care_file_id}")
    source_notes = [
        {
            "visit_note_id": note.get("visit_note_id", ""),
            "visit_date": note.get("visit_date", ""),
            "event_type": note.get("event_type", ""),
            "note_text": note.get("note_text", ""),
        }
        for note in context.notes
    ]
    return {
        "care_file_id": care_file_id,
        "language": result["language"],
        "source_notes_json": json.dumps(source_notes, ensure_ascii=False),
        "kinly_summary_json": json.dumps(result["summary"], ensure_ascii=False),
        "last_3_notes_baseline_json": json.dumps(result["last_3_notes_baseline"], ensure_ascii=False),
        "extractive_baseline_json": json.dumps(result["extractive_baseline"], ensure_ascii=False),
        "faithfulness_1_5": "",
        "completeness_1_5": "",
        "clarity_1_5": "",
        "usefulness_1_5": "",
        "hallucination_count": "",
    }


def _write_human_review_csv(repository, completed: list[dict], output_dir: Path, window: int) -> Path:
    path = output_dir / "human_review.csv"
    score_fields = (
        "faithfulness_1_5",
        "completeness_1_5",
        "clarity_1_5",
        "usefulness_1_5",
        "hallucination_count",
    )
    prior_scores: dict[tuple[str, str], dict[str, str]] = {}
    if path.is_file():
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            prior_scores = {
                (row["care_file_id"], row.get("language", "")): {
                    field: row.get(field, "") for field in score_fields
                }
                for row in csv.DictReader(stream)
                if row.get("care_file_id")
            }
    fields = [
        "care_file_id",
        "language",
        "source_notes_json",
        "kinly_summary_json",
        "last_3_notes_baseline_json",
        "extractive_baseline_json",
        *score_fields,
    ]
    rows = []
    for result in sorted(completed, key=lambda item: item["care_file_id"]):
        review_row = _human_review_row(repository, result["care_file_id"], window, result)
        score_key = (result["care_file_id"], result["language"])
        for field, value in prior_scores.get(score_key, {}).items():
            review_row[field] = value
        rows.append(review_row)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)
    return path


def run_bilingual_test(
    repository: HandoffRepository,
    rows: list[dict[str, str]],
    service: HandoffService,
    output_dir: Path,
    *,
    window: int,
    count: int = DEFAULT_TEST_COUNT,
    seed: int = DEFAULT_TEST_SEED,
    delay_seconds: float = DEFAULT_REQUEST_DELAY_SECONDS,
) -> dict:
    """Run/resume the fixed-seed bilingual test sample and retain every completed response."""
    if not math.isfinite(delay_seconds) or not 0 <= delay_seconds <= 60:
        raise ValueError("request delay must be between 0 and 60 seconds")
    selected_rows = select_bilingual_test_rows(repository, rows, count=count, seed=seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    response_dir = output_dir / "test_responses"
    response_dir.mkdir(parents=True, exist_ok=True)
    service.allow_model_fallback = False
    service.allow_original_fallback = False
    if service.provider is None:
        assert service.provider_factory is not None
        service.provider = service.provider_factory()
    if hasattr(service.provider, "enable_backup"):
        service.provider.enable_backup = False
    model_name = service.provider.model_name
    manifest = {
        "care_file_ids": [row["care_file_id"] for row in selected_rows],
        "count": count,
        "run_count": count * 2,
        "seed": seed,
        "source_language_counts": {
            language: sum(_evaluation_language(repository.get_context(row["care_file_id"], 30)) == language for row in selected_rows)
            for language in ("ar", "en")
        },
        "run_languages": ["ar", "en"],
        "window": window,
        "request_delay_seconds": delay_seconds,
        "model": model_name,
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
    }
    manifest_path = output_dir / "test_manifest.json"
    if manifest_path.exists():
        saved_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stable_keys = (
            "care_file_ids",
            "count",
            "run_count",
            "seed",
            "source_language_counts",
            "run_languages",
            "window",
            "model",
            "prompt_version",
            "schema_version",
        )
        if any(saved_manifest.get(key) != manifest.get(key) for key in stable_keys):
            raise ValueError("Existing resumable test run has different selection/model/schema settings")
    else:
        _atomic_json(manifest_path, manifest)

    completed: list[dict] = []
    failures: list[dict] = []
    request_count = 0
    resumed_count = 0
    run_number = 0
    total_runs = len(selected_rows) * len(manifest["run_languages"])
    progress_pairs: set[tuple[str, str]] = set()
    for row in selected_rows:
        care_file_id = row["care_file_id"]
        context = repository.get_context(care_file_id, window)
        if context is None:
            for language in manifest["run_languages"]:
                failure = {
                    "care_file_id": care_file_id,
                    "language": language,
                    "status": "failed",
                    "error_type": "MissingCareContext",
                }
                _atomic_json(response_dir / f"{care_file_id}.{language}.json", failure)
                failures.append(failure)
            continue
        for language in manifest["run_languages"]:
            progress_key = (care_file_id, language)
            if progress_key not in progress_pairs:
                progress_pairs.add(progress_key)
                run_number += 1
                print(f"run {run_number} of {total_runs}: {care_file_id} [{language}]")
            response_path = response_dir / f"{care_file_id}.{language}.json"
            if response_path.is_file():
                saved = json.loads(response_path.read_text(encoding="utf-8"))
                if saved.get("status") == "completed" and not _has_provider_error_fallback(saved):
                    completed.append(saved)
                    resumed_count += 1
                    continue
            if request_count:
                time.sleep(delay_seconds)
            started = time.perf_counter()
            request_count += 1
            try:
                summary, used_model, older_notes_excluded, degraded = service.generate(
                    care_file_id, language, window
                )
                if degraded:
                    raise ProviderUnavailableError(
                        "Evaluation cannot complete with degraded provider output"
                    )
                latency = time.perf_counter() - started
                source_metrics = _score_row(row, summary, context)
                false_count = sum(not claim.translated for claim in _claims(summary))
                metrics = {
                    **source_metrics,
                    **_preservation_metrics(summary, context),
                    "translated_false_count": false_count,
                    "translated_false_by_check": dict(
                        Counter(
                            claim.translation_check or "unknown"
                            for claim in _claims(summary)
                            if not claim.translated
                        )
                    ),
                    "claim_count": len(_claims(summary)),
                    "translated_false_rate": (
                        false_count / len(_claims(summary)) if _claims(summary) else 0.0
                    ),
                }
                result = {
                    "care_file_id": care_file_id,
                    "status": "completed",
                    "language": language,
                    "model": used_model,
                    "degraded": degraded,
                    "older_notes_excluded": older_notes_excluded,
                    "latency_seconds": latency,
                    "metrics": metrics,
                    "summary": summary.model_dump(),
                    "last_3_notes_baseline": last_three_notes(context).model_dump(),
                    "extractive_baseline": extractive_summary(context).model_dump(),
                }
                _atomic_json(response_path, result)
                completed.append(result)
            except Exception as error:
                latency = time.perf_counter() - started
                failure = {
                    "care_file_id": care_file_id,
                    "language": language,
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "latency_seconds": latency,
                }
                _atomic_json(response_path, failure)
                failures.append(failure)

    def average_metric(metric: str) -> float | None:
        values = [item["metrics"].get(metric) for item in completed]
        numeric = [value for value in values if isinstance(value, (int, float))]
        return mean(numeric) if numeric else None

    all_claims = sum(item["metrics"]["claim_count"] for item in completed)
    all_false = sum(item["metrics"]["translated_false_count"] for item in completed)
    false_by_check: Counter[str] = Counter()
    for item in completed:
        false_by_check.update(item["metrics"].get("translated_false_by_check", {}))
    latency_values = [item["latency_seconds"] for item in completed]
    latency_values.extend(item["latency_seconds"] for item in failures if "latency_seconds" in item)
    by_language = {}
    for language in ("ar", "en"):
        language_items = [item for item in completed if item["language"] == language]
        language_claims = sum(item["metrics"]["claim_count"] for item in language_items)
        language_false = sum(item["metrics"]["translated_false_count"] for item in language_items)
        language_false_by_check: Counter[str] = Counter()
        for item in language_items:
            language_false_by_check.update(item["metrics"].get("translated_false_by_check", {}))

        def language_average(metric: str) -> float | None:
            values = [
                item["metrics"][metric]
                for item in language_items
                if item["metrics"][metric] is not None
            ]
            return mean(values) if values else None

        by_language[language] = {
            "selected_count": count,
            "completed_count": len(language_items),
            "success_rate": len(language_items) / count,
            "translated_false_rate": language_false / language_claims if language_claims else None,
            "translated_false_by_check": dict(language_false_by_check),
            "number_preservation_rate": language_average("number_preservation_rate"),
            "medication_name_preservation_rate": language_average(
                "medication_name_preservation_rate"
            ),
            "valid_source_rate": language_average("valid_source_rate"),
            "mean_latency_seconds": mean(item["latency_seconds"] for item in language_items) if language_items else None,
        }
    report = {
        "run_id": datetime.now(UTC).isoformat(),
        "selection": manifest,
        "attempted_count": request_count,
        "resumed_count": resumed_count,
        "completed_count": len(completed),
        "failed_count": len(failures),
        "success_rate": len(completed) / (count * 2),
        "translated_false_rate": all_false / all_claims if all_claims else None,
        "translated_false_by_check": dict(false_by_check),
        "number_preservation_rate": average_metric("number_preservation_rate"),
        "medication_name_preservation_rate": average_metric("medication_name_preservation_rate"),
        "valid_source_rate": average_metric("valid_source_rate"),
        "mean_latency_seconds": mean(latency_values) if latency_values else None,
        "by_language": by_language,
        "by_care_file": completed,
        "failures": failures,
        "human_review_csv": "human_review.csv",
        "human_scoring_required": [
            "faithfulness_1_5",
            "completeness_1_5",
            "clarity_1_5",
            "usefulness_1_5",
            "hallucination_count",
        ],
    }
    _atomic_json(output_dir / "test_metrics.json", report)
    _write_human_review_csv(repository, completed, output_dir, window)
    return report


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE entries without echoing contents; existing process env wins."""
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("validation", "test"), required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation_outputs"))
    parser.add_argument("--window", type=int, default=10, help="Test note window (default: 10)")
    parser.add_argument("--test-count", type=int, default=DEFAULT_TEST_COUNT)
    parser.add_argument("--seed", type=int, default=DEFAULT_TEST_SEED)
    parser.add_argument("--delay-seconds", type=float, default=DEFAULT_REQUEST_DELAY_SECONDS)
    parser.add_argument("--env-file", type=Path, help="Load KEY=VALUE settings without printing them")
    args = parser.parse_args()
    if args.env_file is not None:
        try:
            load_env_file(args.env_file)
        except OSError as error:
            parser.error(f"cannot load requested env file: {args.env_file}")
    repository = HandoffRepository()
    rows = _load_evaluation_rows(repository)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.phase == "validation":
        service = HandoffService(repository, provider_factory=OpenAICompatibleProvider)
        report = run_validation(repository, rows, service)
        (args.output_dir / "validation_selection.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    else:
        service = HandoffService(repository, provider_factory=OpenAICompatibleProvider)
        report = run_bilingual_test(
            repository,
            rows,
            service,
            args.output_dir,
            window=args.window,
            count=args.test_count,
            seed=args.seed,
            delay_seconds=args.delay_seconds,
        )
    if args.phase == "validation":
        result = {
            "phase": args.phase,
            "result": "saved",
            "selected_window": report["selected_window"],
            "validation_care_files": len(report["candidate_windows"][0]["report"]["by_care_file"]),
        }
    else:
        result = {
            "phase": args.phase,
            "result": "saved",
            "test_care_files": report["completed_count"],
            "failed_care_files": report["failed_count"],
            "success_rate": report["success_rate"],
            "human_review_csv": report["human_review_csv"],
        }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
