"""The only file that talks to the AI provider, so changing provider means changing this."""

import os
from functools import lru_cache
from typing import Protocol

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_SIZE = 1536  # must match the column in the database
ANSWER_MODEL = "gemini-3.5-flash-lite"

# The model stopped because of its safety rules, not because something broke.
SAFETY_STOPS = {
    types.FinishReason.SAFETY,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.PROHIBITED_CONTENT,
}


class AIError(Exception):
    """The AI could not be used. The cause is attached for the log."""


class AIBusy(AIError):
    """We reached the provider's limit for now."""


class Claim(BaseModel):
    text: str
    sources: list[int]  # the numbers of the sources that support it


class Draft(BaseModel):
    """What the model must return. No claims means the sources don't cover the question."""

    claims: list[Claim]


class AI(Protocol):
    """What the app needs from a provider. Tests use a fake with these methods."""

    def embed_changes(self, changes: list[tuple[str, str]]) -> list[list[float]]:
        """Turn each (title, text) into numbers. Similar meanings get similar numbers."""

    def embed_question(self, question: str) -> list[float]: ...

    def write_answer(self, instructions: str, question_and_sources: str) -> Draft: ...


class GeminiProvider:
    def __init__(self, client: genai.Client) -> None:
        self.client = client

    # Google recommends these two formats, so questions land near their answers.
    def embed_changes(self, changes: list[tuple[str, str]]) -> list[list[float]]:
        return self._embed([f"title: {title} | text: {text}" for title, text in changes])

    def embed_question(self, question: str) -> list[float]:
        [embedding] = self._embed([f"task: question answering | query: {question}"])
        return embedding

    def _embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self.client.models.embed_content(
                model=EMBEDDING_MODEL,
                # One Content for each text. Plain strings would be mixed into
                # a single embedding.
                contents=[types.Content(parts=[types.Part(text=text)]) for text in texts],
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_SIZE),
            )
        except (errors.APIError, httpx2.HTTPError) as error:
            raise to_ai_error(error) from error
        embeddings = [item.values or [] for item in response.embeddings or []]
        if [len(embedding) for embedding in embeddings] != [EMBEDDING_SIZE] * len(texts):
            raise AIError(f"Expected {len(texts)} embeddings, got {len(embeddings)}")
        return embeddings

    def write_answer(self, instructions: str, question_and_sources: str) -> Draft:
        try:
            response = self.client.models.generate_content(
                model=ANSWER_MODEL,
                contents=question_and_sources,
                config=types.GenerateContentConfig(
                    system_instruction=instructions,
                    response_mime_type="application/json",
                    response_json_schema=Draft.model_json_schema(),
                    max_output_tokens=4000,  # limits the size of one answer
                    thinking_config=types.ThinkingConfig(
                        thinking_level=types.ThinkingLevel.LOW
                    ),
                ),
            )
        except (errors.APIError, httpx2.HTTPError) as error:
            raise to_ai_error(error) from error

        if not response.candidates:
            if response.prompt_feedback and response.prompt_feedback.block_reason:
                return Draft(claims=[])
            raise AIError("The model returned nothing")
        reason = response.candidates[0].finish_reason
        if reason in SAFETY_STOPS:
            return Draft(claims=[])
        if reason != types.FinishReason.STOP:
            raise AIError(f"The answer is not complete: {reason}")
        try:
            return Draft.model_validate_json(response.text or "")
        except ValidationError as error:
            raise AIError("The answer has the wrong format") from error


def to_ai_error(error: Exception) -> AIError:
    if isinstance(error, errors.APIError) and error.code == 429:
        return AIBusy("The provider's limit is reached")
    return AIError("The provider could not be reached or refused the request")


@lru_cache
def get_ai() -> AI:
    """Create the client once, and reuse it for every request."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIError("GEMINI_API_KEY is not set")
    options = types.HttpOptions(timeout=30_000)  # milliseconds
    return GeminiProvider(genai.Client(api_key=key, http_options=options))
