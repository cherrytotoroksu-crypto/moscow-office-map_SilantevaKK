"""Normalize legacy metadata to the registry schema without changing identities."""


def normalize_registry_metadata(records):
    status_aliases = {
        "offer_status": {"Здание целиком; цена по запросу": "В продаже"},
        "project_status": {"Проектирование": "Проектируется"},
        "verification_status": {"needs_review": "under_review"},
        "qa_status": {"needs_review": "missing_required"},
        "geometry_quality": {"not_geocoded": "unknown"},
    }
    for row in records:
        for field, aliases in status_aliases.items():
            if row.get(field) in aliases:
                row[field] = aliases[row[field]]
        if (row.get("entity_role") != "coworking_site" and
                row.get("raw_name") == row.get("canonical_name") and row.get("flex_site_label")):
            row["flex_site_label"] = None
    return records
