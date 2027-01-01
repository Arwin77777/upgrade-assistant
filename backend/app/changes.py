"""Finds the changes between two versions of a package."""

import re

import psycopg
from pydantic import BaseModel

VersionNumbers = tuple[int, int, int]


class ChangeOut(BaseModel):
    version: str
    kind: str  # changelog or guide
    section: str
    is_breaking: bool
    text: str
    source_url: str


class UpgradeOut(BaseModel):
    package: str
    from_version: str
    to_version: str
    total: int
    labelled_breaking: int
    changes: list[ChangeOut]


# Shared by the list and the search, so both use the same version rule.
FROM_CHANGES = """
    FROM versions v
    JOIN packages p ON p.id = v.package_id
    JOIN changes c ON c.version_id = v.id
    JOIN documents d ON d.id = c.document_id
    WHERE p.name = %(package)s
      AND NOT v.is_prerelease
      -- Postgres compares these left to right: major, then minor, then patch.
      AND (v.major, v.minor, v.patch) >  (%(from_major)s, %(from_minor)s, %(from_patch)s)
      AND (v.major, v.minor, v.patch) <= (%(to_major)s, %(to_minor)s, %(to_patch)s)
"""
CHANGE_COLUMNS = """
    v.version, d.kind, c.section, c.is_breaking, c.text, d.source_url, d.commit_sha
"""


def range_values(package: str, start: VersionNumbers, end: VersionNumbers) -> dict:
    """The values that FROM_CHANGES needs."""
    return {
        "package": package,
        "from_major": start[0],
        "from_minor": start[1],
        "from_patch": start[2],
        "to_major": end[0],
        "to_minor": end[1],
        "to_patch": end[2],
    }


def parse_version(version: str) -> VersionNumbers:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def package_exists(connection: psycopg.Connection, package: str) -> bool:
    row = connection.execute("SELECT 1 FROM packages WHERE name = %s", (package,))
    return row.fetchone() is not None


def version_exists(connection: psycopg.Connection, package: str, version: str) -> bool:
    row = connection.execute(
        """
        SELECT 1
        FROM versions v
        JOIN packages p ON p.id = v.package_id
        WHERE p.name = %s AND v.version = %s
        """,
        (package, version),
    )
    return row.fetchone() is not None


def find_changes(
    connection: psycopg.Connection,
    package: str,
    from_version: VersionNumbers,
    to_version: VersionNumbers,
    breaking_only: bool = False,
) -> list[ChangeOut]:
    """Changes after from_version, up to and including to_version."""
    rows = connection.execute(
        f"""
        SELECT {CHANGE_COLUMNS}
        {FROM_CHANGES}
          AND (c.is_breaking OR NOT %(breaking_only)s)
        ORDER BY v.major, v.minor, v.patch, c.id
        """,
        {
            **range_values(package, from_version, to_version),
            "breaking_only": breaking_only,
        },
    )
    return [to_change(row) for row in rows]


def to_change(row: dict) -> ChangeOut:
    return ChangeOut(
        version=row["version"],
        kind=row["kind"],
        section=row["section"],
        is_breaking=row["is_breaking"],
        text=row["text"],
        source_url=link_to_source(row),
    )


def link_to_source(row: dict) -> str:
    """Link to the right heading, in the exact copy of the file we loaded."""
    file_url = re.sub(
        r"/blob/[^/]+/", f"/blob/{row['commit_sha']}/", row["source_url"], count=1
    )
    if row["kind"] == "guide":
        heading = row["section"].split(" > ")[-1]
    else:
        heading = f"v{row['version']}"
    return f"{file_url}#{heading_anchor(heading)}"


def heading_anchor(heading: str) -> str:
    """The name GitHub gives a heading in links: "Update to v6.x" is "update-to-v6x"."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
