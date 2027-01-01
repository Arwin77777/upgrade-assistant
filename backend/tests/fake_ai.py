"""Stands in for the real AI, so tests are free and always give the same result."""

import re
import zlib

from app.ai import Claim, Draft


class FakeAI:
    def __init__(self, claims: list[Claim] | None = None) -> None:
        self.claims = claims or []  # what write_answer will return
        self.embedded: list[str] = []
        self.prompts: list[str] = []

    def embed_changes(self, changes: list[tuple[str, str]]) -> list[list[float]]:
        return self._embed([f"{title} {text}" for title, text in changes])

    def embed_question(self, question: str) -> list[float]:
        return self._embed([question])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """Texts that share words get similar numbers."""
        self.embedded += texts
        embeddings = []
        for text in texts:
            embedding = [0.001] * 1536
            for word in re.findall(r"\w+", text.lower()):
                embedding[zlib.crc32(word.encode()) % 1536] += 1
            embeddings.append(embedding)
        return embeddings

    def write_answer(self, instructions: str, question_and_sources: str) -> Draft:
        self.prompts.append(question_and_sources)
        return Draft(claims=self.claims)
