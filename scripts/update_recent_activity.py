"""Refresh the single-line "Recently pushed" strip in README.md.

Queries public non-fork, non-archived repositories owned by USER, skips
meta/practice repos listed in IGNORE_REPOS, and updates the content between
<!-- RECENT:START --> and <!-- RECENT:END --> in README.md.

    GITHUB_TOKEN=... python3 scripts/update_recent_activity.py [path/to/README.md]
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

USER = "whanyu1212"
README = Path(__file__).resolve().parent.parent / "README.md"
IGNORE_REPOS = {USER, "mental-gym"}
LIMIT = 3

START_MARKER = "<!-- RECENT:START -->"
END_MARKER = "<!-- RECENT:END -->"


def fetch_recent_repos() -> list[dict]:
    url = f"https://api.github.com/users/{USER}/repos?type=owner&sort=pushed&per_page=30"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USER}-profile-updater",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        repos = json.loads(resp.read().decode("utf-8"))

    picked: list[dict] = []
    for repo in repos:
        if repo.get("fork") or repo.get("archived") or repo.get("private"):
            continue
        if repo["name"] in IGNORE_REPOS:
            continue
        picked.append(repo)
        if len(picked) == LIMIT:
            break
    return picked


def format_strip(repos: list[dict]) -> str:
    items: list[str] = []
    for repo in repos:
        pushed = datetime.strptime(repo["pushed_at"], "%Y-%m-%dT%H:%M:%SZ")
        date_str = pushed.strftime("%b %d").replace(" 0", " ")
        items.append(f"[{repo['name']}]({repo['html_url']}) *({date_str})*")
    return "**Recently pushed:** " + " · ".join(items)


def update_readme(readme_path: Path, strip: str) -> bool:
    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(content):
        raise SystemExit(f"Could not find {START_MARKER} ... {END_MARKER} in {readme_path}")

    replacement = f"{START_MARKER}\n{strip}\n{END_MARKER}"
    updated = pattern.sub(replacement, content, count=1)
    if updated != content:
        readme_path.write_text(updated, encoding="utf-8")
        return True
    return False


def main() -> None:
    readme_path = Path(sys.argv[1]) if len(sys.argv) > 1 else README
    repos = fetch_recent_repos()
    if not repos:
        raise SystemExit("No eligible public repositories found")
    strip = format_strip(repos)
    changed = update_readme(readme_path, strip)
    status = "Updated" if changed else "Already current"
    print(f"{status}: {strip}")


if __name__ == "__main__":
    main()
