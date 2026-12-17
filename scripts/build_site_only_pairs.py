"""Export audited classifier identities absent from the map registry."""
import argparse
import json
from pathlib import Path

from audit_all_projects_completeness import audit

ROOT = Path(__file__).resolve().parents[1]


def build():
    observations = audit()["historical_sources"]["site_only_observations"]
    pairs = sorted({(r["canonical_project_id"], r["subid"]) for r in observations})
    return [dict(canonical_project_id=pid, subid=sub) for pid, sub in pairs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "site_only_pairs.json")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
