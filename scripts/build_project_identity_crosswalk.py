"""Link map records to the classifier at project and building grain."""
import json
from classifier_project_identity import canonicalize_project_rows
import re
from collections import defaultdict
from pathlib import Path
from unified_building_identity import normalize_label, normalize_address

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def base_name(value):
    return normalize_label(str(value or "").split("(")[0])


def street_tokens(value):
    stop = set("москва г ул пр с к д вл р н наб пер проезд проспект бульвар район рн город владение участок зу стр корпус строение улица".split())
    return {t for t in normalize_address(value).split() if len(t) > 2 and not t.isdigit() and t not in stop}


def address_conflict(a, b):
    left, right = street_tokens(a), street_tokens(b)
    return bool(left and right and not left.intersection(right))


def tower_code(value):
    """Extract a tower identifier without discarding its letter or number."""
    text = normalize_label(value)
    text = re.sub(r"^(башня|корпус|здание|фаза)\s+", "", text)
    aliases = {"alpha": "альфа", "beta": "бета"}
    return aliases.get(text, text)


def building_code(row, name):
    label = str(name).split("(", 1)[1].rstrip(")") if "(" in str(name or "") else row.get("tower_label")
    return tower_code(label)


def first_tower_match(code, rows):
    """Resolve an unlabeled first tower only with corroborating sibling labels."""
    unlabeled = [r for r in rows if not building_code(r, r.get("name"))]
    siblings = [building_code(r, r.get("name")) for r in rows if r not in unlabeled]
    if len(unlabeled) != 1 or not siblings:
        return None
    numeric = re.fullmatch(r"([a-z]+)1", code)
    if numeric and all(re.fullmatch(re.escape(numeric[1]) + r"[2-9]", s) for s in siblings):
        return unlabeled[0]
    if ((code in {"a", "а"} and all(s in {"b", "б"} for s in siblings)) or
            (code == "1" and all(s in {"2", "3", "4"} for s in siblings))):
        return unlabeled[0]
    return None


def build(layer, audited, q4):
    existing = {r.get("unified_id") for r in audited}
    audited = list(audited) + [r for r in load("classifier_verified_projects")
                               if r.get("unified_id") not in existing]
    audited = canonicalize_project_rows(audited)
    q4 = canonicalize_project_rows(q4)
    by_pid = defaultdict(list)
    by_legacy = defaultdict(set)
    by_name = defaultdict(set)
    for row in audited:
        pid = str(row.get("canonical_project_id") or "")
        if not pid:
            continue
        by_pid[pid].append(row)
        for legacy in row.get("legacy_ids") or []:
            by_legacy[str(legacy)].add(pid)
        for name in (row.get("project_name"), row.get("name")):
            if base_name(name):
                by_name[base_name(name)].add(pid)
    for row in q4:
        if row.get("identity_review"):
            continue
        pid = str(row.get("canonical_project_id") or "")
        if pid in by_pid:
            for name in (row.get("project_name"), row.get("name")):
                if base_name(name):
                    by_name[base_name(name)].add(pid)

    overrides = {}
    override_path = DATA / "classifier_layer_identity_overrides.json"
    if override_path.exists():
        for rule in json.loads(override_path.read_text(encoding="utf-8")):
            overrides[(rule["layer_project_id"], rule["canonical_name"])] = rule
    result = []
    for i, row in enumerate(layer):
        legacy = str(row.get("canonical_project_id") or "")
        name = row.get("canonical_name") or row.get("raw_name")
        names = {base_name(n) for n in (row.get("project_name"), name)} - {""}
        name_pids = set().union(*(by_name[n] for n in names)) if names else set()
        legacy_pids = by_legacy.get(legacy, set())
        candidates = (legacy_pids & name_pids) if legacy_pids else name_pids
        candidates = {p for p in candidates if any(
            not address_conflict(row.get("address"), a.get("address")) for a in by_pid[p])}
        pid = next(iter(candidates)) if len(candidates) == 1 else None
        sub = None
        evidence = None
        status = "unresolved"
        if pid:
            status = "matched" if row.get("entity_grain") == "project" else "project_only"
            evidence = "project_name_and_registry"
            if row.get("entity_grain") == "building":
                exact = [a for a in by_pid[pid]
                         if normalize_label(a.get("name")) == normalize_label(name)
                         and not address_conflict(row.get("address"), a.get("address"))
                         and a.get("subid")]
                if not exact:
                    code = building_code(row, name)
                    same_code = [a for a in by_pid[pid] if code and
                                 building_code(a, a.get("name")) == code and
                                 not address_conflict(row.get("address"), a.get("address"))]
                    exact = same_code
                    if not exact and code:
                        first = first_tower_match(code, by_pid[pid])
                        if first and not address_conflict(row.get("address"), first.get("address")):
                            exact = [first]
                subs = {str(a["subid"]).zfill(2) for a in exact if a.get("subid")}
                if len(subs) == 1:
                    sub = next(iter(subs))
                    status, evidence = "matched", "building_name_or_tower_code"
                elif len(by_pid[pid]) == 1 and not "(" in str(name or ""):
                    only = by_pid[pid][0]
                    if only.get("subid") and normalize_label(only.get("name")) == normalize_label(name):
                        sub = str(only["subid"]).zfill(2)
                        status, evidence = "matched", "single_building_name"
        rule = overrides.get((row.get("canonical_project_id"), name))
        if rule:
            target = str(rule["project_id"])
            if not any(a.get("name") == rule["target_name"] for a in by_pid[target]):
                raise ValueError("Classifier target changed: " + target)
            target_sub = rule.get("subid")
            if target_sub and (row.get("entity_grain") != "building" or not any(
                    str(a.get("subid")).zfill(2) == target_sub and a.get("name") == rule["target_name"]
                    for a in by_pid[target])):
                raise ValueError("Classifier building target changed: " + target)
            pid, sub = target, target_sub
            status = "project_only" if row.get("entity_grain") == "building" and not target_sub else "matched"
            evidence = "documented_override"
        result.append(dict(layer_index=i, layer_project_id=row.get("canonical_project_id"),
                           layer_building_id=row.get("canonical_building_id"), layer_subid=row.get("subid"),
                           canonical_project_id=pid, subid=sub, status=status, evidence=evidence))
    targets = defaultdict(list)
    for link in result:
        row = layer[link["layer_index"]]
        if link["subid"] and row.get("entity_grain") == "building":
            targets[(link["canonical_project_id"], link["subid"])].append(link)
    for links in targets.values():
        names = {normalize_label(layer[x["layer_index"]].get("canonical_name")) for x in links}
        if len(names) > 1:
            for link in links:
                link.update(subid=None, status="project_only", evidence="conflicting_building_names")
    return result


if __name__ == "__main__":
    rows = build(load("all_projects_layer"), load("unified_classifier_audited_2026-08-27")["records"],
                 load("buildings_202612"))
    (DATA / "project_identity_crosswalk.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Linked:", sum(r["status"] == "matched" for r in rows),
          "project only:", sum(r["status"] == "project_only" for r in rows), "of", len(rows))
