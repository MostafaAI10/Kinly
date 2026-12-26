"""Validation-split-only diagnostics for rejected handoff translations."""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

from .data import HandoffRepository
from .evaluation import _load_evaluation_rows, load_env_file
from .provider import OpenAICompatibleProvider
from .schemas import TranslationItem
from .service import _translation_failure, build_handoff_items, is_in_requested_language


def validation_sample(repository, rows: list[dict[str, str]], count: int, seed: int) -> list[dict[str, str]]:
    """Choose consented, distinct care files from validation rows only."""
    if not 1 <= count <= 20:
        raise ValueError("count must be between 1 and 20")
    ids = list(
        dict.fromkeys(
            row["care_file_id"]
            for row in rows
            if row.get("split") == "validation"
            and (repository.get_care_file(row["care_file_id"]) or {}).get("consent_flag") == "1"
        )
    )
    if not ids:
        raise ValueError("No consented validation-split care files are available")
    selected = random.Random(seed).sample(ids, min(count, len(ids)))
    row_by_id = {row["care_file_id"]: row for row in rows if row.get("split") == "validation"}
    return [row_by_id[care_file_id] for care_file_id in selected]


def _response_checks(items, response, language: str) -> list[tuple[object, str, str]]:
    expected = {item.item_id: item for item in items}
    values: dict[str, list[str]] = {}
    rejected: list[tuple[object, str, str]] = []
    for translated in response.items:
        if translated.item_id in expected:
            values.setdefault(translated.item_id, []).append(translated.text)
    for item in items:
        translations = values.get(item.item_id, [])
        if not translations:
            rejected.append((item, "missing_item", ""))
        elif len(translations) != 1:
            rejected.append((item, "duplicate_item", translations[0]))
        else:
            check = _translation_failure(item, translations[0], language)
            if check:
                rejected.append((item, check, translations[0]))
    return rejected


def run_diagnostics(
    repository: HandoffRepository,
    rows: list[dict[str, str]],
    provider,
    output_path: Path,
    *,
    count: int = 5,
    seed: int = 351,
    delay_seconds: float = 2,
) -> int:
    """Append rejected source/translation pairs for validation-only requests."""
    if not math.isfinite(delay_seconds) or not 0 <= delay_seconds <= 60:
        raise ValueError("delay-seconds must be between 0 and 60")
    selected = validation_sample(repository, rows, count, seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rejection_count = 0
    call_count = 0
    with output_path.open("a", encoding="utf-8") as stream:
        for index, row in enumerate(selected, start=1):
            for language in ("ar", "en"):
                care_file_id = row["care_file_id"]
                context = repository.get_context(care_file_id, 10)
                if context is None or not context.notes:
                    continue
                items = [
                    item
                    for item in build_handoff_items(context, language)
                    if item.source_note_ids and not is_in_requested_language(item, language)
                ]
                for attempt in ("initial", "retry"):
                    if not items:
                        break
                    if call_count:
                        time.sleep(delay_seconds)
                    call_count += 1
                    try:
                        response = provider.translate(
                            [TranslationItem(item_id=item.item_id, text=item.text) for item in items],
                            language,
                        )
                        rejected = _response_checks(items, response, language)
                    except Exception as error:
                        check = f"provider_{type(error).__name__}"
                        rejected = [(item, check, "") for item in items]
                    for item, check, translation in rejected:
                        stream.write(json.dumps({
                            "care_file_id": care_file_id,
                            "language": language,
                            "attempt": attempt,
                            "item_id": item.item_id,
                            "check": check,
                            "source_text": item.text,
                            "model_translation": translation,
                        }, ensure_ascii=False) + "\n")
                        rejection_count += 1
                    stream.flush()
                    if attempt == "initial":
                        items = [item for item, _, _ in rejected]
                    else:
                        items = []
            print(f"diagnostic {index} of {len(selected)}: {row['care_file_id']} [ar,en]")
    return rejection_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, help="Load KEY=VALUE settings silently")
    parser.add_argument("--delay-seconds", type=float, default=2)
    parser.add_argument("--count", type=int, default=5, help="Validation care-file count (1-20)")
    parser.add_argument("--seed", type=int, default=351)
    parser.add_argument("--output", type=Path, default=Path("evaluation_outputs/translation_diagnostics.jsonl"))
    args = parser.parse_args()
    if args.env_file:
        try:
            load_env_file(args.env_file)
        except OSError:
            parser.error(f"cannot load requested env file: {args.env_file}")
    repository = HandoffRepository()
    rows = _load_evaluation_rows(repository)
    provider = OpenAICompatibleProvider()
    count = run_diagnostics(
        repository,
        rows,
        provider,
        args.output,
        count=args.count,
        seed=args.seed,
        delay_seconds=args.delay_seconds,
    )
    print(json.dumps({"result": "saved", "rejected_items": count, "output": str(args.output)}))


if __name__ == "__main__":
    main()
