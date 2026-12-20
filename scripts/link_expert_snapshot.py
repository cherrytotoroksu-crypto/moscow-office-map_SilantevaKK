"""Prepare reviewable links to the current classifier. Run only after identity review."""
import difflib
import json
import re
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"

# Explicitly reviewed aliases. Values refer to project IDs, never source row numbers.
REVIEWED = {
    2: "108", 3: "106", 22: "58", 23: "87", 29: "177",
    30: "196", 42: ("316", "01"), 43: "446", 53: "236",
    64: "214", 67: "273", 72: "197", 78: "288", 79: "272",
    84: "551", 87: "220", 88: "865", 91: "150",
    105: "283", 109: "252", 116: "189", 117: "78",
    123: "154", 129: "258", 136: "92", 177: "215",
    207: "210", 217: "163", 226: "193", 240: "354",
    294: "844", 297: "634",
    309: ("864", "01"),
}
EXCLUDED = {28, 32, 93, 103, 111, 125, 195, 200, 210, 211, 243, 293}


def norm(value):
    return re.sub(r"[^\w]+", "", str(value or "").casefold().replace("ё", "е"))


def make_links(snapshot, classifier):
    names, projects = defaultdict(list), defaultdict(list)
    for r in classifier["records"]:
        pid = str(r.get("canonical_project_id") or "")
        if not pid:
            continue
        projects[pid].append(r)
        for name in {r.get("name"), r.get("project_name"), *(r.get("name_aliases") or [])}:
            if name:
                names[norm(name)].append(r)
    source_names = defaultdict(list)
    for r in snapshot["records"]:
        source_names[norm(r["name"])].append(r["row"])
    links = []
    for source in snapshot["records"]:
        number, name = source["row"], source["name"]
        if number in EXCLUDED:
            continue
        matches = names[norm(name)]
        ids = {str(r["canonical_project_id"]) for r in matches}
        override = REVIEWED.get(number)
        subid = None
        if override:
            pid, subid = override if isinstance(override, tuple) else (override, None)
            basis = "Проверенное соответствие названия и адреса"
        else:
            if len(ids) != 1 or len(source_names[norm(name)]) != 1:
                continue
            pid = next(iter(ids))
            address = norm(source.get("address"))
            similarities = [difflib.SequenceMatcher(None, address, norm(r.get("address"))).ratio()
                            for r in matches if r.get("address")]
            if address not in ("", "na") and similarities and max(similarities) < .35:
                continue
            building_matches = {str(r["subid"]) for r in matches
                                if norm(r.get("name")) == norm(name)
                                and norm(r.get("project_name")) != norm(name)}
            if len(building_matches) == 1:
                subid = next(iter(building_matches))
            basis = "Точное название и проверка адреса"
        if pid not in projects or (subid and not any(str(r.get("subid")) == subid for r in projects[pid])):
            raise ValueError(f"Unknown target at workbook row {number}")
        links.append({"row": number, "source_name": name, "project_id": pid, "subid": subid,
                      "project_name": projects[pid][0].get("project_name"), "basis": basis})
    # Multiple source rows cannot overwrite the same target silently.
    targets = defaultdict(list)
    for link in links:
        targets[(link["project_id"], link["subid"])].append(link["row"])
    return [link for link in links if len(targets[(link["project_id"], link["subid"])]) == 1]


if __name__ == "__main__":
    from build_site_classifier import build
    snapshot = json.loads((DATA / "expert_workbook_snapshot.json").read_text(encoding="utf-8"))
    classifier = build(apply_workbook=False)
    links = make_links(snapshot, classifier)
    (DATA / "expert_workbook_links.json").write_text(
        json.dumps(links, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    linked_rows = {link["row"] for link in links}
    unresolved = [{"row": r["row"], "name": r["name"], "address": r.get("address"),
                   "reason": "Требуется проверка соответствия проекта или корпуса"}
                  for r in snapshot["records"] if r["row"] not in linked_rows]
    (DATA / "expert_workbook_unresolved.json").write_text(
        json.dumps(unresolved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Linked {len(links)} of {len(snapshot['records'])}")
