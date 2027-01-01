"""Version ranges and errors, tested through the real API and real SQL."""

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row, tuple_row

from app.changelog import parse_changelog
from app.changes import heading_anchor
from app.db import get_connection
from app.loader import Source, parse, store
from app.main import app

SOURCE = Source(
    package="demo",
    repo="example/demo",
    licence="MIT",
    branch="main",
    path="CHANGELOG.md",
    commit_sha="abc123",
)
# Not in order on purpose, so the SQL has to do the sorting.
VERSIONS = [
    "10.0.0",
    "9.2.0",
    "11.0.0",
    "9.0.0",
    "10.0.0-beta.1",
    "9.10.0",
    "10.0.1",
    "9.2.1",
]


@pytest.fixture
def client(connection):
    """The API, with one major and one patch change stored for every version."""
    changelog = "\n\n".join(
        f"## v{version}\n\n### Major Changes\n\n- Remove\n\n### Patch Changes\n\n- Fix"
        for version in VERSIONS
    )
    store(connection, SOURCE, parse_changelog(changelog))
    connection.row_factory = dict_row  # as in app/db.py
    app.dependency_overrides[get_connection] = lambda: connection
    yield TestClient(app)
    app.dependency_overrides.clear()


def get_changes(client, start, end, package="demo", **params):
    return client.get(f"/packages/{package}/changes", params={"from": start, "to": end, **params})


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        # After the start, up to and including the end.
        ("9.0.0", "9.2.0", ["9.2.0"]),
        # 9.10 comes after 9.2, although "9.10" sorts before "9.2" as text.
        ("9.2.0", "9.10.0", ["9.2.1", "9.10.0"]),
        # 9 to 10: the order is by number, and the beta is left out.
        ("9.0.0", "10.0.0", ["9.2.0", "9.2.1", "9.10.0", "10.0.0"]),
        # A smaller minor number in a later major version is still later.
        ("9.10.0", "11.0.0", ["10.0.0", "10.0.1", "11.0.0"]),
    ],
)
def test_version_range(client, start, end, expected):
    response = get_changes(client, start, end)
    assert response.status_code == 200
    versions = [change["version"] for change in response.json()["changes"]]
    assert list(dict.fromkeys(versions)) == expected


def test_breaking_only(client):
    every = get_changes(client, "9.0.0", "9.2.0").json()
    assert (every["total"], every["labelled_breaking"]) == (2, 1)

    breaking = get_changes(client, "9.0.0", "9.2.0", breaking_only=True).json()
    assert [change["text"] for change in breaking["changes"]] == ["- Remove"]


def test_each_change_links_to_the_exact_source(client):
    [change, _] = get_changes(client, "9.2.1", "9.10.0").json()["changes"]
    assert change["source_url"] == (
        "https://github.com/example/demo/blob/abc123/CHANGELOG.md#v9100"
    )


@pytest.mark.parametrize(
    ("start", "end", "package", "status"),
    [
        ("10.0.0", "9.0.0", "demo", 422),  # backwards
        ("9.0.0", "9.0.0", "demo", 422),  # same version
        ("9", "10", "demo", 422),  # not a full version
        ("9.0.0", "10.0.0-beta.1", "demo", 422),  # prerelease
        ("9.0.0", "12.0.0", "demo", 404),  # version we never loaded
        ("9.0.0", "10.0.0", "left-pad", 404),  # package we never loaded
    ],
)
def test_errors(client, start, end, package, status):
    assert get_changes(client, start, end, package).status_code == status


def test_health(client):
    response = client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_guide_is_listed_only_when_the_upgrade_reaches_its_version(client, connection):
    guide = Source("demo", "example/demo", "MIT", "main", "docs/v9.md", "def456", "10.0.0")
    connection.row_factory = tuple_row  # store() runs with the loader's plain rows
    store(connection, guide, parse(guide, "# Upgrading\n\n## Update to v9.x\n\nDo this first."))
    connection.row_factory = dict_row

    def guide_links(start, end):
        changes = get_changes(client, start, end).json()["changes"]
        return [change["source_url"] for change in changes if change["kind"] == "guide"]

    assert guide_links("9.0.0", "9.10.0") == []
    assert guide_links("10.0.0", "11.0.0") == []
    assert guide_links("9.0.0", "10.0.0") == [
        "https://github.com/example/demo/blob/def456/docs/v9.md#update-to-v9x"
    ]


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("v7.10.1", "v7101"),
        ("`future.v8_middleware`", "futurev8_middleware"),
        ("`meta`/`matches` `data` Values", "metamatches-data-values"),
    ],
)
def test_heading_anchor_matches_github(heading, anchor):
    assert heading_anchor(heading) == anchor
