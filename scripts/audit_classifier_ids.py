"""Verify project and building identity across the public classifier datasets."""
import json
import argparse
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from classifier_project_identity import PROJECT_ALIASES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def key(pid, sub):
    return (PROJECT_ALIASES.get(str(pid), str(pid)), str(sub).zfill(2))


def audit(baseline=None):
    site = load("site_unified_classifier.json")["records"]
    layer = load("all_projects_layer.json")
    links = load("project_identity_crosswalk.json")
    q4 = load("buildings_202612.json")
    lots = load("lots_202612.json")
    issues = []
    def issue(kind, **details):
        issues.append(dict(kind=kind, **details))
    pairs = {}
    names = defaultdict(set)
    for r in site:
        pid, sub = r.get("canonical_project_id"), r.get("subid")
        if not pid or not sub:
            issue("site_unresolved", name=r.get("name"))
            continue
        k = key(pid, sub)
        if k in pairs:
            issue("duplicate_site_pair", key=k, names=[pairs[k].get("name"), r.get("name")])
        pairs[k] = r
        if r.get("canonical_building_id") != f"{pid}:{sub}":
            issue("building_id_mismatch", key=k, actual=r.get("canonical_building_id"))
        names[str(pid)].add(r.get("project_name"))
    for pid, values in names.items():
        if len(values) > 1:
            issue("inconsistent_project_name", project_id=pid, names=sorted(map(str, values)))
    link_by_index = {}
    for link in links:
        i = link["layer_index"]
        if i in link_by_index:
            issue("duplicate_layer_index", index=i)
        link_by_index[i] = link
        if not 0 <= i < len(layer):
            issue("invalid_layer_index", index=i)
            continue
        r = layer[i]
        for field, lk in (("canonical_project_id", "layer_project_id"),
                          ("canonical_building_id", "layer_building_id"), ("subid", "layer_subid")):
            if r.get(field) != link.get(lk):
                issue("layer_key_mismatch", index=i, field=field)
        if link.get("subid") and key(link.get("canonical_project_id"), link["subid"]) not in pairs:
            issue("link_target_missing", index=i, target=[link.get("canonical_project_id"), link["subid"]])
        if link.get("status") != "matched":
            issue("link_" + str(link.get("status")), index=i, name=r.get("canonical_name"))
    for i in range(len(layer)):
        if i not in link_by_index:
            issue("layer_without_link", index=i)
    q4_by_pair = {}
    for r in q4:
        k = key(r.get("canonical_project_id"), r.get("subid"))
        if k in q4_by_pair:
            issue("duplicate_q4_pair", key=k)
        q4_by_pair[k] = r
        if k not in pairs:
            issue("q4_target_missing", key=k, name=r.get("name"))
    lot_count = 0
    lot_ids = set()
    for bucket, rows in lots.items():
        for lot in rows:
            lot_count += 1
            pid, sub = lot.get("canonical_project_id"), lot.get("subid")
            if not pid or not sub:
                issue("lot_missing_id", bucket=bucket, lot_id=lot.get("lot_id"))
                continue
            k = key(pid, sub)
            if k not in pairs:
                issue("lot_target_missing", key=k, bucket=bucket, lot_id=lot.get("lot_id"))
            if k not in q4_by_pair:
                issue("lot_q4_target_missing", key=k, bucket=bucket)
            elif bucket != q4_by_pair[k].get("name"):
                issue("lot_bucket_mismatch", key=k, bucket=bucket, expected=q4_by_pair[k].get("name"))
            lid = lot.get("lot_id")
            if lid is not None:
                ident = (*k, str(lid))
                if ident in lot_ids:
                    issue("duplicate_lot_id", key=k, lot_id=lid)
                lot_ids.add(ident)
    comparison = None
    if baseline:
        def previous(path):
            return json.loads(subprocess.check_output(
                ["git", "show", f"{baseline}:{path}"], cwd=ROOT))
        old_site = previous("data/site_unified_classifier.json")["records"]
        old_links = previous("data/project_identity_crosswalk.json")
        def pair_names(rows):
            return {key(r["canonical_project_id"], r["subid"]): r.get("name")
                    for r in rows if r.get("canonical_project_id") and r.get("subid")}
        old, new = pair_names(old_site), pair_names(site)
        def link_key(r):
            pid = r.get("canonical_project_id")
            return (PROJECT_ALIASES.get(str(pid), pid), r.get("subid"), r.get("status"))
        old_map = {r["layer_index"]: link_key(r) for r in old_links}
        new_map = {r["layer_index"]: link_key(r) for r in links}
        comparison = {"baseline": baseline, "removed_pairs": sorted(old.keys() - new.keys()),
                      "added_pairs": sorted(new.keys() - old.keys()),
                      "renamed_pairs": [k for k in sorted(old.keys() & new.keys()) if old[k] != new[k]],
                      "changed_links": [{"layer_index": i, "before": old_map.get(i), "after": v}
                                        for i, v in new_map.items() if old_map.get(i) != v]}
    return {"counts": {"site_records": len(site), "projects": len(names), "layer": len(layer),
                       "links": len(links), "q4_buildings": len(q4), "q4_lots": lot_count},
            "issue_counts": dict(Counter(x["kind"] for x in issues)), "issues": issues,
            "baseline_comparison": comparison}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-git", help="Compare project/building IDs with a Git revision")
    report = audit(parser.parse_args().baseline_git)
    dest = ROOT / "outputs/classifier_id_audit.json"
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "issues"}, ensure_ascii=False))
