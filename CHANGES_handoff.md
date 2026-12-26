# Handoff dataset 1.1.0 (synthetic, not human reviewed). Seed 20261225.
Built from 1.0.0 by fix_handoff_data.py. IDs, columns, visit dates and splits are unchanged.
- Note texts regenerated with more variety; status_tag now follows the trend described in the text.
- event_type, tasks_completed and vitals_recorded updated to match the new text.
- Each medication record now points to a note of the same care file and date that mentions it; labels and effective_date updated.
- Evaluation rows: source_note_ids = latest 10 notes + medication source notes; reference_summary_* hold a JSON list of expected facts
  (same content in both columns, text in the note's own language). Unsupported random targets were emptied.
- expected_sections uses watch_items (matches the README API contract).
- care_files.csv is unchanged.
Limitations: still template generated; references are rule generated. A person must review a sample before reporting results.
To do: update metadata/data_card.json and schema_dictionary.json, and tell the team.
