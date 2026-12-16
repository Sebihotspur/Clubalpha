#!/usr/bin/env python3
"""Refresh the linked production site only when its public football data changes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[2]
PROJECT = "clubalpha-club-form-v1"
PRODUCTION = f"https://{PROJECT}.vercel.app"
PUBLIC_DATA = ("dashboard", "matchups")


def material_data(name, payload):
    if name != "dashboard":
        return payload
    # A repeat check of the same scoreboard does not merit a deployment.
    scoreboard = dict(payload["ucl"])
    scoreboard.pop("captured_at_utc", None)
    return {**payload, "ucl": scoreboard}


def live_data(name):
    url = f"{PRODUCTION}/data/{name}.json?refresh={time.time_ns()}"
    with urlopen(url, timeout=15) as response:
        return json.load(response)


def local_data(source):
    return {
        name: json.loads((source / f"data/{name}.json").read_text())
        for name in PUBLIC_DATA
    }


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vercel-cli", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    args = parser.parse_args()

    if subprocess.check_output(("git", "status", "--porcelain"), cwd=ROOT).strip():
        raise SystemExit("Commit the verified site inputs first; refusing to publish a dirty worktree.")
    link = ROOT / ".vercel/project.json"
    if not link.is_file() or json.loads(link.read_text()).get("projectName") != PROJECT:
        raise SystemExit("Clubalpha's existing production project isn't linked; no deploy attempted.")
    if not args.vercel_cli.is_file() or not args.node.is_file():
        raise SystemExit("The configured Vercel CLI or Node binary is missing.")

    run(sys.executable, "web/scripts/build_site_data.py")
    public = ROOT / "web/public"
    data = local_data(public)
    if all(material_data(name, data[name]) == material_data(name, live_data(name))
           for name in PUBLIC_DATA):
        print("Clubalpha is up to date; no material public data change.")
        return

    run(sys.executable, "-m", "unittest", "discover", "-s", "tests")
    if any(path.is_symlink() for path in public.rglob("*")):
        raise SystemExit("Refusing to upload symbolic links from the public directory.")
    with TemporaryDirectory(prefix="clubalpha-site-") as temp:
        staging = Path(temp)
        # Stage only the generated website and its existing deployment configuration.
        shutil.copytree(public, staging / "web/public")
        (staging / ".vercel").mkdir()
        shutil.copy2(link, staging / ".vercel/project.json")
        shutil.copy2(ROOT / "vercel.json", staging / "vercel.json")
        expected = local_data(staging / "web/public")
        release_commit = subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=ROOT, text=True).strip()
        release_hashes = {
            name: sha256((staging / f"web/public/data/{name}.json").read_bytes()).hexdigest()
            for name in PUBLIC_DATA
        }
        run(str(args.node), str(args.vercel_cli), "deploy", "--prod", "--yes", cwd=staging)

    for attempt in range(3):
        if all(live_data(name) == expected[name] for name in PUBLIC_DATA):
            print(f"Verified updated production data at {PRODUCTION}")
            print(json.dumps({
                "source_commit": release_commit,
                "verified_production_alias": PRODUCTION,
                "local_asset_sha256": release_hashes,
            }))
            return
        if attempt < 2:
            time.sleep(2)
    raise SystemExit("Deployment returned, but the public site data did not match the release.")


if __name__ == "__main__":
    main()
