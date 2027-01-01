"""The guide parser: one change for each section. No database needed."""

from app.guide import parse_guide

GUIDE = """---
title: Upgrading from v1
---

# Upgrading from v1

Requires `node@20`.

## Future Flags

### `future.v2_links`

Turn it on:

```sh
# install
npm install demo@1
```

#### Details

More text.

## Other Breaking Changes

### `demo-dom`

Removed. See the [docs][docs].

[docs]: https://example.com/docs
"""


def test_each_section_is_one_change_of_the_target_version():
    release = parse_guide(GUIDE, "2.0.0")
    assert (release.version, release.major) == ("2.0.0", 2)
    # "Future Flags" has no text of its own, so it is not a change.
    assert [change.section for change in release.changes] == [
        "Upgrading from v1",
        "Future Flags > `future.v2_links`",
        "Other Breaking Changes > `demo-dom`",
    ]


def test_keeps_code_and_small_headings_but_not_page_settings_or_link_lists():
    intro, flag, removed = parse_guide(GUIDE, "2.0.0").changes
    assert intro.text == "Requires `node@20`."
    assert "# install\nnpm install demo@1" in flag.text
    assert "#### Details\n\nMore text." in flag.text
    assert removed.text == "Removed. See the [docs][docs]."


def test_breaking_only_under_a_breaking_heading():
    changes = parse_guide(GUIDE, "2.0.0").changes
    assert [change.is_breaking for change in changes] == [False, False, True]
