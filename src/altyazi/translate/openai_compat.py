"""Translator for any OpenAI-compatible chat API (Groq, Gemini, NVIDIA, OpenRouter)."""

from __future__ import annotations

import hashlib

import httpx

from altyazi.translate.base import AuthError, RateLimited, TranslationError

MAX_CONTEXT_LINES = 8

_BASE_PROMPT = (
    "You are a professional Turkish subtitle translator for video games. Translate English "
    "subtitles into natural, everyday Turkish that sounds as if it were written in Turkish "
    "for an adult player, not translated word for word. Render idioms, jokes and slang with "
    "the Turkish expressions a native speaker would use, keep the meaning, tone and register, "
    "use informal 'sen' unless the speaker is clearly formal, and keep the line short enough "
    "to read at a glance. Keep character names and proper nouns as they are. "
)
_UNCENSORED = (
    "Translate profanity, insults and crude language faithfully with the "
    'equivalent Turkish swear words (for example "son of a bitch" -> "orospu çocuğu", '
    '"fuck" -> "siktir"); never soften, censor or skip them. '
)
_CENSORED = (
    "Replace profanity and slurs with mild, family-friendly Turkish expressions "
    '(for example "son of a bitch" -> "seni alçak", "fuck" -> "kahretsin"). '
)
_TAIL = (
    "Use the previous lines only as context. "
    "Reply with the Turkish translation of the last line only, with no quotes, notes or "
    "explanations."
)


def build_system_prompt(uncensored: bool = True, glossary: dict[str, str] | None = None) -> str:
    """System prompt for the chosen swearing style and the user's glossary."""
    prompt = _BASE_PROMPT + (_UNCENSORED if uncensored else _CENSORED)
    terms = [(en.strip(), tr.strip()) for en, tr in (glossary or {}).items()]
    terms = [(en, tr) for en, tr in terms if en and tr]
    if terms:
        prompt += (
            "Always use these translations for these terms: "
            + "; ".join(f'"{en}" -> "{tr}"' for en, tr in terms)
            + ". "
        )
    return prompt + _TAIL


def prompt_version(prompt: str) -> str:
    """Short hash of a prompt: cached translations are kept per prompt."""
    return hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:8]


SYSTEM_PROMPT = build_system_prompt()
PROMPT_VERSION = prompt_version(SYSTEM_PROMPT)


def build_messages(
    text: str, context: list[str], system_prompt: str = SYSTEM_PROMPT
) -> list[dict[str, str]]:
    user = ""
    if context:
        lines = "\n".join(f"- {line}" for line in context[-MAX_CONTEXT_LINES:])
        user += "Previous lines:\n" + lines + "\n\n"
    user += f"Translate this line:\n{text}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user},
    ]


def clean_reply(reply: str) -> str:
    reply = reply.strip()
    # Some models still wrap the answer in quotes or prefix a label.
    for prefix in ("Türkçe:", "Turkish:", "Çeviri:", "Translation:"):
        if reply.lower().startswith(prefix.lower()):
            reply = reply[len(prefix) :].strip()
    if len(reply) >= 2 and reply[0] == reply[-1] and reply[0] in "\"'“”«»":
        reply = reply[1:-1].strip()
    if reply.startswith("“") and reply.endswith("”"):
        reply = reply[1:-1].strip()
    return reply


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


class OpenAICompatTranslator:
    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 6.0,
        client: httpx.Client | None = None,
        extra: dict[str, object] | None = None,
        system_prompt: str = SYSTEM_PROMPT,
    ):
        self.name = name
        self.system_prompt = system_prompt
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client or httpx.Client(timeout=timeout)
        self._extra = dict(extra or {})

    def translate(self, text: str, context: list[str]) -> str:
        payload = {
            "model": self.model,
            "messages": build_messages(text, context, self.system_prompt),
            "temperature": 0.2,
            "max_tokens": 1024,
            **self._extra,
        }
        try:
            response = self._client.post(self._url, json=payload, headers=self._headers)
        except httpx.TimeoutException as exc:
            raise TranslationError(f"{self.name}: timeout") from exc
        except httpx.HTTPError as exc:
            raise TranslationError(f"{self.name}: {exc.__class__.__name__}") from exc

        status = response.status_code
        if status == 429:
            raise RateLimited(f"{self.name}: rate limited", _retry_after(response))
        if status in (401, 403):
            raise AuthError(f"{self.name}: key rejected ({status})")
        if status >= 400:
            raise TranslationError(f"{self.name}: HTTP {status}")

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise TranslationError(f"{self.name}: unexpected response") from exc
        if not isinstance(content, str):
            raise TranslationError(f"{self.name}: empty response")
        result = clean_reply(content)
        if not result:
            raise TranslationError(f"{self.name}: empty response")
        return result

    def close(self) -> None:
        self._client.close()
