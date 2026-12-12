"""The Groq provider (groq.com, not xAI's Grok) against a fake OpenAI-compatible server."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from app.ai_check import run_check, sample_request
from app.core.config import Settings, production_problems
from app.core.exceptions import UpstreamError
from app.modules.ai import providers
from app.modules.ai.providers import EmailDraft, GroqProvider, build_provider

SECRET = "x" * 40
KEY = "gsk_test-key"
DRAFT = {"subject": "Demo next week?", "body": "Hi Priya,\n\nThanks.\n\nAlex Rivera"}


def _settings(**overrides: Any) -> Settings:
    return Settings(**{"jwt_secret": SECRET, "_env_file": None, **overrides})


def _ok(content: str | None, finish_reason: str = "stop") -> tuple[int, dict[str, Any]]:
    return 200, {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "model": "openai/gpt-oss-120b",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
            }
        ],
    }


def _error(status: int, message: str, code: str | None = None) -> tuple[int, dict[str, Any]]:
    error: dict[str, Any] = {"message": message, "type": "invalid_request_error"}
    if code:
        error["code"] = code
    return status, {"error": error}


class FakeGroq(BaseHTTPRequestHandler):
    """POST /openai/v1/chat/completions only. `replies` is consumed in order; the last repeats."""

    replies: list[tuple[int, dict[str, Any]]] = []
    requests: list[dict[str, Any]] = []

    def do_POST(self) -> None:  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGroq.requests.append(
            {"path": self.path, "auth": self.headers.get("Authorization"), "body": payload}
        )
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            # What Groq answers for a wrong key.
            status, body = _error(401, "Invalid API Key", "invalid_api_key")
        else:
            status, body = self.replies[0] if len(self.replies) == 1 else self.replies.pop(0)
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def groq_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(providers.asyncio, "sleep", no_sleep)
    FakeGroq.requests = []
    FakeGroq.replies = [_ok(json.dumps(DRAFT))]
    server = HTTPServer(("127.0.0.1", 0), FakeGroq)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/openai/v1"
    server.shutdown()


def _provider(url: str, key: str = KEY, model: str = "openai/gpt-oss-120b") -> GroqProvider:
    return GroqProvider(key, model, timeout=5, base_url=url)


async def test_writes_a_draft_with_a_strict_schema(groq_url: str) -> None:
    draft = await _provider(groq_url).draft_email(sample_request())
    assert draft == EmailDraft(**DRAFT)
    (req,) = FakeGroq.requests
    assert req["path"] == "/openai/v1/chat/completions"
    assert req["auth"] == f"Bearer {KEY}"
    body = req["body"]
    assert body["model"] == "openai/gpt-oss-120b"
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"]["required"] == ["subject", "body"]
    assert fmt["json_schema"]["schema"]["additionalProperties"] is False
    assert body["reasoning_effort"] == "low" and body["include_reasoning"] is False
    assert body["messages"][0]["role"] == "system"
    assert "<crm_record>" in body["messages"][1]["content"]


async def test_other_models_use_json_object_mode(groq_url: str) -> None:
    draft = await _provider(groq_url, model="llama-3.3-70b-versatile").draft_email(sample_request())
    assert draft.subject == "Demo next week?"
    body = FakeGroq.requests[0]["body"]
    assert body["response_format"] == {"type": "json_object"}
    assert "JSON object" in body["messages"][0]["content"]
    # Reasoning settings only go to gpt-oss models; others would reject them.
    assert "reasoning_effort" not in body and "include_reasoning" not in body


async def test_bad_key_is_explained(groq_url: str) -> None:
    with pytest.raises(UpstreamError, match="rejected the API key"):
        await _provider(groq_url, key="gsk_wrong").draft_email(sample_request())


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (
            _error(
                404,
                "The model `llama-9` does not exist or you do not have access to it.",
                "model_not_found",
            ),
            "no model called 'openai/gpt-oss-120b'",
        ),
        (
            _error(
                400,
                "The model `mixtral-8x7b-32768` has been decommissioned.",
                "model_decommissioned",
            ),
            "retired the model",
        ),  # fmt: skip
        (_error(403, "Forbidden"), "not allowed to use this model"),
        (
            _error(
                429,
                "Rate limit reached for model on tokens per minute (TPM)",
                "rate_limit_exceeded",
            ),
            "rate limiting",
        ),  # fmt: skip
        (_error(413, "Request too large for model on tokens per minute"), "rate limiting"),
        (_error(498, "Flex tier capacity exceeded"), "at capacity"),
        (_error(400, "Failed to generate JSON", "json_validate_failed"), "unexpected"),
        (_error(500, "internal"), "returned an error"),
        (_ok("not json"), "unexpected"),
        (_ok(json.dumps({"subject": "Hi"})), "unexpected"),
        (_ok('{"subject": "Hi", "bo', finish_reason="length"), "unexpected"),
        (_ok(None), "unexpected"),
        ((200, {"choices": []}), "unexpected"),
        (
            (
                200,
                {
                    "choices": [
                        {
                            "message": {"content": None, "refusal": "I can't help with that."},
                            "finish_reason": "stop",
                        }
                    ]
                },
            ),
            "declined",
        ),  # fmt: skip
    ],
)
async def test_errors_become_clear_messages(
    groq_url: str, reply: tuple[int, dict[str, Any]], message: str
) -> None:
    FakeGroq.replies = [reply]
    with pytest.raises(UpstreamError, match=message):
        await _provider(groq_url).draft_email(sample_request())


async def test_rate_limits_and_server_errors_are_retried(groq_url: str) -> None:
    FakeGroq.replies = [
        _error(503, "busy"),
        _error(429, "slow down", "rate_limit_exceeded"),
        _ok(json.dumps(DRAFT)),
    ]
    draft = await _provider(groq_url).draft_email(sample_request())
    assert draft.subject == "Demo next week?"
    assert len(FakeGroq.requests) == 3


async def test_bad_request_is_not_retried(groq_url: str) -> None:
    FakeGroq.replies = [_error(400, "bad input")]
    with pytest.raises(UpstreamError):
        await _provider(groq_url).draft_email(sample_request())
    assert len(FakeGroq.requests) == 1


async def test_unreachable_server() -> None:
    with pytest.raises(UpstreamError, match="Could not reach"):
        await _provider("http://127.0.0.1:9/openai/v1").draft_email(sample_request())


def test_build_provider_uses_settings() -> None:
    provider = build_provider(_settings(llm_provider="groq", groq_api_key=KEY))
    assert isinstance(provider, GroqProvider)
    assert provider.name == "groq" and provider.model == "openai/gpt-oss-120b"
    provider = build_provider(
        _settings(llm_provider="groq", groq_api_key=KEY, llm_model="openai/gpt-oss-20b")
    )
    assert provider.model == "openai/gpt-oss-20b"
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        build_provider(_settings(llm_provider="groq"))


def test_default_base_url_is_groqs_openai_endpoint() -> None:
    assert _settings().groq_base_url == "https://api.groq.com/openai/v1"


async def test_ai_check_end_to_end(groq_url: str) -> None:
    settings = _settings(llm_provider="groq", groq_api_key=KEY, groq_base_url=groq_url)
    result = await run_check(settings)
    assert result.ok, result.problem
    assert result.provider == "groq" and result.model == "openai/gpt-oss-120b"


async def test_ai_check_missing_key() -> None:
    result = await run_check(_settings(llm_provider="groq"))
    assert not result.ok
    assert result.problem == "LLM_PROVIDER=groq but GROQ_API_KEY is empty"
    assert result.fix and "GROQ_API_KEY" in result.fix


async def test_ai_check_bad_key_has_a_fix(groq_url: str) -> None:
    settings = _settings(llm_provider="groq", groq_api_key="gsk_wrong", groq_base_url=groq_url)
    result = await run_check(settings)
    assert not result.ok
    assert result.fix and "console.groq.com/keys" in result.fix


async def test_ai_check_spots_an_xai_key_in_groq(groq_url: str) -> None:
    settings = _settings(llm_provider="groq", groq_api_key="xai-abc", groq_base_url=groq_url)
    result = await run_check(settings)
    assert result.fix and "LLM_PROVIDER=grok" in result.fix


async def test_ai_check_spots_a_groq_key_in_grok() -> None:
    # The real xAI would reject a gsk_ key; a fake provider stands in for it.
    class Rejects:
        name = "grok"
        model = "grok-4.7"

        async def draft_email(self, request: object) -> EmailDraft:
            raise UpstreamError("The AI provider rejected the API key")

    settings = _settings(llm_provider="grok", xai_api_key="gsk_abc")
    result = await run_check(settings, provider=Rejects())
    assert result.fix and "LLM_PROVIDER=groq" in result.fix


def test_production_needs_a_key_and_https() -> None:
    problems = production_problems(
        _settings(environment="production", llm_provider="groq", groq_base_url="http://x")
    )
    assert "LLM_PROVIDER=groq needs GROQ_API_KEY" in problems
    assert any("GROQ_BASE_URL" in p for p in problems)
