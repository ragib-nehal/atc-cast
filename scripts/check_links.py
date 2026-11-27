"""Fail if a relative Markdown link points to a missing file or heading.

Usage: python3 scripts/check_links.py [repo-root]
External links (with a URL scheme) are not fetched.
"""

import re
import sys
from pathlib import Path

LINK = re.compile(r"\]\(([^)\s]+)\)")
SKIP = {".git", ".venv", "node_modules"}


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lowercase, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def anchors(path: Path) -> set[str]:
    return {slug(line.lstrip("#")) for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("#")}


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    checked, broken = 0, []
    for page in sorted(root.rglob("*.md")):
        if SKIP & set(page.relative_to(root).parts) or any(p.endswith(".egg-info") for p in page.parts):
            continue
        for target in LINK.findall(page.read_text(encoding="utf-8")):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            path, _, anchor = target.partition("#")
            resolved = (page.parent / path).resolve()
            checked += 1
            where = f"{page.relative_to(root)} -> {target}"
            if not resolved.exists():
                broken.append(f"missing file: {where}")
            elif anchor and resolved.suffix == ".md" and anchor not in anchors(resolved):
                broken.append(f"missing heading: {where}")
    print("\n".join(broken))
    print(f"{checked} relative links checked, {len(broken)} broken")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
