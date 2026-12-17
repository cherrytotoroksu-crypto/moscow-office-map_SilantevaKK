import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_site_classifier import build


class ProkshinoThirdPhaseIdentityTests(unittest.TestCase):
    def test_third_phase_is_a_project_alias_without_building_assignment(self):
        rows = build()["records"]
        target = next(r for r in rows if str(r.get("canonical_project_id")) == "216"
                      and r.get("subid") == "04")
        aliases = target.get("verified_project_aliases", [])
        self.assertTrue(any(a["project_id"] == "568" and a["scope"] == "project" for a in aliases))
        self.assertFalse(any(r.get("name") == "Бизнес-квартал Прокшино (Башня 3) (3-я оч.)"
                             for r in rows))
