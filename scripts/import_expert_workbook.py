"""Extract the supplied expert workbook into a reproducible, read-only snapshot."""
import argparse
import hashlib
import json
from pathlib import Path

import openpyxl

HEADERS = (
    "name", "developer", "market_status", "address", "construction_stage",
    "commission_year", "total_area", "gla", "class", "implementation",
    "zone", "submarket", "formed_district", "forming_district", "city_district",
    "metro", "latitude", "longitude", "construction_type", "website",
    "source", "market_date", "mpt_krt", "headquarters",
)


def extract(path):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = book["РАБОЧАЯ"]
    records = []
    for row_number, values in enumerate(sheet.values, 1):
        if row_number == 1 or not values[0]:
            continue
        record = {"row": row_number}
        for key, value in zip(HEADERS, values):
            if hasattr(value, "isoformat"):
                value = value.isoformat()
            record[key] = value
        records.append(record)
    book.close()
    return {
        "source_name": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "sheet": sheet.title,
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(extract(args.workbook), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
