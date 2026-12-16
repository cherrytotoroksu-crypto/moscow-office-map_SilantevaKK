"""Apply documented identity corrections to newly exported Q4 data."""
import json
from pathlib import Path

RESOLUTIONS = Path(__file__).resolve().parents[1] / "data" / "classifier_identity_resolutions.json"


def apply_resolutions(buildings, lots, reviews):
    rules = json.loads(RESOLUTIONS.read_text(encoding="utf-8"))
    for rule in rules:
        matches = [r for r in buildings if str(r.get("canonical_project_id")) == rule["previous_project_id"]
                   and r.get("name_orig") == rule["name"] and r.get("subid") == rule["subid"]]
        if not matches:
            continue
        if len(matches) != 1:
            raise ValueError("Ambiguous identity resolution: " + rule["name"])
        row = matches[0]
        target = rule["project_id"]
        if any(r is not row and str(r.get("canonical_project_id")) == target
               and r.get("subid") == rule["subid"] for r in buildings):
            raise ValueError("Identity resolution target already occupied: " + target)
        row["canonical_project_id"] = target
        row["identity_review"] = False
        row.pop("identity_review_reason", None)
        row["identity_resolution"] = {"previous_project_id": rule["previous_project_id"],
                                      "reason": rule["reason"], "source": rule["source"]}
        for lot in lots.get(row["name"], []):
            if str(lot.get("canonical_project_id")) != rule["previous_project_id"]:
                raise ValueError("Lot identity does not match building")
            lot["canonical_project_id"] = target
            lot["subid"] = rule["subid"]
        for review in reviews:
            if str(review.get("canonical_project_id")) == rule["previous_project_id"] and review.get("project_name") == rule["name"]:
                review["canonical_project_id"] = target
    active = {str(r["canonical_project_id"]): r.get("project_name") for r in buildings}
    unique = {}
    for review in reviews:
        pid = str(review.get("canonical_project_id"))
        if pid not in active or review.get("project_name") != active[pid]:
            continue
        unique[pid] = review
    reviews[:] = list(unique.values())
