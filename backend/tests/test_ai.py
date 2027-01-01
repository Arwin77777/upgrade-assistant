"""The real Gemini library with made-up network replies. Nothing is sent."""

import json

import httpx2
import pytest
from google import genai
from google.genai import types

from app.ai import AIBusy, AIError, Claim, GeminiProvider


def provider(status: int, reply: dict, requests: list | None = None) -> GeminiProvider:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append((request.url.path, json.loads(request.content)))
        return httpx2.Response(status, json=reply)

    return GeminiProvider(with_transport(respond))


def with_transport(respond) -> genai.Client:
    http_client = httpx2.Client(transport=httpx2.MockTransport(respond))
    return genai.Client(
        api_key="not-a-real-key", http_options=types.HttpOptions(httpx_client=http_client)
    )


def reply_with(text: str, reason: str = "STOP") -> dict:
    content = {"role": "model", "parts": [{"text": text}]}
    return {"candidates": [{"index": 0, "finishReason": reason, "content": content}]}


def embeddings(*firsts: float, size: int = 1536) -> dict:
    return {"embeddings": [{"values": [first] + [0.0] * (size - 1)} for first in firsts]}


def test_reads_an_answer_and_limits_what_is_sent():
    requests = []
    reply = reply_with('{"claims": [{"text": "json is gone", "sources": [1]}]}')
    draft = provider(200, reply, requests).write_answer("the rules", "the sources")
    assert draft.claims == [Claim(text="json is gone", sources=[1])]

    [(path, body)] = requests
    assert path.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert body["systemInstruction"]["parts"] == [{"text": "the rules"}]
    assert body["contents"][0]["parts"] == [{"text": "the sources"}]
    assert body["generationConfig"]["maxOutputTokens"] == 4000
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "tools" not in body


@pytest.mark.parametrize(
    "reply",
    [
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"index": 0, "finishReason": "SAFETY"}]},
    ],
)
def test_a_safety_refusal_becomes_no_claims(reply):
    assert provider(200, reply).write_answer("", "x").claims == []


@pytest.mark.parametrize(
    "reply",
    [
        {},
        reply_with('{"claims": []}', "MAX_TOKENS"),
        reply_with('{"claims": [{"text": "cut o'),
        reply_with("I think nothing breaks."),
    ],
)
def test_an_unusable_answer_is_an_error(reply):
    with pytest.raises(AIError):
        provider(200, reply).write_answer("", "x")


@pytest.mark.parametrize(("status", "error"), [(400, AIError), (429, AIBusy), (500, AIError)])
def test_provider_errors_become_our_errors(status, error):
    failing = provider(status, {"error": {"code": status, "message": "no", "status": "X"}})
    with pytest.raises(error):
        failing.write_answer("", "x")
    with pytest.raises(error):
        failing.embed_question("x")


def test_no_connection_becomes_our_error():
    def respond(request):
        raise httpx2.ConnectError("offline")

    with pytest.raises(AIError):
        GeminiProvider(with_transport(respond)).embed_question("x")


def test_each_change_gets_its_own_embedding_in_order():
    requests = []
    ai = provider(200, embeddings(0.5, 0.25), requests)
    first, second = ai.embed_changes([("v1", "a"), ("v2", "b")])
    assert (first[0], second[0]) == (0.5, 0.25)

    # Two requests inside one call. Together in one, they would be mixed.
    [(path, body)] = requests
    assert path.endswith(":batchEmbedContents")
    assert [item["content"]["parts"] for item in body["requests"]] == [
        [{"text": "title: v1 | text: a"}],
        [{"text": "title: v2 | text: b"}],
    ]
    assert {item["outputDimensionality"] for item in body["requests"]} == {1536}


@pytest.mark.parametrize("reply", [embeddings(0.5), embeddings(0.5, 0.5, size=768), {}])
def test_wrong_number_or_size_of_embeddings_is_an_error(reply):
    with pytest.raises(AIError):
        provider(200, reply).embed_changes([("v1", "a"), ("v2", "b")])
