from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook

from secureshield.training.importer import parse_annotated_file


def test_parses_gliner_jsonl_input_output_schema() -> None:
    data = b'{"input":"Policy POL-100", "output":{"entities":{"policy_number":["POL-100"]}}}\n'

    examples = parse_annotated_file(data, "annotations.jsonl")

    assert examples == [{"text": "Policy POL-100", "entities": {"policy_number": ["POL-100"]}}]


def test_parses_csv_policy_details_with_file_number_label() -> None:
    data = b'file_number,policy_details\nF-100,"Policy file number F-100 has premium INR 900."\n'

    examples = parse_annotated_file(data, "annotations.csv")

    assert examples == [
        {
            "text": "Policy file number F-100 has premium INR 900.",
            "entities": {"file_number": ["F-100"]},
        }
    ]


def test_parses_xlsx_policy_details_with_file_number_label() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["file_number", "policy_details"])
    sheet.append(["F-200", "Policy file F-200 covers a vehicle."])
    output = BytesIO()
    workbook.save(output)

    examples = parse_annotated_file(output.getvalue(), "annotations.xlsx")

    assert examples == [
        {"text": "Policy file F-200 covers a vehicle.", "entities": {"file_number": ["F-200"]}}
    ]