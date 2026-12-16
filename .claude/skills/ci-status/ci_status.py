"""
Show GitHub Actions status for this repository without a token.

The unauthenticated fallback needs a publicly readable repository.
Resolve the repository from origin without printing the remote URL.

Usage:
  python .claude/skills/ci-status/ci_status.py            # last 10 runs on main
  python .claude/skills/ci-status/ci_status.py --branch X # runs on another branch
  python .claude/skills/ci-status/ci_status.py --limit 5
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import urlencode

API_ROOT = "https://api.github.com/repos"


def resolve_repo_slug() -> str:
    result = subprocess.run(
        ["git", "remote", "get-url", "origin"], check=False, capture_output=True, encoding="utf-8", errors="replace"
    )
    if result.returncode:
        sys.exit("Could not read the origin remote.")
    match = re.fullmatch(
        r"(?:(?:https?|ssh)://(?:[^/@\s]+@)?github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?/?",
        result.stdout.strip(), re.IGNORECASE,
    )
    if not match:
        sys.exit("Expected a GitHub origin remote.")
    return match.group(1)


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "importflow-ci-status"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 403:
            sys.exit("GitHub denied the request. Check repository visibility and API limits.")
        if error.code == 404:
            sys.exit("Repository not found or not public - the unauthenticated API cannot read it.")
        sys.exit(f"GitHub API request failed (HTTP {error.code}).")
    except urllib.error.URLError:
        sys.exit("GitHub API unavailable.")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch", default="main")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    sys.stdout.reconfigure(encoding="utf-8")

    repo = resolve_repo_slug()
    query = urlencode({"branch": args.branch, "per_page": args.limit})
    runs = fetch_json(f"{API_ROOT}/{repo}/actions/runs?{query}")["workflow_runs"]
    if not runs:
        print(f"No workflow runs on branch {args.branch}.")
        return 0

    print(f"Repository: {repo} | branch: {args.branch}\n")
    for run in runs:
        result = run["conclusion"] or run["status"]
        print(f"{run['created_at'][:16].replace('T', ' ')}  {result:<11}  {run['head_sha'][:7]}  {run['display_title'][:70]}")

    latest = runs[0]
    print(f"\nLatest run: {latest['html_url']}")
    if latest["conclusion"] not in ("failure", "cancelled", "timed_out"):
        return 0

    jobs = fetch_json(f"{API_ROOT}/{repo}/actions/runs/{latest['id']}/jobs")["jobs"]
    for job in jobs:
        failed_steps = [s for s in job.get("steps", []) if s["conclusion"] in ("failure", "cancelled", "timed_out")]
        for step in failed_steps:
            print(f"Failed: job '{job['name']}' -> step {step['number']} '{step['name']}'")
    print("Full logs need a signed-in browser: open the run URL above.")

    last_green = next(
        (r for r in runs if r["workflow_id"] == latest["workflow_id"] and r["conclusion"] == "success"),
        None,
    )
    print(f"Last green run of this workflow in this window: {last_green['created_at'][:10] + ' ' + last_green['head_sha'][:7] if last_green else 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
