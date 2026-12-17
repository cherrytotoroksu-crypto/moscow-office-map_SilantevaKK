import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import build_public_site


class YandexPublicBuildTests(unittest.TestCase):
    def test_build_config_uses_deployment_key(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(build_public_site, "OUT_DIR", directory), patch.dict(
                os.environ, {"YANDEX_TILES_API_KEY": ' test"<key> '}
            ):
                build_public_site.build_map_config()
            content = (Path(directory) / "map-config.js").read_text(encoding="utf-8")
            payload = content.removeprefix("window.officeMapConfig = Object.freeze(").removesuffix(");\n")
            self.assertEqual(json.loads(payload)["yandexTilesKey"], 'test"<key>')

    def test_missing_key_keeps_fallback_available(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(build_public_site, "OUT_DIR", directory), patch.dict(
                os.environ, {"YANDEX_TILES_API_KEY": ""}
            ):
                build_public_site.build_map_config()
            self.assertIn('"yandexTilesKey": ""', (Path(directory) / "map-config.js").read_text())

    def test_logo_is_in_public_allowlist(self):
        self.assertTrue(any(p.fullmatch("yandex-logo-ru.svg") for p in build_public_site.ROOT_ALLOW_PATTERNS))


if __name__ == "__main__":
    unittest.main()
