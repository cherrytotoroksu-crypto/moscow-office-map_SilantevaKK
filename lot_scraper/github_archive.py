"""Download the published GitHub lot history at a pinned commit, read-only."""
import argparse
import base64
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import uuid

API = "https://api.github.com/repos/cherrytotoroksu-crypto/moscow-office-map_SilantevaKK"


def api_client():
    env = os.environ.copy()
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    credential = subprocess.run(["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n", text=True, capture_output=True,
        check=True, timeout=30, env=env)
    values = dict(line.split("=", 1) for line in credential.stdout.splitlines() if "=" in line)
    token = values.get("password")
    if not token:
        raise RuntimeError("GitHub credential unavailable")

    def get(url):
        if not url.startswith("https://api.github.com/"):
            raise ValueError("Unexpected API URL")
        request = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
            "User-Agent": "office-lot-local-archive"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    return get


def archive(folder, sha=None, get=None):
    get = get or api_client()
    sha = sha or get(API + "/branches/main")["commit"]["sha"]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    count = 0
    def visit(path, relative):
        nonlocal count
        items = get(API + "/contents/" + path + "?ref=" + sha)
        if not isinstance(items, list):
            raise ValueError("Expected directory")
        for item in items:
            name = item["name"]
            if name in (".", "..") or "/" in name or "\\" in name:
                raise ValueError("Unsafe filename")
            dest = relative / name
            if item["type"] == "dir":
                visit(path + "/" + name, dest)
            elif item["type"] == "file":
                obj = get(item["git_url"])
                if obj.get("encoding") != "base64":
                    raise ValueError("Unexpected file encoding")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(base64.b64decode(obj["content"]))
                count += 1
    visit("data/lot_history", folder / "lot_history")
    (folder / "manifest.json").write_text(json.dumps({
        "commit": sha, "downloaded": dt.datetime.now().astimezone().isoformat(), "files": count
    }, indent=2), encoding="utf-8")
    return count


def sync(root):
    """Backfill each published commit, including runs missed while the PC was off."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    saved = set()
    for manifest in root.glob("????-??-??/GitHub-*/manifest.json"):
        try:
            saved.add(json.loads(manifest.read_text(encoding="utf-8"))["commit"])
        except (ValueError, KeyError, OSError):
            continue
    get = api_client()
    commits = []
    page = 1
    while True:
        items = get(API + f"/commits?path=data/lot_history/index.json&per_page=100&page={page}")
        commits.extend(items)
        if len(items) < 100:
            break
        page += 1
    downloaded = 0
    moscow = dt.timezone(dt.timedelta(hours=3))
    for commit in reversed(commits):
        sha = commit["sha"]
        if sha in saved:
            continue
        time = dt.datetime.fromisoformat(commit["commit"]["committer"]["date"].replace("Z", "+00:00")).astimezone(moscow)
        parent = root / time.strftime("%Y-%m-%d")
        final = parent / ("GitHub-" + time.strftime("%H-%M-%S") + "-" + sha[:12])
        partial = parent / (".github-partial-" + uuid.uuid4().hex)
        archive(partial, sha, get)
        partial.rename(final)
        saved.add(sha)
        downloaded += 1
        print("Archived", sha[:12], final)
    print("New GitHub snapshots:", downloaded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.home() / "OfficeLotArchive")
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--log", action="store_true")
    args = parser.parse_args()
    if args.log:
        logs = args.root / "_logs"
        logs.mkdir(parents=True, exist_ok=True)
        with (logs / "github-sync.log").open("a", encoding="utf-8") as log:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                try:
                    sync(args.root) if args.sync else None
                except Exception:
                    import traceback
                    traceback.print_exc()
                    sys.exit(1)
        sys.exit(0)
    if args.sync:
        sync(args.root)
        sys.exit(0)
    now = dt.datetime.now().astimezone()
    destination = args.root / now.strftime("%Y-%m-%d") / (
        "GitHub-" + now.strftime("%H-%M-%S") + "-" + uuid.uuid4().hex[:8])
    print("Downloaded", archive(destination), "files to", destination)
