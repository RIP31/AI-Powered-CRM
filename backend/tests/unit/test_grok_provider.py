"""The Grok (xAI) provider against a fake xAI Responses API server."""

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
from app.modules.ai.providers import EmailDraft, GrokProvider, build_provider

SECRET = "x" * 40
KEY = "xai-test-key"
DRAFT = {"subject": "Demo next week?", "body": "Hi Priya,\n\nThanks.\n\nAlex Rivera"}


def _settings(**overrides: Any) -> Settings:
    return Settings(**{"jwt_secret": SECRET, "_env_file": None, **overrides})


def _message(text: str) -> dict[str, Any]:
    return {
        "type": "message",
        "role": "assistant",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def _ok(text: str) -> tuple[int, dict[str, Any]]:
    return 200, {
        "id": "resp_1",
        "object": "response",
        "status": "completed",
        # Reasoning models put a reasoning item before the message.
        "output": [{"type": "reasoning", "summary": []}, _message(text)],
    }


class FakeXAI(BaseHTTPRequestHandler):
    """POST /v1/responses only. `replies` is consumed in order; the last one repeats."""

    replies: list[tuple[int, dict[str, Any]]] = []
    requests: list[dict[str, Any]] = []

    def do_POST(self) -> None:  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeXAI.requests.append(
            {"path": self.path, "auth": self.headers.get("Authorization"), "body": payload}
        )
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            status, body = 400, {"code": "Client specified an invalid argument",
                                 "error": "Incorrect API key provided: xa***ad."}  # fmt: skip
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
def xai_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(providers.asyncio, "sleep", no_sleep)
    FakeXAI.requests = []
    FakeXAI.replies = [_ok(json.dumps(DRAFT))]
    server = HTTPServer(("127.0.0.1", 0), FakeXAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


def _provider(url: str, key: str = KEY, model: str = "grok-4.7") -> GrokProvider:
    return GrokProvider(key, model, timeout=5, base_url=url)


async def test_writes_a_draft_with_a_strict_schema(xai_url: str) -> None:
    draft = await _provider(xai_url).draft_email(sample_request())
    assert draft == EmailDraft(**DRAFT)
    (req,) = FakeXAI.requests
    assert req["path"] == "/v1/responses"
    assert req["auth"] == f"Bearer {KEY}"
    body = req["body"]
    assert body["model"] == "grok-4.7"
    assert body["store"] is False  # xAI must not keep CRM data
    fmt = body["text"]["format"]
    assert fmt["type"] == "json_schema" and fmt["strict"] is True
    assert fmt["schema"]["required"] == ["subject", "body"]
    assert fmt["schema"]["additionalProperties"] is False
    assert body["input"][0]["role"] == "system"
    assert "<crm_record>" in body["input"][1]["content"]


async def test_bad_key_is_explained(xai_url: str) -> None:
    with pytest.raises(UpstreamError, match="rejected the API key"):
        await _provider(xai_url, key="xai-wrong").draft_email(sample_request())


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((404, {"error": "The model grok-9 does not exist"}), "no model called 'grok-4.7'"),
        ((400, {"error": {"message": "Model not found: grok-4.7"}}), "no model called"),
        ((403, {"error": "Forbidden"}), "not allowed to use this model"),
        (
            (429, {"error": "Your team doesn't have any credits or licenses yet."}),
            "no credits left",
        ),
        ((429, {"error": "Too many requests"}), "rate limiting"),
        ((500, {"error": "internal"}), "returned an error"),
        ((200, {"status": "completed", "output": [_message("not json")]}), "unexpected"),
        ((200, {"status": "incomplete", "output": []}), "unexpected"),
        (
            (
                200,
                {
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "refusal", "refusal": "I can't help with that."}],
                        }
                    ],
                },
            ),
            "declined",
        ),  # fmt: skip
    ],
)
async def test_errors_become_clear_messages(
    xai_url: str, reply: tuple[int, dict[str, Any]], message: str
) -> None:
    FakeXAI.replies = [reply]
    with pytest.raises(UpstreamError, match=message):
        await _provider(xai_url).draft_email(sample_request())


async def test_server_errors_are_retried(xai_url: str) -> None:
    FakeXAI.replies = [
        (503, {"error": "busy"}),
        (429, {"error": "slow down"}),
        _ok(json.dumps(DRAFT)),
    ]
    draft = await _provider(xai_url).draft_email(sample_request())
    assert draft.subject == "Demo next week?"
    assert len(FakeXAI.requests) == 3


async def test_bad_request_is_not_retried(xai_url: str) -> None:
    FakeXAI.replies = [(422, {"error": "bad input"})]
    with pytest.raises(UpstreamError):
        await _provider(xai_url).draft_email(sample_request())
    assert len(FakeXAI.requests) == 1


async def test_unreachable_server() -> None:
    with pytest.raises(UpstreamError, match="Could not reach"):
        await _provider("http://127.0.0.1:9/v1").draft_email(sample_request())


def test_build_provider_uses_settings() -> None:
    provider = build_provider(_settings(llm_provider="grok", xai_api_key=KEY))
    assert isinstance(provider, GrokProvider)
    assert provider.name == "grok" and provider.model == "grok-4.7"
    provider = build_provider(_settings(llm_provider="grok", xai_api_key=KEY, llm_model="grok-4.3"))
    assert provider.model == "grok-4.3"
    with pytest.raises(RuntimeError, match="XAI_API_KEY"):
        build_provider(_settings(llm_provider="grok"))


async def test_ai_check_end_to_end(xai_url: str) -> None:
    settings = _settings(llm_provider="grok", xai_api_key=KEY, xai_base_url=xai_url)
    result = await run_check(settings)
    assert result.ok, result.problem
    assert result.provider == "grok" and result.model == "grok-4.7"


async def test_ai_check_missing_key() -> None:
    result = await run_check(_settings(llm_provider="grok"))
    assert not result.ok
    assert result.problem == "LLM_PROVIDER=grok but XAI_API_KEY is empty"
    assert result.fix and "XAI_API_KEY" in result.fix


async def test_ai_check_bad_key_has_a_fix(xai_url: str) -> None:
    settings = _settings(llm_provider="grok", xai_api_key="xai-wrong", xai_base_url=xai_url)
    result = await run_check(settings)
    assert not result.ok
    assert result.fix and "console.x.ai" in result.fix


def test_production_needs_a_key_and_https() -> None:
    problems = production_problems(
        _settings(environment="production", llm_provider="grok", xai_base_url="http://x")
    )
    assert "LLM_PROVIDER=grok needs XAI_API_KEY" in problems
    assert any("XAI_BASE_URL" in p for p in problems)
