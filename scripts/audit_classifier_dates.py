"""Audit lifecycle fields without inferring dates from offer snapshots."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def audit(rows, classifier=False):
    issues = []
    counts = Counter()
    for r in rows:
        key = str(r.get("canonical_project_id")) + ":" + str(r.get("subid"))
        for prefix, yf, qf in (
            ("sales", "sales_start_year", "sales_start_quarter"),
            ("construction", "construction_start_year", "construction_start_quarter"),
            ("commission", "commission_year" if classifier else "input_year",
             "commission_quarter" if classifier else "input_quarter"),
        ):
            if classifier and prefix in ("sales", "construction"):
                counts[prefix + "_not_exported"] += 1
                continue
            y, q = r.get(yf), r.get(qf)
            if prefix == "commission" and not classifier and r.get("input_date_kind") == "unknown":
                counts["commission_unknown_kind"] += 1
            if y is None:
                counts[prefix + "_missing_year"] += 1
                if q is not None:
                    issues.append(dict(key=key, field=qf, issue="quarter_without_year"))
            elif type(y) is not int or not 1800 <= y <= 2100:
                issues.append(dict(key=key, field=yf, value=y, issue="invalid_year"))
            else:
                counts[prefix + "_year_present"] += 1
            if q is None:
                counts[prefix + "_missing_quarter"] += 1
            elif type(q) is not int or not 1 <= q <= 4:
                issues.append(dict(key=key, field=qf, value=q, issue="invalid_quarter"))
        for a, b in (("construction_start_year", "commission_year" if classifier else "input_year"),):
            x, y = r.get(a), r.get(b)
            if type(x) is int and type(y) is int and x > y:
                issues.append(dict(key=key, issue="construction_after_commission", years=[x, y]))
    return dict(records=len(rows), counts=dict(counts), issues=issues)


if __name__ == "__main__":
    rows = json.loads((ROOT / "data/all_projects_layer.json").read_text(encoding="utf-8"))
    classifier = json.loads((ROOT / "data/site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
    q4 = json.loads((ROOT / "data/buildings_202612.json").read_text(encoding="utf-8"))
    result = {"layer": audit(rows), "site_classifier": audit(classifier, True)}
    links = json.loads((ROOT / "data/project_identity_crosswalk.json").read_text(encoding="utf-8"))
    by_id = {}
    for link in links:
        if not link.get("subid") or link.get("status") != "matched":
            continue
        key = (str(link["canonical_project_id"]), str(link["subid"]).zfill(2))
        by_id.setdefault(key, []).append(rows[link["layer_index"]])
    differences = []
    for r in q4:
        key = (str(r.get("canonical_project_id")), str(r.get("subid")).zfill(2))
        matches = by_id.get(key, [])
        if len(matches) != 1:
            continue
        src = matches[0]
        if src.get("input_date_kind") == "unknown":
            continue
        for qfield, sfield in (("year", "input_year"), ("quarter", "input_quarter")):
            if qfield in r and r[qfield] is not None and src.get(sfield) is not None and r[qfield] != src[sfield]:
                differences.append(dict(key=list(key), field=qfield, q4=r[qfield], layer=src[sfield]))
    result["q4_differences"] = differences
    reviews = json.loads((ROOT / "data/classifier_timeline_reviews.json").read_text(encoding="utf-8"))
    result["source_reviewed_events"] = reviews
    result["notes"] = ["Layer input dates may have unknown meaning when input_date_kind is unknown.", "Site classifier exposes source-reviewed events separately. Registry start fields are joined in the codifier.", "Offer snapshot dates do not establish sales launch dates.", "External source reviews are limited to the listed events; the script does not verify sources online."]
    dest = ROOT / "outputs/classifier_dates_audit.json"
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {"records": v["records"], "counts": v["counts"], "issues": len(v["issues"])}
                      for k, v in result.items() if isinstance(v, dict)}, indent=2))
