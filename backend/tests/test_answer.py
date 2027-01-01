"""Embedding, search and answers, with real SQL and a fake AI."""

import json

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.ai import AIBusy, AIError, Claim, get_ai
from app.changelog import parse_changelog
from app.db import get_connection
from app.embed import embed_missing
from app.loader import Source, store
from app.main import app
from fake_ai import FakeAI

SOURCE = Source("demo", "example/demo", "MIT", "main", "CHANGELOG.md", "abc123")
CHANGELOG = """
## v3.0.0

### Major Changes

- Rename the cookie helper

## v2.0.0

### Major Changes

- Remove the json helper
- Require Node 20

## v1.0.0

### Minor Changes

- Add the json helper
"""


@pytest.fixture
def ai() -> FakeAI:
    return FakeAI()


@pytest.fixture
def client(connection, ai):
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    embed_missing(connection, ai)
    connection.row_factory = dict_row  # as in app/db.py
    app.dependency_overrides[get_connection] = lambda: connection
    app.dependency_overrides[get_ai] = lambda: ai
    yield TestClient(app)
    app.dependency_overrides.clear()


def ask(client, question="What about the json helper?", start="1.0.0", end="2.0.0"):
    return client.post(
        "/packages/demo/answer", json={"from": start, "to": end, "question": question}
    )


def sent_sources(ai) -> list[dict]:
    return json.loads(ai.prompts[-1])["sources"]


def test_embedding_again_sends_nothing(connection, ai):
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    assert embed_missing(connection, ai) == 4
    assert embed_missing(connection, ai) == 0
    assert len(ai.embedded) == 4


def test_loading_again_keeps_embeddings_and_an_edit_needs_a_new_one(connection, ai):
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    embed_missing(connection, ai)
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    assert embed_missing(connection, ai) == 0
    store(connection, SOURCE, parse_changelog(CHANGELOG.replace("Node 20", "Node 22")))
    assert embed_missing(connection, ai) == 1


def test_embedding_waits_when_the_limit_is_reached(connection, ai, monkeypatch):
    waits = []
    monkeypatch.setattr("app.embed.time.sleep", waits.append)
    store(connection, SOURCE, parse_changelog(CHANGELOG))
    real_embed = ai.embed_changes

    def busy_twice(changes):
        if len(waits) < 2:
            raise AIBusy("limit")
        return real_embed(changes)

    ai.embed_changes = busy_twice
    assert embed_missing(connection, ai) == 4
    assert waits == [60, 60]


def test_embedding_gives_up_when_the_limit_lasts(connection, ai, monkeypatch):
    waits = []
    monkeypatch.setattr("app.embed.time.sleep", waits.append)
    store(connection, SOURCE, parse_changelog(CHANGELOG))

    def always_busy(changes):
        raise AIBusy("limit")

    ai.embed_changes = always_busy
    with pytest.raises(AIBusy):
        embed_missing(connection, ai)
    assert len(waits) == 5


def test_search_puts_the_closest_change_first_and_stays_in_the_range(client, ai):
    ask(client)
    # Version 1.0.0 also mentions the json helper, but the user already has it.
    # Version 3.0.0 is past the end of the upgrade.
    assert [source["text"] for source in sent_sources(ai)] == [
        "- Remove the json helper",
        "- Require Node 20",
    ]


def test_answer_links_each_claim_to_its_source(client, ai):
    ai.claims = [Claim(text="The json helper is gone.", sources=[1])]
    response = ask(client)
    assert response.status_code == 200
    assert response.json() == {
        "answered": True,
        "message": None,
        "claims": [
            {
                "text": "The json helper is gone.",
                "sources": [
                    {
                        "version": "2.0.0",
                        "section": "Major Changes",
                        "source_url": (
                            "https://github.com/example/demo/blob/abc123/CHANGELOG.md#v200"
                        ),
                    }
                ],
            }
        ],
    }


def test_claims_without_a_real_source_are_dropped(client, ai):
    ai.claims = [
        Claim(text="No source.", sources=[]),
        Claim(text="Made-up source.", sources=[99]),
        Claim(text="Counted from zero.", sources=[0]),
        Claim(text="Real, listed twice.", sources=[2, 2, 99]),
    ]
    claims = ask(client).json()["claims"]
    assert [(claim["text"], len(claim["sources"])) for claim in claims] == [
        ("Real, listed twice.", 1)
    ]


@pytest.mark.parametrize("claims", [[], [Claim(text="Made up.", sources=[99])]])
def test_says_i_dont_know(client, ai, claims):
    ai.claims = claims
    answer = ask(client, "What is the capital of France?").json()
    assert answer["answered"] is False
    assert answer["message"].startswith("I don't know")
    assert answer["claims"] == []


def test_refuses_to_search_until_every_change_is_embedded(client, connection, ai):
    connection.execute("UPDATE changes SET embedding = NULL WHERE text LIKE '%Node%'")
    assert ask(client).status_code == 503
    assert ai.prompts == []


@pytest.mark.parametrize(
    ("question", "start", "end", "status"),
    [
        ("   ", "1.0.0", "2.0.0", 422),  # empty
        ("x" * 501, "1.0.0", "2.0.0", 422),  # too long, so too expensive
        ("What breaks?", "2.0.0", "1.0.0", 422),  # backwards
        ("What breaks?", "1.0.0", "9.0.0", 404),  # version we never loaded
    ],
)
def test_bad_requests_never_reach_the_ai(client, ai, question, start, end, status):
    ai.embedded.clear()
    assert ask(client, question, start, end).status_code == status
    assert ai.embedded == ai.prompts == []


def test_when_the_ai_fails_listing_changes_still_works(client, ai):
    def fail(question):
        raise AIError("secret detail")

    ai.embed_question = fail
    response = ask(client)
    assert response.status_code == 503
    assert "secret detail" not in response.text
    changes = client.get("/packages/demo/changes", params={"from": "1.0.0", "to": "2.0.0"})
    assert changes.status_code == 200


def test_works_without_an_api_key_except_for_questions(client, monkeypatch):
    del app.dependency_overrides[get_ai]
    get_ai.cache_clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert ask(client).status_code == 503
    assert client.get("/health").status_code == 200
