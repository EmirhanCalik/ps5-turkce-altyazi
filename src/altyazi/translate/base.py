"""Translator interface and errors."""

from __future__ import annotations

from typing import Protocol


class TranslationError(Exception):
    """A provider failed for this request (network, 5xx, bad response)."""


class RateLimited(TranslationError):
    """Quota or rate limit hit. retry_after is in seconds when the provider says."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class NotFound(TranslationError):
    """The translator has no answer for this line (a game pack without it).
    Not a failure: the chain just asks the next translator."""


class AuthError(TranslationError):
    """Key rejected (401/403). The key should not be retried soon."""


class Translator(Protocol):
    name: str

    def translate(self, text: str, context: list[str]) -> str:
        """Translate one English subtitle line into Turkish.

        context holds the previous English lines, oldest first.
        """
        ...
