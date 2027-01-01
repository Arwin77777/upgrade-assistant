"""The only file that talks to the AI provider, so changing provider means changing this."""

import os
from functools import lru_cache
from typing import Protocol

import openai
from pydantic import BaseModel, ValidationError

EMBEDDING_MODEL = "text-embedding-3-small"
ANSWER_MODEL = "gpt-6-luna"


class AIError(Exception):
    """The AI could not be used. The cause is attached for the log."""


class Claim(BaseModel):
    text: str
    sources: list[int]  # the numbers of the sources that support it


class Draft(BaseModel):
    """What the model must return. No claims means the sources don't cover the question."""

    claims: list[Claim]


class AI(Protocol):
    """What the app needs from a provider. Tests use a fake with these two methods."""

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def write_answer(self, instructions: str, question_and_sources: str) -> Draft: ...


class OpenAIProvider:
    def __init__(self, client: openai.OpenAI) -> None:
        self.client = client

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Turn each text into numbers. Texts with similar meanings get similar numbers."""
        try:
            response = self.client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
        except openai.OpenAIError as error:
            raise AIError("Could not create embeddings") from error
        return [item.embedding for item in response.data]

    def write_answer(self, instructions: str, question_and_sources: str) -> Draft:
        try:
            response = self.client.responses.parse(
                model=ANSWER_MODEL,
                instructions=instructions,
                input=question_and_sources,
                text_format=Draft,
                reasoning={"effort": "low"},
                max_output_tokens=4000,  # limits the cost of one answer
                store=False,  # don't keep visitors' questions at the provider
            )
        # ValidationError: the answer was cut off, so it is not complete JSON.
        except (openai.OpenAIError, ValidationError) as error:
            raise AIError("Could not write an answer") from error
        if response.status != "completed":
            raise AIError(f"The answer is {response.status}")
        # None means the model declined for safety reasons.
        return response.output_parsed or Draft(claims=[])


@lru_cache
def get_ai() -> AI:
    """Create the client once, and reuse it for every request."""
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise AIError("OPENAI_API_KEY is not set")
    return OpenAIProvider(openai.OpenAI(api_key=key, timeout=30, max_retries=1))
