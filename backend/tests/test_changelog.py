"""The parser: changelog text in, single changes out. No database needed."""

import pytest

from app.changelog import is_breaking, parse_changelog


def parse_one(markdown: str):
    """Parse text that has exactly one release."""
    [release] = parse_changelog(markdown)
    return release


def test_reads_version_numbers():
    release = parse_one("## v7.10.1\n\n### Patch Changes\n\n- Fix a bug")
    assert (release.version, release.major, release.minor, release.patch) == ("7.10.1", 7, 10, 1)
    assert not release.is_prerelease


def test_marks_a_prerelease():
    release = parse_one("## v8.0.0-beta.1\n\n- Try it")
    assert release.version == "8.0.0-beta.1"
    assert release.is_prerelease


def test_stops_on_a_heading_that_is_not_a_version():
    with pytest.raises(ValueError, match="Unreleased"):
        parse_changelog("## Unreleased\n\n- Something")


def test_each_bullet_is_one_change_and_keeps_its_details():
    release = parse_one("## v7.0.0\n\n### Patch Changes\n\n- First\n  - detail\n- Second")
    assert [change.text for change in release.changes] == ["- First\n  - detail", "- Second"]


def test_bold_label_names_the_bullets_below_it():
    release = parse_one(
        "## v7.0.0\n\n### Major Changes\n\n- First\n\n**Removed APIs**\n\n- Second"
    )
    assert [(change.section, change.text) for change in release.changes] == [
        ("Major Changes", "- First"),
        ("Major Changes > Removed APIs", "- Second"),
    ]


def test_code_block_is_not_read_as_headings_or_bullets():
    code = "- Run this:\n\n```sh\n# install\n- not a bullet\n```"
    release = parse_one(f"## v7.0.0\n\n### Patch Changes\n\n{code}")
    assert [change.text for change in release.changes] == [code]


@pytest.mark.parametrize(
    ("section", "text", "expected"),
    [
        ("Breaking Changes", "Remove json()", True),  # wording used in 7.0.0
        ("Major Changes", "Remove json()", True),  # wording used in 8.0.0
        ("Minor Changes", "⚠️ This is a breaking change", True),
        ("Minor Changes", "Add a hook", False),
        ("Patch Changes", "Prepare for future breaking changes", False),
    ],
)
def test_breaking_only_when_the_source_says_so(section, text, expected):
    assert is_breaking(section, text) is expected
