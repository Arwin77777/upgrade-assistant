"""Cuts a migration guide into sections. No network, no database."""

import re

from app.changelog import FENCE, Change, Release, is_breaking, parse_release

HEADING = re.compile(r"(#{1,3}) (.+)")  # deeper headings stay inside the text
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
LINK_TARGET = re.compile(r"\[[^\]]+\]: \S+")  # the list of URLs at the end of the file


def parse_guide(markdown: str, version: str) -> Release:
    """Return the guide as changes of the version it upgrades to."""
    release = parse_release(version)
    section = subsection = ""
    lines: list[str] = []
    in_code = False

    def save_section() -> None:
        text = "\n".join(lines).strip()
        lines.clear()
        if text:
            name = " > ".join(part for part in (section, subsection) if part)
            release.changes.append(Change(name, is_breaking(name, text), text))

    for line in FRONT_MATTER.sub("", markdown).splitlines():
        if FENCE.match(line):
            in_code = not in_code
        elif not in_code:
            if heading := HEADING.match(line):
                save_section()
                title = heading[2].strip()
                if len(heading[1]) == 3:
                    subsection = title
                else:
                    section, subsection = title, ""
                continue
            if LINK_TARGET.match(line):
                continue
        lines.append(line)

    save_section()
    return release
