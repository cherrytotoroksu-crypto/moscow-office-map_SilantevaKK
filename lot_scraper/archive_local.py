"""Collect locally and retain every parser result in a dated archive."""
import argparse
import contextlib
import csv
import datetime as dt
import json
import os
from pathlib import Path
import sys
import threading
import traceback
import uuid


def local_now():
    return dt.datetime.now().astimezone()


def csv_cell(value):
    # Prevent text from being interpreted as an Excel formula.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def export_lots(folder):
    fields = ("attempt", "time", "target", "project", "corpus", "site", "retry",
              "lot_id", "status", "area", "price_total", "price_m2", "floor", "finish", "terrace")
    with (folder / "lots.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        with (folder / "attempts.jsonl").open(encoding="utf-8") as src:
            for line in src:
                attempt = json.loads(line)
                for lot in (attempt["result"].get("lots") or []):
                    row = {k: attempt.get(k) for k in fields[:7]}
                    row.update({k: lot.get(k) for k in fields[7:]})
                    writer.writerow({k: csv_cell(v) for k, v in row.items()})


def run_archive(root, workers=4, timeout=90, recover=True):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    if (root / "_browsers").exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(root / "_browsers")
    started = local_now()
    folder = root / started.strftime("%Y-%m-%d") / (started.strftime("%H-%M-%S") + "-" + uuid.uuid4().hex[:8])
    folder.mkdir(parents=True)
    os.environ["OFFICE_SNAPSHOT_STORE"] = str(root / "_database")
    import snapshot_history as history
    import git_snapshot

    db = history.connect()
    try:
        empty = not db.execute("SELECT 1 FROM runs LIMIT 1").fetchone() and not db.execute(
            "SELECT 1 FROM target_state LIMIT 1").fetchone()
    finally:
        db.close()
    if empty:
        git_snapshot.seed()

    original_group = history.run_group
    entries = history.targets()
    lock = threading.Lock()
    attempt_count = 0
    manifest = {"started": started.isoformat(), "status": "running", "database": str(history.DB)}
    manifest_path = folder / "manifest.json"
    def save_manifest():
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    save_manifest()
    with (folder / "attempts.jsonl").open("a", encoding="utf-8") as attempts:
        def capture(indices, work_folder, group_timeout, retry=False):
            nonlocal attempt_count
            try:
                results = original_group(indices, work_folder, group_timeout, retry)
            except Exception as exc:
                write_results(indices, {i: {"lots": [], "error": str(exc)} for i in indices}, retry)
                raise
            write_results(indices, results, retry)
            return results

        def write_results(indices, results, retry):
            nonlocal attempt_count
            with lock:
                for i in indices:
                    target, _ = entries[i]
                    attempt_count += 1
                    entry = {"attempt": attempt_count, "time": local_now().isoformat(),
                             "target": history.key(target), "project": target.get("project"),
                             "corpus": target.get("corpus"), "site": target.get("site"),
                             "retry": retry, "result": results.get(i) or {"lots": [], "error": "Missing result"}}
                    attempts.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
                attempts.flush()
        history.run_group = capture
        try:
            recovery = folder / "source-recovery.json"
            if recover:
                import source_recovery
                try:
                    source_recovery.export(recovery)
                except Exception:
                    (folder / "recovery-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            history.collect(argparse.Namespace(workers=workers, timeout=timeout, include_auto=False))
            if recover and recovery.exists():
                source_recovery.merge(recovery)
            history.retry_failed(argparse.Namespace(workers=2, timeout=max(timeout, 120), site=None,
                                                   transient_only=True, include_auto=False))
            manifest["status"] = "completed"
        except Exception:
            manifest["status"] = "failed"
            (folder / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            raise
        finally:
            history.run_group = original_group
            manifest.update(finished=local_now().isoformat(), attempts=attempt_count)
            save_manifest()
            attempts.flush()
            export_lots(folder)
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.home() / "OfficeLotArchive")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--no-recovery", action="store_true")
    parser.add_argument("--log", action="store_true", help="Write console output to the archive")
    args = parser.parse_args()
    if args.workers < 1 or args.timeout < 1:
        parser.error("workers and timeout must be positive")
    if args.log:
        logs = args.root / "_logs"
        logs.mkdir(parents=True, exist_ok=True)
        with (logs / (local_now().strftime("%Y-%m-%d_%H-%M-%S") + ".log")).open("a", encoding="utf-8") as log:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                try:
                    print("Archive:", run_archive(args.root, args.workers, args.timeout, not args.no_recovery))
                except Exception:
                    traceback.print_exc()
                    sys.exit(1)
    else:
        print("Archive:", run_archive(args.root, args.workers, args.timeout, not args.no_recovery))
