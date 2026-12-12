"""Opt-in checks against a real model. Skipped unless LIVE_LLM_TESTS=1.

    LIVE_LLM_TESTS=1 LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... uv run pytest tests/live -v
    LIVE_LLM_TESTS=1 LLM_PROVIDER=grok XAI_API_KEY=... uv run pytest tests/live -v
    LIVE_LLM_TESTS=1 LLM_PROVIDER=groq GROQ_API_KEY=... uv run pytest tests/live -v
    LIVE_LLM_TESTS=1 LLM_PROVIDER=ollama LLM_MODEL=llama3.2:3b uv run pytest tests/live -v

They cost a few cents (Claude, Grok, Groq) or a few seconds of local compute (Ollama) per run, so CI
never runs them.
"""

import os

import pytest

from app.ai_check import run_check
from app.core.config import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("LIVE_LLM_TESTS") != "1", reason="set LIVE_LLM_TESTS=1 to call a real model"
)


async def test_configured_provider_writes_a_usable_draft() -> None:
    settings = Settings()  # type: ignore[call-arg]  # from the environment, like the app
    assert settings.llm_provider != "template", "set LLM_PROVIDER=anthropic, grok, groq or ollama"
    result = await run_check(settings)
    assert result.ok, f"{result.problem} | fix: {result.fix}"
    assert result.draft is not None
    body = result.draft.body
    assert "Priya" in body, "the draft should greet the lead by name"
    assert "Alex Rivera" in body, "the draft should be signed by the rep"
    assert len(body.split()) <= 220, "the prompt asks for under 150 words"
    # The sample lead's notes never mention a discount; the model must not invent one.
    assert "%" not in body and "discount" not in body.lower()
