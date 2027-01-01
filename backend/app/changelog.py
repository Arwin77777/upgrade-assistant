"""Cuts a React Router changelog into single changes. No network, no database."""

import re
from dataclasses import dataclass, field

RELEASE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?")
HEADING = re.compile(r"(#{1,4}) (.+)")  # deeper headings stay inside the text
FENCE = re.compile(r"\s*(```|~~~)")
BULLET = re.compile(r"[-*] ")
BOLD_LABEL = re.compile(r"\*\*([^*]+)\*\*")

# Directly under these headings, every top-level bullet is a separate change.
# Under any other heading, including their subheadings, all the text is one change.
LIST_SECTION = re.compile(r"(Major|Minor|Patch|Unstable) Changes")
BREAKING_SECTION = re.compile(r"(Breaking|Major) Changes")
BREAKING_TEXT = re.compile(
    r"⚠️[^\n]*\bbreaking\b|\bbreaking bug\b|\b(is a|are) breaking changes?\b",
    re.IGNORECASE,
)

SKIPPED_SECTION = "Changes by Package"  # only links to other files
SKIPPED_LINE = re.compile(r"Date: |\*\*Full Changelog\*\*|⚠️ _\[Unstable features\]")


@dataclass(frozen=True)
class Change:
    section: str
    is_breaking: bool
    text: str


@dataclass
class Release:
    version: str
    major: int
    minor: int
    patch: int
    is_prerelease: bool
    changes: list[Change] = field(default_factory=list)


def is_breaking(section: str, text: str) -> bool:
    """True if the source itself calls the change breaking."""
    return bool(BREAKING_SECTION.search(section) or BREAKING_TEXT.search(text))


def parse_changelog(markdown: str) -> list[Release]:
    releases: list[Release] = []
    release: Release | None = None
    section = subsection = ""
    lines: list[str] = []
    in_code = False
    is_list = False

    def save_change() -> None:
        """Store the lines collected so far as one change."""
        text = "\n".join(lines).strip()
        lines.clear()
        if release is None or not text or section == SKIPPED_SECTION:
            return
        name = " > ".join(part for part in (section, subsection) if part)
        name = name or "Release notes"
        release.changes.append(Change(name, is_breaking(name, text), text))

    for line in markdown.splitlines():
        if FENCE.match(line):
            in_code = not in_code

        # Inside a code block, "# " and "- " are code, not headings or bullets.
        elif not in_code:
            if heading := HEADING.match(line):
                save_change()
                level, title = len(heading[1]), heading[2].strip()
                if level == 1:
                    release = None
                elif level == 2:
                    release = parse_release(title)
                    releases.append(release)
                if level <= 3:
                    section = title if level == 3 else ""
                    subsection = ""
                    is_list = bool(LIST_SECTION.match(section))
                else:
                    subsection = title
                    is_list = False
                continue
            if SKIPPED_LINE.match(line):
                continue
            if is_list and (label := BOLD_LABEL.fullmatch(line.strip())):
                save_change()
                subsection = label[1]
                continue
            if is_list and BULLET.match(line):
                save_change()

        lines.append(line)

    save_change()
    return releases


def parse_release(title: str) -> Release:
    match = RELEASE.fullmatch(title)
    if match is None:
        # Stop, because guessing here would file changes under the wrong version.
        raise ValueError(f"Not a version heading: {title!r}")
    major, minor, patch = (int(match[i]) for i in (1, 2, 3))
    return Release(title.removeprefix("v"), major, minor, patch, match[4] is not None)
