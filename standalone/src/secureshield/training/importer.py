"""Parse bulk human-annotated training examples from JSONL, JSON, CSV, or XLSX."""

from __future__ import annotations

import csv
import json
from io import BytesIO, StringIO
from pathlib import PurePath
from typing import Any
from zipfile import BadZipFile

_TEXT_COLUMNS = ("text", "input", "sample_text", "document_text", "policy_details", "content")
_MAX_ROWS = 10_000


def _entity_map(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        raise TypeError("Each annotated example needs an entities object")
    entities: dict[str, list[str]] = {}
    for label, values in value.items():
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError("Entity annotations must be strings or lists of exact strings")
        entities[str(label)] = [item.strip() for item in values]
    return entities


def _example(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise TypeError("Each annotated example must be a JSON object")
    text = row.get("text", row.get("input"))
    output = row.get("output")
    entities = row.get("entities")
    if entities is None and isinstance(output, dict):
        entities = output.get("entities")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Each annotated example needs non-empty text or input")
    return {"text": text, "entities": _entity_map(entities)}


def _json_examples(data: bytes, suffix: str) -> list[dict[str, Any]]:
    try:
        decoded = data.decode("utf-8-sig")
        if suffix == ".jsonl":
            rows = [json.loads(line) for line in decoded.splitlines() if line.strip()]
        else:
            payload = json.loads(decoded)
            rows = payload.get("examples") if isinstance(payload, dict) and "examples" in payload else payload
            if isinstance(rows, dict):
                rows = [rows]
        if not isinstance(rows, list) or not rows:
            raise ValueError
        if len(rows) > _MAX_ROWS:
            raise ValueError(f"Annotated files are limited to {_MAX_ROWS} rows")
        return [_example(row) for row in rows]
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
        raise ValueError("Invalid annotated JSON or JSONL file") from None


def _cell_values(value: Any) -> list[str]:
    if value is None:
        return []
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            values = json.loads(text)
        except json.JSONDecodeError:
            raise ValueError("List-valued CSV/XLSX annotations must contain a JSON string array") from None
        if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
            raise ValueError("List-valued CSV/XLSX annotations must contain a JSON string array")
        return [item.strip() for item in values if item.strip()]
    return [text]


def _tabular_examples(rows: list[list[Any]]) -> list[dict[str, Any]]:
    if not rows or not rows[0]:
        raise ValueError("Annotated table is empty")
    headers = [str(value or "").strip() for value in rows[0]]
    normalized = [value.lower() for value in headers]
    text_index = next((normalized.index(name) for name in _TEXT_COLUMNS if name in normalized), None)
    entities_index = normalized.index("entities") if "entities" in normalized else None
    if text_index is None:
        raise ValueError("Add a text/input/policy_details column containing the source text")
    label_indexes = [
        (header, index)
        for index, header in enumerate(headers)
        if index != text_index and index != entities_index and header
    ]
    examples = []
    for row_number, row in enumerate(rows[1:], start=2):
        padded = row + [None] * (len(headers) - len(row))
        text = str(padded[text_index] or "").strip()
        if not text and not any(value not in (None, "") for value in padded):
            continue
        if not text:
            raise ValueError(f"Row {row_number} has no source text")
        entities: dict[str, list[str]] = {}
        if entities_index is not None and padded[entities_index]:
            try:
                entities.update(_entity_map(json.loads(str(padded[entities_index]))))
            except json.JSONDecodeError:
                raise ValueError(f"Row {row_number} has invalid JSON in the entities column") from None
        for label, index in label_indexes:
            values = _cell_values(padded[index])
            if values:
                entities[label] = values
        examples.append(_example({"text": text, "entities": entities}))
        if len(examples) > _MAX_ROWS:
            raise ValueError(f"Annotated files are limited to {_MAX_ROWS} rows")
    if not examples:
        raise ValueError("Annotated table has no example rows")
    return examples


def parse_annotated_file(data: bytes, filename: str) -> list[dict[str, Any]]:
    suffix = PurePath(filename).suffix.lower()
    if suffix in {".json", ".jsonl"}:
        return _json_examples(data, suffix)
    if suffix == ".csv":
        try:
            rows = list(csv.reader(StringIO(data.decode("utf-8-sig"))))
        except UnicodeDecodeError:
            raise ValueError("CSV files must be UTF-8 encoded") from None
        return _tabular_examples(rows)
    if suffix == ".xlsx":
        try:
            from openpyxl import load_workbook
            from openpyxl.utils.exceptions import InvalidFileException

            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
            rows = [list(row) for row in workbook.active.iter_rows(values_only=True)]
            workbook.close()
        except (BadZipFile, InvalidFileException, KeyError, OSError, ValueError):
            raise ValueError("Could not read the XLSX annotation workbook") from None
        return _tabular_examples(rows)
    raise ValueError("Use an annotated .jsonl, .json, .csv, or .xlsx file")