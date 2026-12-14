"""Updates the visitor guestbook table inside README.md from a GitHub Issue."""

from datetime import datetime, timezone
import os
import re
from pathlib import Path

README_PATH = Path("README.md")
START_MARKER = "<!-- GUESTBOOK:START -->"
END_MARKER = "<!-- GUESTBOOK:END -->"
MAX_ENTRIES = 10


def sanitize(text: str, max_len: int = 140) -> str:
    """Strip unsafe markdown/HTML characters and collapse whitespace."""
    cleaned = re.sub(r"[<>`|\r\n]+", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3].rstrip() + "..."
    return cleaned


def main() -> None:
    author = os.environ.get("ISSUE_AUTHOR", "").strip()
    title = os.environ.get("ISSUE_TITLE", "").strip()
    body = os.environ.get("ISSUE_BODY", "").strip()

    if not author:
        raise ValueError("ISSUE_AUTHOR is required")

    raw_message = body if body and body.lower() != "leave your message here!" else re.sub(
        r"^guestbook:\s*", "", title, flags=re.IGNORECASE
    )
    message = sanitize(raw_message) or "Dropped by to say hello!"
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    content = README_PATH.read_text(encoding="utf-8")
    if START_MARKER not in content or END_MARKER not in content:
        raise ValueError("Guestbook markers not found in README.md")

    before, rest = content.split(START_MARKER, 1)
    middle, after = rest.split(END_MARKER, 1)

    existing_rows = [
        line.strip()
        for line in middle.splitlines()
        if line.strip().startswith("| [@")
    ]
    new_row = f"| [@{author}](https://github.com/{author}) | {message} | {date_str} |"
    rows = [new_row] + existing_rows[: MAX_ENTRIES - 1]

    table = "\n".join(
        [
            "",
            "| Visitor | Note | Date |",
            "| :--- | :--- | :---: |",
            *rows,
            "",
        ]
    )
    README_PATH.write_text(f"{before}{START_MARKER}{table}{END_MARKER}{after}", encoding="utf-8")


if __name__ == "__main__":
    main()
