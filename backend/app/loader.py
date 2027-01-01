"""Downloads changelogs and migration guides into Postgres. Run: python -m app.loader"""

import hashlib
import os
from dataclasses import dataclass
from urllib.request import urlopen

import psycopg

from app.changelog import Release, parse_changelog
from app.guide import parse_guide


@dataclass(frozen=True)
class Source:
    package: str
    repo: str
    licence: str
    branch: str
    path: str
    commit_sha: str
    guide_to: str | None = None  # for a guide: the version it upgrades to

    @property
    def kind(self) -> str:
        return "guide" if self.guide_to else "changelog"

    @property
    def raw_url(self) -> str:
        return f"https://raw.githubusercontent.com/{self.repo}/{self.commit_sha}/{self.path}"

    @property
    def source_url(self) -> str:
        return f"https://github.com/{self.repo}/blob/{self.branch}/{self.path}"


# The commit is fixed, so everyone who runs this gets the same data.
# To pick up newer releases, change commit_sha and run the loader again.
SOURCES = [
    Source(
        package="react-router",
        repo="remix-run/react-router",
        licence="MIT",
        branch="main",
        path="CHANGELOG.md",
        commit_sha="30e51948fba1cbb78ea9f0744b2b439b046e8707",
    ),
    Source(
        package="react-router",
        repo="remix-run/react-router",
        licence="MIT",
        branch="v6",
        path="CHANGELOG.md",
        commit_sha="0a2878cf934908b0827efe3e2915ec6d893a9990",
    ),
    Source(
        package="react-router",
        repo="remix-run/react-router",
        licence="MIT",
        branch="v7",
        path="docs/upgrading/v6.md",
        commit_sha="260286f793fe5610a2aaee2aaf040c01888ef70d",
        guide_to="7.0.0",
    ),
    Source(
        package="react-router",
        repo="remix-run/react-router",
        licence="MIT",
        branch="main",
        path="docs/upgrading/v7.md",
        commit_sha="30e51948fba1cbb78ea9f0744b2b439b046e8707",
        guide_to="8.0.0",
    ),
]


def download(url: str) -> str:
    with urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def parse(source: Source, markdown: str) -> list[Release]:
    if source.guide_to:
        return [parse_guide(markdown, source.guide_to)]
    return parse_changelog(markdown)


def store(
    connection: psycopg.Connection, source: Source, releases: list[Release]
) -> tuple[int, int]:
    """Make the database match the file. Returns (changes added, changes removed)."""
    package_id = connection.execute(
        """
        INSERT INTO packages (name, repo, licence) VALUES (%s, %s, %s)
        ON CONFLICT (name) DO UPDATE SET repo = EXCLUDED.repo, licence = EXCLUDED.licence
        RETURNING id
        """,
        (source.package, source.repo, source.licence),
    ).fetchone()[0]

    document_id = connection.execute(
        """
        INSERT INTO documents (package_id, kind, source_url, commit_sha)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (source_url)
        DO UPDATE SET commit_sha = EXCLUDED.commit_sha, fetched_at = now()
        RETURNING id
        """,
        (package_id, source.kind, source.source_url, source.commit_sha),
    ).fetchone()[0]

    added = 0
    current_ids = []
    for release in releases:
        version_id = connection.execute(
            """
            INSERT INTO versions (package_id, version, major, minor, patch, is_prerelease)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (package_id, version) DO UPDATE SET version = EXCLUDED.version
            RETURNING id
            """,
            (
                package_id,
                release.version,
                release.major,
                release.minor,
                release.patch,
                release.is_prerelease,
            ),
        ).fetchone()[0]

        for change in release.changes:
            # xmax = 0 is how Postgres shows that the row is new, not updated.
            change_id, is_new = connection.execute(
                """
                INSERT INTO changes
                    (document_id, version_id, section, is_breaking, text, content_hash)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (document_id, version_id, section, content_hash)
                DO UPDATE SET is_breaking = EXCLUDED.is_breaking
                RETURNING id, xmax = 0
                """,
                (
                    document_id,
                    version_id,
                    change.section,
                    change.is_breaking,
                    change.text,
                    hashlib.sha256(change.text.encode("utf-8")).hexdigest(),
                ),
            ).fetchone()
            current_ids.append(change_id)
            added += is_new

    # Remove changes that were edited or deleted in a newer copy of the file.
    removed = connection.execute(
        "DELETE FROM changes WHERE document_id = %s AND NOT id = ANY(%s)",
        (document_id, current_ids),
    ).rowcount
    return added, removed


def main() -> None:
    # One transaction: if any file fails, nothing is saved.
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        for source in SOURCES:
            releases = parse(source, download(source.raw_url))
            added, removed = store(connection, source, releases)
            total = sum(len(release.changes) for release in releases)
            print(
                f"{source.package} {source.path} ({source.branch}): {len(releases)} versions, "
                f"{total} changes read, {added} added, {removed} removed"
            )


if __name__ == "__main__":
    main()
