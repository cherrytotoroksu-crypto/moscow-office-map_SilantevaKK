import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from normalize_registry_metadata import normalize_registry_metadata


class RegistryMetadataTests(unittest.TestCase):
    def test_legacy_values_and_office_label(self):
        row = dict(entity_role="office_project", raw_name="A", canonical_name="A",
                   flex_site_label="A", qa_status="needs_review",
                   verification_status="needs_review", geometry_quality="not_geocoded",
                   offer_status="Здание целиком; цена по запросу", project_status="Проектирование")
        normalize_registry_metadata([row])
        self.assertIsNone(row["flex_site_label"])
        self.assertEqual(row["qa_status"], "missing_required")
        self.assertEqual(row["verification_status"], "under_review")
        self.assertEqual(row["geometry_quality"], "unknown")
        self.assertEqual(row["offer_status"], "В продаже")
        self.assertEqual(row["project_status"], "Проектируется")

    def test_coworking_label_preserved(self):
        row = dict(entity_role="coworking_site", raw_name="A", canonical_name="A",
                   flex_site_label="A")
        normalize_registry_metadata([row])
        self.assertEqual(row["flex_site_label"], "A")
