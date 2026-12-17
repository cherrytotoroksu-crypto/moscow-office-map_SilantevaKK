"""Attach source-backed lifecycle events at their original scope."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def attach_timeline(records):
    reviews = json.loads((DATA / "classifier_timeline_reviews.json").read_text(encoding="utf-8"))
    for row in records:
        pid = str(row.get("canonical_project_id") or "")
        sub = str(row.get("subid") or "").zfill(2)
        events = [e for e in reviews if e["project_id"] == pid
                  and (e["subid"] is None or e["subid"] == sub)]
        if events:
            row["reviewed_timeline"] = events
            row["source_links"] = list(dict.fromkeys(
                (row.get("source_links") or []) + [e["source"] for e in events]))
            building_events = [e for e in events if e["subid"] == sub]
            for event in building_events:
                if event["kind"] not in ("commission_actual", "commission_planned"):
                    continue
                row["previous_commission"] = {
                    "year": row.get("commission_year"), "quarter": row.get("commission_quarter")}
                previous_year = row.get("commission_year")
                row["commission_year"] = event["year"]
                if event["quarter"] is not None or previous_year != event["year"]:
                    row["commission_quarter"] = event["quarter"]
                row["commission_date_kind"] = event["kind"]
    return records


def apply_layer_date_reviews(records):
    """Apply reviewed dates to the exact original registry identity."""
    reviews = json.loads((DATA / "classifier_layer_date_reviews.json").read_text(encoding="utf-8"))
    for row in records:
        for review in reviews:
            if (row.get("canonical_project_id") != review["layer_project_id"]
                    or row.get("canonical_name") != review["canonical_name"]):
                continue
            if "previous_input_date" not in row:
                row["previous_input_date"] = {k: row.get(k) for k in
                                              ("input_year", "input_quarter", "input_date_kind")}
            row.update(review["values"])
            row["date_review_source"] = review["source"]
            row["date_review_note"] = review["note"]
    return records
