"""Loading the same file again must not create duplicates or keep old text."""

from app.changelog import parse_changelog
from app.loader import Source, store

SOURCE = Source(
    package="demo",
    repo="example/demo",
    licence="MIT",
    branch="main",
    path="CHANGELOG.md",
    commit_sha="abc123",
)
CHANGELOG = """
## v2.0.0

### Major Changes

- Remove the old API
- Rename a hook

## v1.0.0

### Minor Changes

- Add a hook
"""


def texts(connection) -> list[str]:
    return [row[0] for row in connection.execute("SELECT text FROM changes ORDER BY text")]


def test_loading_twice_adds_nothing_the_second_time(connection):
    releases = parse_changelog(CHANGELOG)
    assert store(connection, SOURCE, releases) == (3, 0)
    assert store(connection, SOURCE, releases) == (0, 0)
    assert texts(connection) == ["- Add a hook", "- Remove the old API", "- Rename a hook"]


def test_an_edited_entry_replaces_the_old_one(connection):
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    edited = CHANGELOG.replace("Rename a hook", "Rename two hooks")
    assert store(connection, SOURCE, parse_changelog(edited)) == (1, 1)
    assert texts(connection) == ["- Add a hook", "- Remove the old API", "- Rename two hooks"]


def test_loading_one_file_keeps_the_changes_from_another(connection):
    other = Source("demo", "example/demo", "MIT", "v0", "CHANGELOG.md", "def456")
    store(connection, other, parse_changelog("## v0.9.0\n\n### Patch Changes\n\n- Old fix"))
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    assert "- Old fix" in texts(connection)
