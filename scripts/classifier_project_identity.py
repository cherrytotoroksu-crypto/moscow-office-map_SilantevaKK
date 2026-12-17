"""Reviewed project ID aliases used by both classifier and map crosswalk."""

PROJECT_ALIASES = {
    # Same FORMA development, 1-й Варшавский проезд, вл. 1а.
    # https://workplace.forma.ru/new/pochti-5-tysyach-rabochih-mest-budet-sozdano-v-delovom-prostranstve-split-na-yuge-moskvy
    "proj-add-split-20260917": "861",
    # QOOB B was recorded as a separate project. It is the second building of 171.
    "600": "171",
    # RE:PORT was duplicated under two project IDs at the same address. Keep the active parser ID.
    "110": "288",
}

PROJECT_SUBIDS = {"600": "02", "110": "01"}


def canonicalize_project_rows(rows):
    result = []
    for row in rows:
        old = str(row.get("canonical_project_id") or "")
        if old in PROJECT_ALIASES:
            row = dict(row, canonical_project_id=PROJECT_ALIASES[old],
                       legacy_ids=list(dict.fromkeys([*(row.get("legacy_ids") or []), old])))
            if old in PROJECT_SUBIDS:
                row["subid"] = PROJECT_SUBIDS[old]
        result.append(row)
    return result
