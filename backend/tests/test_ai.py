"""The real OpenAI library with made-up network replies. Nothing is sent."""

import json

import httpx2
import openai
import pytest

from app.ai import AIError, Claim, OpenAIProvider


def provider(status: int, reply: dict, requests: list | None = None) -> OpenAIProvider:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append((request.url.path, json.loads(request.content)))
        return httpx2.Response(status, json=reply)

    http_client = httpx2.Client(transport=httpx2.MockTransport(respond))
    return OpenAIProvider(
        openai.OpenAI(api_key="not-a-real-key", http_client=http_client, max_retries=0)
    )


def reply_with(content: dict, status: str = "completed") -> dict:
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "gpt-6-luna",
        "status": status,
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "output": [
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "status": status,
                "content": [content],
            }
        ],
    }


def text(value: str) -> dict:
    return {"type": "output_text", "text": value, "annotations": []}


def test_reads_an_answer_and_limits_what_is_sent():
    requests = []
    reply = reply_with(text('{"claims": [{"text": "json is gone", "sources": [1]}]}'))
    draft = provider(200, reply, requests).write_answer("the rules", "the sources")
    assert draft.claims == [Claim(text="json is gone", sources=[1])]

    [(path, body)] = requests
    assert path == "/v1/responses"
    assert (body["instructions"], body["input"]) == ("the rules", "the sources")
    assert body["max_output_tokens"] == 4000
    assert body["store"] is False
    assert body["text"]["format"]["strict"] is True
    assert "tools" not in body


def test_a_safety_refusal_becomes_no_claims():
    reply = reply_with({"type": "refusal", "refusal": "I can't help with that."})
    assert provider(200, reply).write_answer("", "").claims == []


@pytest.mark.parametrize("value", ['{"claims": [{"text": "cut o', '{"claims": []}'])
def test_an_unfinished_answer_is_an_error(value):
    with pytest.raises(AIError):
        provider(200, reply_with(text(value), "incomplete")).write_answer("", "")


@pytest.mark.parametrize("status", [401, 429, 500])
def test_provider_errors_become_one_error(status):
    failing = provider(status, {"error": {"message": "no"}})
    with pytest.raises(AIError):
        failing.write_answer("", "")
    with pytest.raises(AIError):
        failing.embed(["text"])


def test_embeddings_keep_their_order():
    reply = {
        "object": "list",
        "model": "text-embedding-3-small",
        "usage": {"prompt_tokens": 2, "total_tokens": 2},
        "data": [
            {"object": "embedding", "index": 0, "embedding": [0.5, 1.0]},
            {"object": "embedding", "index": 1, "embedding": [2.0, 3.0]},
        ],
    }
    assert provider(200, reply).embed(["a", "b"]) == [[0.5, 1.0], [2.0, 3.0]]
