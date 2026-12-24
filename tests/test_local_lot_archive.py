import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lot_scraper"))
import archive_local
import github_archive


class LocalArchiveTests(unittest.TestCase):
    def test_keeps_repeated_and_failed_results(self):
        history = types.ModuleType("snapshot_history")
        history.DB = Path("test.sqlite3")
        history.connect = lambda: MagicMock()
        history.connect.return_value = None
        history.key = lambda target: "1|01"
        history.targets = lambda: [({"project": "Test", "site": "test"}, False)]
        history.run_group = lambda indices, folder, timeout, retry=False: {
            0: {"lots": [] if retry else [{"lot_id": "A", "price_total": 123}], "error": "timeout" if retry else None}
        }
        history.collect = lambda args: history.run_group([0], None, 1)
        history.retry_failed = lambda args: history.run_group([0], None, 1, True)
        git_snapshot = types.ModuleType("git_snapshot")
        git_snapshot.seed = lambda: None
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {
            "snapshot_history": history, "git_snapshot": git_snapshot
        }):
            folder = archive_local.run_archive(tmp, recover=False)
            entries = [json.loads(line) for line in (folder / "attempts.jsonl").read_text(encoding="utf8").splitlines()]
            self.assertEqual(len(entries), 2)
            self.assertTrue(entries[1]["retry"])
            self.assertEqual(entries[1]["result"]["error"], "timeout")
            self.assertTrue((folder / "lots.csv").exists())
            self.assertEqual(json.loads((folder / "manifest.json").read_text(encoding="utf8"))["status"], "completed")

    def test_csv_formula_is_escaped(self):
        self.assertEqual(archive_local.csv_cell("=1+1"), "'=1+1")
        self.assertEqual(archive_local.csv_cell(123), 123)

    def test_github_sync_backfills_once(self):
        commits = [{"sha": "a" * 40, "commit": {"committer": {"date": "2026-12-19T22:00:00Z"}}}]
        def download(folder, sha, get):
            folder.mkdir(parents=True)
            (folder / "manifest.json").write_text(json.dumps({"commit": sha}), encoding="utf8")
        with tempfile.TemporaryDirectory() as tmp, patch.object(github_archive, "api_client", return_value=lambda url: commits), \
                patch.object(github_archive, "archive", side_effect=download) as archive:
            github_archive.sync(tmp)
            github_archive.sync(tmp)
            self.assertEqual(archive.call_count, 1)
            self.assertTrue(list(Path(tmp).glob("2026-12-20/GitHub-*/manifest.json")))


if __name__ == "__main__":
    unittest.main()
