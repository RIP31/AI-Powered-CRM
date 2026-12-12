"""LLM providers behind one small interface.

Everything above this module (prompts, the email service, the API) only knows `LLMProvider`.
Adding a provider means one class here and one branch in `get_provider`.
"""

import asyncio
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
# xAI's recommended general model (docs.x.ai, December 2026). grok-4.3 is cheaper.
GROK_DEFAULT_MODEL = "grok-4.7"
# Groq's flagship production model (console.groq.com/docs/models, December 2026). It supports
# strict structured output; openai/gpt-oss-20b is faster and cheaper.
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
# Groq models that accept `strict: true` JSON schemas. Any other model gets JSON object mode
# plus an instruction in the prompt, and the app validates the answer either way.
GROQ_STRICT_SCHEMA_MODELS = {
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "meta-models/muse-spark-open",
}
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


# Strict structured output wants every property required and no extras; lengths are checked
# afterwards by EmailDraft itself.
_DRAFT_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
    "required": ["subject", "body"],
    "additionalProperties": False,
}


class GrokProvider:
    """xAI's Grok through its Responses API (POST /v1/responses), with a strict JSON schema."""

    name = "grok"

    def __init__(self, api_key: str, model: str, timeout: float, base_url: str) -> None:
        self.model = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def _payload(self, request: DraftRequest) -> dict[str, object]:
        return {
            "model": self.model,
            "input": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "email_draft",
                    "schema": _DRAFT_JSON_SCHEMA,
                    "strict": True,
                }
            },
            "max_output_tokens": 4000,
            # Don't keep CRM data on xAI's side; we never continue a conversation.
            "store": False,
        }

    async def draft_email(self, request: DraftRequest) -> EmailDraft:
        try:
            response = await _post_with_retries(
                f"{self._base_url}/responses", self._payload(request), self._api_key, self._timeout
            )
        except httpx.TimeoutException as exc:
            raise UpstreamError("The AI provider took too long to answer; try again") from exc
        except httpx.HTTPError as exc:
            raise UpstreamError("Could not reach the AI provider") from exc
        self._raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise UpstreamError("The AI returned an unexpected response") from exc
        text, refused = _responses_output_text(data)
        if refused:
            raise UpstreamError("The AI declined to write this email")
        if data.get("status") == "incomplete" or text is None:
            raise UpstreamError("The AI returned an unexpected response")
        try:
            return EmailDraft.model_validate(json.loads(text))
        except (ValueError, ValidationError) as exc:
            raise UpstreamError("The AI returned an unexpected response") from exc

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        detail = _error_detail(response)
        lowered = detail.lower()
        if "credit" in lowered or "spending limit" in lowered:
            raise UpstreamError("The xAI account has no credits left or hit its spending limit")
        # xAI answers a bad key with 400 or 401 ("Incorrect API key provided").
        if status == 401 or "api key" in lowered:
            raise UpstreamError("The AI provider rejected the API key")
        if status == 403:
            raise UpstreamError("This API key is not allowed to use this model")
        if status == 404 or ("model" in lowered and "not" in lowered):
            raise UpstreamError(f"The AI provider has no model called {self.model!r}")
        if status == 429:
            raise UpstreamError("The AI provider is rate limiting requests; try again")
        logger.warning("xai error %s: %s", status, detail[:300])
        raise UpstreamError("The AI provider returned an error")


async def _post_with_retries(
    url: str, payload: dict[str, object], api_key: str, timeout_seconds: float
) -> httpx.Response:
    """POST with a bearer key. Rate limits and server errors are retried twice with a short
    backoff, like the Anthropic SDK does; the last answer is returned whatever it is."""
    headers = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        for attempt in range(3):
            response = await client.post(url, json=payload, headers=headers)
            # 498 is Groq's "flex tier at capacity".
            retryable = response.status_code in (429, 498) or response.status_code >= 500
            if not retryable or attempt == 2:
                return response
            await asyncio.sleep(0.5 * 2**attempt)
    raise AssertionError("unreachable")


class GroqProvider:
    """Groq (groq.com, not xAI's Grok) through its OpenAI-compatible Chat Completions API.

    Models that support it get a strict JSON schema; others get JSON object mode.
    """

    name = "groq"

    def __init__(self, api_key: str, model: str, timeout: float, base_url: str) -> None:
        self.model = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    @property
    def strict_schema(self) -> bool:
        return self.model in GROQ_STRICT_SCHEMA_MODELS

    def _payload(self, request: DraftRequest) -> dict[str, object]:
        system = request.system
        response_format: dict[str, object]
        if self.strict_schema:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "email_draft",
                    "strict": True,
                    "schema": _DRAFT_JSON_SCHEMA,
                },
            }
        else:
            response_format = {"type": "json_object"}
            system += (
                '\n\nReply with only a JSON object of the form {"subject": "...", "body": "..."} '
                "and nothing else."
            )
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": request.prompt},
            ],
            "response_format": response_format,
            "max_completion_tokens": 4000,
        }
        if self.model.startswith("openai/gpt-oss"):
            # A short email needs little thinking, and the reasoning text is never shown.
            payload["reasoning_effort"] = "low"
            payload["include_reasoning"] = False
        return payload

    async def draft_email(self, request: DraftRequest) -> EmailDraft:
        try:
            response = await _post_with_retries(
                f"{self._base_url}/chat/completions",
                self._payload(request),
                self._api_key,
                self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise UpstreamError("The AI provider took too long to answer; try again") from exc
        except httpx.HTTPError as exc:
            raise UpstreamError("Could not reach the AI provider") from exc
        self._raise_for_status(response)
        try:
            choice = response.json()["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise UpstreamError("The AI returned an unexpected response") from exc
        if message.get("refusal"):
            raise UpstreamError("The AI declined to write this email")
        content = message.get("content")
        if choice.get("finish_reason") == "length" or not isinstance(content, str):
            raise UpstreamError("The AI returned an unexpected response")
        try:
            return EmailDraft.model_validate(json.loads(content))
        except (ValueError, ValidationError) as exc:
            raise UpstreamError("The AI returned an unexpected response") from exc

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        code = _error_code(response)
        detail = _error_detail(response)
        lowered = detail.lower()
        if status == 401 or code == "invalid_api_key":
            raise UpstreamError("The AI provider rejected the API key")
        if status == 403:
            raise UpstreamError("This API key is not allowed to use this model")
        if code == "model_decommissioned" or "decommissioned" in lowered:
            raise UpstreamError(f"Groq retired the model {self.model!r}; pick another in LLM_MODEL")
        if status == 404 or code == "model_not_found":
            raise UpstreamError(f"The AI provider has no model called {self.model!r}")
        if status in (413, 429) or code == "rate_limit_exceeded":
            raise UpstreamError("The AI provider is rate limiting requests; try again")
        if status == 498:
            raise UpstreamError("Groq is at capacity right now; try again")
        if code == "json_validate_failed":
            raise UpstreamError("The AI returned an unexpected response")
        logger.warning("groq error %s: %s", status, detail[:300])
        raise UpstreamError("The AI provider returned an error")


def _error_code(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return str(body["error"].get("code") or "")
    return ""


def _error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            return str(error.get("message", ""))
        return str(error or body.get("code") or "")
    return ""


def _responses_output_text(data: dict[str, object]) -> tuple[str | None, bool]:
    """The text of the first message in a Responses API answer, and whether it was a refusal.

    `output` can also hold reasoning items before the message; those are skipped.
    """
    output = data.get("output")
    if not isinstance(output, list):
        return None, False
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "refusal":
                return None, True
            if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                return part["text"], False
    return None, False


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
        case "grok":
            if settings.xai_api_key is None:
                raise RuntimeError("LLM_PROVIDER=grok needs XAI_API_KEY")
            return GrokProvider(
                settings.xai_api_key.get_secret_value(),
                settings.llm_model or GROK_DEFAULT_MODEL,
                settings.llm_timeout_seconds,
                settings.xai_base_url,
            )
        case "groq":
            if settings.groq_api_key is None:
                raise RuntimeError("LLM_PROVIDER=groq needs GROQ_API_KEY")
            return GroqProvider(
                settings.groq_api_key.get_secret_value(),
                settings.llm_model or GROQ_DEFAULT_MODEL,
                settings.llm_timeout_seconds,
                settings.groq_base_url,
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
