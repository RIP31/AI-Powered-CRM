"""LLM providers behind one small interface.

Everything above this module (prompts, the email service, the API) only knows `LLMProvider`.
Adding a provider means one class here and one branch in `get_provider`.
"""

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import anthropic
import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import UpstreamError

logger = logging.getLogger(__name__)

ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
OLLAMA_DEFAULT_MODEL = "llama3.1:8b"
# Models that accept the server-side refusal fallback (re-runs a declined request on a
# fallback model inside the same call).
_FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-1",
    "claude-fable-5-2",
}


class EmailDraft(BaseModel):
    subject: str = Field(max_length=200)
    body: str = Field(max_length=6000)


@dataclass(frozen=True)
class DraftRequest:
    """Everything a provider needs. `context` is CRM data and must be treated as untrusted."""

    system: str
    prompt: str
    # Structured facts, so the offline template provider can write without a model.
    facts: dict[str, str]


class LLMProvider(Protocol):
    name: str
    model: str

    async def draft_email(self, request: DraftRequest) -> EmailDraft: ...


class TemplateProvider:
    """Deterministic, offline drafts. Lets the feature work (and be tested) without any key."""

    name = "template"
    model = "template-v1"

    OPENERS = {
        "intro": "I'm reaching out because {company_phrase} looks like a great fit for what we do.",
        "follow_up": "I wanted to follow up on our recent conversation.",
        "meeting_request": "Would you have 30 minutes next week for a quick call?",
        "proposal": "As promised, here is a summary of the proposal we discussed.",
        "re_engage": "It's been a while since we last spoke, so I wanted to check in.",
    }
    SUBJECTS = {
        "intro": "Quick introduction",
        "follow_up": "Following up",
        "meeting_request": "30 minutes next week?",
        "proposal": "Proposal for {company}",
        "re_engage": "Checking in",
    }

    async def draft_email(self, request: DraftRequest) -> EmailDraft:
        f = request.facts
        company = f.get("company") or "your team"
        company_phrase = f.get("company") or "your team"
        purpose = f.get("purpose", "follow_up")
        greeting = f"Hi {f.get('first_name') or 'there'},"
        opener = self.OPENERS.get(purpose, self.OPENERS["follow_up"]).format(
            company_phrase=company_phrase
        )
        lines = [greeting, "", opener]
        if f.get("last_activity"):
            lines += ["", f"Last time we spoke about: {f['last_activity']}."]
        if f.get("instructions"):
            lines += ["", f["instructions"]]
        lines += ["", "Let me know what works for you.", "", "Best regards,", f.get("sender", "")]
        subject = self.SUBJECTS.get(purpose, "Hello").format(company=company)
        return EmailDraft(subject=subject, body="\n".join(lines).rstrip())


class AnthropicProvider:
    """Claude via the official SDK, with validated structured output."""

    name = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.model = model
        # The SDK retries connection errors, 429s and 5xx twice with backoff.
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=2)

    async def draft_email(self, request: DraftRequest) -> EmailDraft:
        extra: dict[str, object] = {}
        if self.model in _FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            response = await self._client.beta.messages.parse(
                model=self.model,
                max_tokens=4000,
                system=request.system,
                messages=[{"role": "user", "content": request.prompt}],
                output_format=EmailDraft,
                output_config={"effort": "low"},  # a short email; no deep reasoning needed
                **extra,  # type: ignore[arg-type]
            )
        except anthropic.AuthenticationError as exc:
            raise UpstreamError("The AI provider rejected the API key") from exc
        except anthropic.PermissionDeniedError as exc:
            raise UpstreamError("This API key is not allowed to use this model") from exc
        except anthropic.NotFoundError as exc:
            raise UpstreamError(f"The AI provider has no model called {self.model!r}") from exc
        except anthropic.RateLimitError as exc:
            raise UpstreamError("The AI provider is rate limiting requests; try again") from exc
        except anthropic.APIStatusError as exc:
            logger.warning("anthropic error %s: %s", exc.status_code, exc.message)
            raise UpstreamError("The AI provider returned an error") from exc
        except anthropic.APIConnectionError as exc:
            raise UpstreamError("Could not reach the AI provider") from exc
        if response.stop_reason == "refusal":
            raise UpstreamError("The AI declined to write this email")
        if response.parsed_output is None:
            raise UpstreamError("The AI returned an unexpected response")
        return response.parsed_output


class OllamaProvider:
    """A local model through Ollama's chat API, constrained to the draft's JSON schema."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float) -> None:
        self.model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def draft_email(self, request: DraftRequest) -> EmailDraft:
        payload = {
            "model": self.model,
            "stream": False,
            "format": EmailDraft.model_json_schema(),
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(f"{self._base_url}/api/chat", json=payload)
                response.raise_for_status()
            content = response.json()["message"]["content"]
            return EmailDraft.model_validate(json.loads(content))
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise UpstreamError(
                    f"Ollama has no model called {self.model!r}; run: ollama pull {self.model}"
                ) from exc
            raise UpstreamError(f"Ollama returned HTTP {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise UpstreamError("Could not reach the local Ollama server") from exc
        except (KeyError, ValueError, ValidationError) as exc:
            raise UpstreamError("The local model returned an unexpected response") from exc


def build_provider(settings: Settings) -> LLMProvider:
    match settings.llm_provider:
        case "anthropic":
            if settings.anthropic_api_key is None:
                raise RuntimeError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
            return AnthropicProvider(
                settings.anthropic_api_key.get_secret_value(),
                settings.llm_model or ANTHROPIC_DEFAULT_MODEL,
                settings.llm_timeout_seconds,
            )
        case "ollama":
            return OllamaProvider(
                settings.ollama_base_url,
                settings.llm_model or OLLAMA_DEFAULT_MODEL,
                settings.llm_timeout_seconds,
            )
    return TemplateProvider()


@lru_cache(maxsize=1)
def get_provider() -> LLMProvider:
    """The provider the app uses, built once from the settings."""
    return build_provider(get_settings())
