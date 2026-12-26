"""Readers for Kinly handoff data version 1.1.0; evaluation rows are never loaded here."""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from pathlib import Path

DATASET_VERSION = "1.1.0"


@dataclass(frozen=True, slots=True)
class CareContext:
    care_file: dict[str, str]
    notes: tuple[dict[str, str], ...]
    medications: tuple[dict[str, str], ...]
    older_notes_excluded: bool
    window_note_ids: tuple[str, ...] = ()


class DatasetNotFoundError(FileNotFoundError):
    """Raised when the configured handoff dataset is missing or incomplete."""


class DatasetVersionError(ValueError):
    """Raised when the configured dataset version is not supported."""


class HandoffRepository:
    """Load only care files, visit notes and medication records from an extracted dataset."""

    def __init__(self, location: str | Path | None = None) -> None:
        configured = location or os.getenv("KINLY_DATASET_PATH")
        if not configured:
            raise DatasetNotFoundError("Set KINLY_DATASET_PATH to the extracted Kinly-Datasets folder")
        self.location = Path(configured).expanduser().resolve()
        if not self.location.is_dir():
            raise DatasetNotFoundError("KINLY_DATASET_PATH must be an extracted dataset directory")
        candidates = (self.location / "handoff", self.location / "Kinly-Datasets" / "handoff", self.location)
        self.data_dir = next((path for path in candidates if (path / "care_files.csv").is_file()), None)
        if self.data_dir is None:
            raise DatasetNotFoundError("Dataset directory is missing handoff/care_files.csv")

        root = self.data_dir.parent if self.data_dir.name == "handoff" else self.data_dir
        card_path = root / "metadata" / "data_card.json"
        try:
            data_card = json.loads(card_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise DatasetNotFoundError("Dataset metadata/data_card.json is missing or invalid") from error
        actual_version = data_card.get("dataset_version")
        if actual_version != DATASET_VERSION:
            raise DatasetVersionError(f"Expected dataset {DATASET_VERSION}; found {actual_version or 'unknown'}")

        self._care_files = {row["care_file_id"]: row for row in self._read_csv("care_files.csv")}
        self._notes_by_care_file: dict[str, list[dict[str, str]]] = {}
        self._notes_by_id: dict[str, dict[str, str]] = {}
        for row in self._read_csv("visit_notes.csv"):
            self._notes_by_care_file.setdefault(row["care_file_id"], []).append(row)
            self._notes_by_id[row["visit_note_id"]] = row
        self._medications_by_care_file: dict[str, list[dict[str, str]]] = {}
        for row in self._read_csv("medication_records.csv"):
            self._medications_by_care_file.setdefault(row["care_file_id"], []).append(row)

    def _read_csv(self, filename: str) -> list[dict[str, str]]:
        path = self.data_dir / filename
        if not path.is_file():
            raise DatasetNotFoundError(f"Dataset is missing handoff/{filename}")
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def get_care_file(self, care_file_id: str) -> dict[str, str] | None:
        return self._care_files.get(care_file_id)

    def get_context(self, care_file_id: str, window: int = 10) -> CareContext | None:
        if not 1 <= window <= 30:
            raise ValueError("window must be between 1 and 30")
        care_file = self._care_files.get(care_file_id)
        if care_file is None:
            return None
        all_notes = sorted(
            self._notes_by_care_file.get(care_file_id, []),
            key=lambda row: (row.get("visit_date", ""), row.get("visit_note_id", "")),
        )
        medications = self._medications_by_care_file.get(care_file_id, [])
        window_notes = all_notes[-window:]
        selected = {row["visit_note_id"]: row for row in window_notes}
        for medication in medications:
            source_id = medication.get("source_note_id", "")
            note = self._notes_by_id.get(source_id)
            if note and note.get("care_file_id") == care_file_id:
                selected[source_id] = note
        included = tuple(sorted(selected.values(), key=lambda row: (row.get("visit_date", ""), row["visit_note_id"])))
        return CareContext(
            care_file=care_file,
            notes=included,
            medications=tuple(medications),
            older_notes_excluded=len(selected) < len(all_notes),
            window_note_ids=tuple(row["visit_note_id"] for row in window_notes),
        )
