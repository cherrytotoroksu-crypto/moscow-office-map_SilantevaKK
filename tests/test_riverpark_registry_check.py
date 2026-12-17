import importlib.util
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'scripts/check_riverpark_office_registry.py'
spec = importlib.util.spec_from_file_location('riverpark_registry_check', PATH)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class RiverParkRegistryCheckTests(unittest.TestCase):
    def test_extracts_only_explicit_office_rows(self):
        text = ('1\nНежилое помещение\n2\n1\n40.10\nОфисное помещение 40.10\n'
                '2\nНежилое помещение\n2\n1\n42.00\nОфисное помещение 42.00')
        self.assertEqual(checker.extract_office_numbers(text), ({'1:2': '1-2'}, 2))

    def test_rejects_duplicate_or_unparsed_office_rows(self):
        row = '1 Нежилое помещение 2 1 40.10 Офисное помещение 40.10'
        for text in (row + '\n' + row, row + '\nОфисное помещение'):
            with self.assertRaises(ValueError):
                checker.extract_office_numbers(text)
