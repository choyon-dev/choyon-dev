#!/usr/bin/env python3
"""Sync pinned GitHub repositories into README.md between FEATURED_REPOS markers."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
README_PATH = ROOT_DIR / "README.md"
OVERRIDES_PATH = ROOT_DIR / ".github" / "featured-overrides.json"

START_MARKER = "<!-- FEATURED_REPOS:START -->"
END_MARKER = "<!-- FEATURED_REPOS:END -->"

TOPIC_LABELS = {
    "nextjs": "Next.js",
    "next-js": "Next.js",
    "react": "React",
    "reactjs": "React",
    "typescript": "TypeScript",
    "typescript-react": "TypeScript",
    "javascript": "JavaScript",
    "nodejs": "Node.js",
    "node-js": "Node.js",
    "express": "Express",
    "expressjs": "Express",
    "mongodb": "MongoDB",
    "mongoose": "Mongoose",
    "tailwindcss": "Tailwind CSS",
    "tailwind-css": "Tailwind CSS",
    "stripe": "Stripe",
    "docker": "Docker",
    "redis": "Redis",
    "playwright": "Playwright",
    "prisma": "Prisma",
    "postgresql": "PostgreSQL",
    "firebase": "Firebase",
    "better-auth": "Better Auth",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "scss": "SCSS",
    "php": "PHP",
}

PINNED_QUERY = """
query($login: String!, $first: Int!) {
  user(login: $login) {
    pinnedItems(first: $first, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          description
          url
          homepageUrl
          isPrivate
          primaryLanguage {
            name
          }
          languages(first: 4, orderBy: { field: SIZE, direction: DESC }) {
            nodes {
              name
            }
          }
          repositoryTopics(first: 6) {
            nodes {
              topic {
                name
              }
            }
          }
        }
      }
    }
  }
}
"""


def escape_table_cell(value: Any) -> str:
    """Sanitize text so markdown table cells stay on a single unbroken line."""
    text = str(value or "")
    text = text.replace("|", "\\|")
    text = re.sub(r"\r?\n+", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def format_stack_tags(repo: dict[str, Any], override: dict[str, Any] | None = None) -> list[str]:
    """Build up to 4 normalized stack badges from override, topics, and languages."""
    override = override or {}
    if isinstance(override.get("stack"), list) and override["stack"]:
        return [str(item) for item in override["stack"]]

    tags: list[str] = []
    seen: set[str] = set()

    def add_tag(raw: str | None) -> None:
        if not raw:
            return
        normalized = TOPIC_LABELS.get(str(raw).lower(), str(raw))
        key = normalized.lower()
        if key not in seen:
            seen.add(key)
            tags.append(normalized)

    for topic in repo.get("topics") or []:
        if str(topic).lower() in TOPIC_LABELS:
            add_tag(TOPIC_LABELS[str(topic).lower()])

    for lang in repo.get("languages") or []:
        add_tag(lang)

    if not tags and repo.get("primaryLanguage"):
        add_tag(repo["primaryLanguage"])

    return tags[:4]


def build_repo_row(repo: dict[str, Any], override: dict[str, Any] | None = None) -> str:
    """Render one markdown table row for a pinned repository."""
    override = override or {}
    title = escape_table_cell(override.get("title") or repo["name"])
    raw_desc = (
        override.get("description")
        or repo.get("description")
        or (
            f"Software project built with {repo['primaryLanguage']}"
            if repo.get("primaryLanguage")
            else "Software project on GitHub"
        )
    )
    description = escape_table_cell(raw_desc)

    stack_tags = format_stack_tags(repo, override)
    stack_cell = (
        " ".join(f"`{escape_table_cell(tag)}`" for tag in stack_tags)
        if stack_tags
        else "`GitHub`"
    )

    extra_links = override.get("extraLinks") or []
    repo_label = override.get("repoLabel") or ("Client →" if extra_links else "Repository →")
    links = [f"[{escape_table_cell(repo_label)}]({repo['url']})"]

    for extra in extra_links:
        if extra.get("label") and extra.get("url"):
            links.append(f"[{escape_table_cell(extra['label'])}]({extra['url']})")

    live_url = override.get("liveUrl") or repo.get("homepageUrl") or ""
    if re.match(r"^https?://", live_url, re.IGNORECASE):
        links.append(f"[Live →]({live_url})")

    return f"| **{title}** | {description} | {stack_cell} | {' · '.join(links)} |"


def render_featured_table(
    repos: list[dict[str, Any]], overrides: dict[str, dict[str, Any]] | None = None
) -> str:
    """Render the full markdown table for all pinned repositories."""
    overrides = overrides or {}
    lines = [
        "| Repository | Description | Stack | Link |",
        "|---|---|---|---|",
    ]
    for repo in repos:
        lines.append(build_repo_row(repo, overrides.get(repo["name"], {})))
    return "\n".join(lines)


def replace_marker_section(readme_content: str, table_markdown: str) -> str:
    """Replace only the content between FEATURED_REPOS markers."""
    start_idx = readme_content.find(START_MARKER)
    end_idx = readme_content.find(END_MARKER)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        raise ValueError(
            f"Could not find valid {START_MARKER} ... {END_MARKER} markers in README.md"
        )
    before = readme_content[: start_idx + len(START_MARKER)]
    after = readme_content[end_idx:]
    return f"{before}\n{table_markdown}\n{after}"


def fetch_pinned_via_graphql(username: str, max_items: int, token: str) -> list[dict[str, Any]]:
    """Fetch pinned repositories via GitHub GraphQL API (supports private repos with PAT)."""
    body = json.dumps(
        {"query": PINNED_QUERY, "variables": {"login": username, "first": max_items}}
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "choyon-dev-featured-sync",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    if payload.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {payload['errors']}")

    nodes = (
        payload.get("data", {})
        .get("user", {})
        .get("pinnedItems", {})
        .get("nodes", [])
    )
    repos: list[dict[str, Any]] = []
    for node in nodes:
        if not node:
            continue
        repos.append(
            {
                "name": node["name"],
                "description": node.get("description") or "",
                "url": node["url"],
                "homepageUrl": node.get("homepageUrl") or "",
                "primaryLanguage": (node.get("primaryLanguage") or {}).get("name") or "",
                "languages": [
                    lang["name"]
                    for lang in (node.get("languages") or {}).get("nodes", [])
                    if lang.get("name")
                ],
                "topics": [
                    t["topic"]["name"]
                    for t in (node.get("repositoryTopics") or {}).get("nodes", [])
                    if (t.get("topic") or {}).get("name")
                ],
            }
        )
    return repos


def fetch_pinned_without_token(username: str, max_items: int) -> list[dict[str, Any]]:
    """Fallback for tokenless local runs: read public pinned repo names and REST metadata."""
    profile_req = urllib.request.Request(
        f"https://github.com/{urllib.parse.quote(username)}",
        headers={"User-Agent": "choyon-dev-featured-sync"},
    )
    with urllib.request.urlopen(profile_req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    repo_names = re.findall(r'<span class="repo"[^>]*>\s*([^<\s]+)\s*</span>', html)[:max_items]
    repos: list[dict[str, Any]] = []
    for name in repo_names:
        repo_req = urllib.request.Request(
            f"https://api.github.com/repos/{urllib.parse.quote(username)}/{urllib.parse.quote(name)}",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "choyon-dev-featured-sync",
            },
        )
        with urllib.request.urlopen(repo_req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        repos.append(
            {
                "name": data["name"],
                "description": data.get("description") or "",
                "url": data["html_url"],
                "homepageUrl": data.get("homepage") or "",
                "primaryLanguage": data.get("language") or "",
                "languages": [data["language"]] if data.get("language") else [],
                "topics": data.get("topics") or [],
            }
        )
    return repos


def main() -> int:
    dry_run = "--dry-run" in sys.argv[1:]
    config: dict[str, Any] = (
        json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
        if OVERRIDES_PATH.exists()
        else {"username": "choyon-dev", "maxItems": 6, "overrides": {}}
    )

    username = os.environ.get("GITHUB_USERNAME") or config.get("username") or "choyon-dev"
    max_items = int(config.get("maxItems") or 6)
    token = os.environ.get("GH_PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

    repos = (
        fetch_pinned_via_graphql(username, max_items, token)
        if token
        else fetch_pinned_without_token(username, max_items)
    )
    if not repos:
        print("No pinned repositories found; leaving README.md unchanged.")
        return 0

    table_markdown = render_featured_table(repos, config.get("overrides") or {})
    if dry_run:
        print(table_markdown)
        return 0

    current_readme = README_PATH.read_text(encoding="utf-8")
    updated_readme = replace_marker_section(current_readme, table_markdown)
    if current_readme == updated_readme:
        print("Featured Repositories already up to date.")
        return 0

    README_PATH.write_text(updated_readme, encoding="utf-8")
    print(f"Updated Featured Repositories with {len(repos)} pinned repo(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
