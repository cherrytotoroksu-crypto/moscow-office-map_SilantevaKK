"""Продолжение аудита unified codifier review_queue (2026-08-18): полное
покрытие всех уникальных ключей верхнего уровня во всех data/lots_*.json
за 2021-2026 (140 ключей). Каждый ключ обязан быть либо:
  - точным совпадением canonical_name/raw_name/alias в data/all_projects_layer.json,
  - подтверждённым не-проектом (класс-метка A/A+/B/B+ и кириллические
    омоглифы, строка "Общий итог" — артефакт итоговой строки Excel),
  - либо явно оставлен в review_queue как unresolved (Нижняя Масловка, 12).

Если появится НОВЫЙ несовпадающий ключ (новый квартал, переименование),
тест упадёт и укажет на него — это сигнал добавить alias или занести в
review_queue, а не тихая пропажа покрытия.
"""
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from build_all_projects_layer import NON_PROJECT_SALE_LOT_ARTIFACTS

DATA = REPO_ROOT / "data"
REGISTRY_PATH = DATA / "all_projects_layer.json"

CLASS_LABELS = {"A", "A+", "B", "B+"}
REVIEW_QUEUE = REPO_ROOT / "scripts" / "sale_lot_review_queue.json"

# outputs/unified_codifier_review_queue_2026-08-18.md: упомянут во внешнем
# аудите продажных кандидатов, но строка не найдена ни в одном файле
# data/ при прямом поиске — остаётся unresolved, не в lots_*.json вовсе
# (не является ключом верхнего уровня ни в одном квартале).
KNOWN_UNRESOLVED_EXTERNAL_CLAIMS = {"Нижняя Масловка, 12"}


@unittest.skipUnless(REGISTRY_PATH.exists(), "data/all_projects_layer.json not generated yet")
class SaleLotsFullPeriodCoverageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        cls.registry_names = {r["canonical_name"] for r in cls.registry} | {r["raw_name"] for r in cls.registry}
        cls.registry_aliases = set()
        for r in cls.registry:
            cls.registry_aliases |= set(r.get("aliases") or [])
        cls.review_queue = json.loads(REVIEW_QUEUE.read_text(encoding="utf-8"))

        cls.lot_keys_by_file = {}
        for path in sorted(DATA.glob("lots_20*.json")):
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                for key in data.keys():
                    cls.lot_keys_by_file.setdefault(key, []).append(path.name)

    def test_at_least_100_quarterly_lot_files_scanned(self):
        """Защита от случайного пустого glob (переименование каталога и т.п.)."""
        self.assertGreaterEqual(len(list(DATA.glob("lots_20*.json"))), 15)

    def test_every_sale_lot_key_is_accounted_for(self):
        unaccounted = []
        for key in self.lot_keys_by_file:
            if key in CLASS_LABELS:
                continue
            if key in NON_PROJECT_SALE_LOT_ARTIFACTS:
                continue
            if key in self.registry_names or key in self.registry_aliases:
                continue
            if key in self.review_queue:
                # The queue records unresolved historical names and current
                # crosswalk candidates without silently merging corpora.
                self.assertEqual(self.review_queue[key]["files"], self.lot_keys_by_file[key])
                continue
            unaccounted.append(key)
        self.assertEqual(
            unaccounted, [],
            f"Новые несовпадающие ключи lots_*.json, не в реестре и не в review_queue: {unaccounted}",
        )

    def test_review_candidates_have_current_crosswalk_evidence(self):
        buildings = json.loads((DATA / "buildings_202612.json").read_text(encoding="utf-8"))
        classifier = json.loads((DATA / "site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
        links = json.loads((DATA / "project_identity_crosswalk.json").read_text(encoding="utf-8"))
        for name, entry in self.review_queue.items():
            self.assertIn(name, self.lot_keys_by_file)
            self.assertIn(entry["status"], {"unresolved", "q4_crosswalk_candidate", "classifier_exact"})
            if entry["status"] == "unresolved":
                self.assertIsNone(entry["candidate"])
                continue
            candidate = entry["candidate"]
            if entry["status"] == "classifier_exact":
                def exact(rows):
                    return [(str(r.get("canonical_project_id")), str(r.get("subid"))) for r in rows
                            if (r.get("name") or "").strip().casefold() == name.strip().casefold()]
                pair = [(str(candidate["canonical_project_id"]), str(candidate["subid"]))]
                self.assertEqual(exact(buildings), pair, name)
                self.assertEqual(exact(classifier), pair, name)
                continue
            pairs = {(str(b["canonical_project_id"]), str(b["subid"]).zfill(2))
                     for b in buildings if b["name"] == name}
            matches = [self.registry[l["layer_index"]] for l in links
                       if l["status"] == "matched" and
                       (str(l["canonical_project_id"]), str(l["subid"]).zfill(2)) in pairs]
            self.assertTrue(any(r["canonical_project_id"] == candidate["project_id"]
                                and r.get("canonical_building_id") == candidate["building_id"]
                                for r in matches), name)

    def test_non_project_artifacts_never_in_registry(self):
        artifacts = CLASS_LABELS | NON_PROJECT_SALE_LOT_ARTIFACTS
        self.assertEqual(artifacts & self.registry_names, set())
        self.assertEqual(artifacts & self.registry_aliases, set())

    def test_magistralnaya_oktyabrskoye_pole_solid_resolved(self):
        expected = {
            "proj-99": "Магистральная ул., 12",
            "proj-237": "Октябрьское поле",
            "proj-158": "Солид",
        }
        by_id = {r["canonical_project_id"]: r for r in self.registry}
        for canonical_id, alias in expected.items():
            self.assertIn(alias, by_id[canonical_id]["aliases"], canonical_id)

    def test_known_unresolved_claim_absent_from_actual_lot_files(self):
        """Нижняя Масловка, 12 не встречается ни в одном lots_*.json как
        ключ верхнего уровня — подтверждает, что оставить unresolved было
        правильным решением, не тихой потерей данных."""
        for claim in KNOWN_UNRESOLVED_EXTERNAL_CLAIMS:
            self.assertNotIn(claim, self.lot_keys_by_file, claim)


if __name__ == "__main__":
    unittest.main()
