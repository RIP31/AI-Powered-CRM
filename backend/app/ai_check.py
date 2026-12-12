"""Check that the configured AI provider really writes email drafts.

Makes one real draft with the provider from your settings (LLM_PROVIDER, LLM_MODEL,
ANTHROPIC_API_KEY, XAI_API_KEY, GROQ_API_KEY, OLLAMA_BASE_URL) for a made-up lead, and prints
the result and how long it took, or what is wrong and how to fix it. Needs no database.

    uv run python -m app.ai_check                        # whatever .env configures
    uv run python -m app.ai_check --provider ollama --model llama3.2:3b
    uv run python -m app.ai_check --provider grok --model grok-4.3
    uv run python -m app.ai_check --provider groq --model openai/gpt-oss-20b
    docker compose exec backend python -m app.ai_check   # inside the running stack

Exit code 0 means a valid draft came back; 1 means it did not.
"""

import argparse
import asyncio
import os
import sys
import time
from dataclasses import dataclass

# The check needs no auth; settings validation still wants a secret to import the app config.
os.environ.setdefault("JWT_SECRET", "ai-check-only-not-a-real-secret-0000000000")

import httpx  # noqa: E402
from pydantic import SecretStr  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.exceptions import UpstreamError  # noqa: E402
from app.modules.ai.prompts import SYSTEM, build_prompt  # noqa: E402
from app.modules.ai.providers import (  # noqa: E402
    ANTHROPIC_DEFAULT_MODEL,
    GROK_DEFAULT_MODEL,
    GROQ_DEFAULT_MODEL,
    OLLAMA_DEFAULT_MODEL,
    DraftRequest,
    EmailDraft,
    LLMProvider,
    build_provider,
)

SAMPLE_RECORD = {
    "first_name": "Priya",
    "last_name": "Shah",
    "job_title": "Head of Operations",
    "company": "Northwind Traders",
    "lead_status": "contacted",
    "notes": "Asked about pricing for 50 seats. Evaluating two vendors this quarter.",
    "recent_activity": "2026-12-01 call: Discovery call, wants a demo for her team",
}


@dataclass
class CheckResult:
    ok: bool
    provider: str
    model: str
    seconds: float
    draft: EmailDraft | None = None
    problem: str | None = None
    fix: str | None = None


def sample_request(sender: str = "Alex Rivera") -> DraftRequest:
    return DraftRequest(
        system=SYSTEM,
        prompt=build_prompt(
            purpose="follow_up",
            tone="friendly",
            sender=sender,
            record=SAMPLE_RECORD,
            instructions="Offer a 30-minute demo next week.",
        ),
        facts={**SAMPLE_RECORD, "purpose": "follow_up", "sender": sender, "instructions": ""},
    )


def _key_starts(key: SecretStr | None, prefix: str) -> bool:
    return key is not None and key.get_secret_value().strip().startswith(prefix)


def _fix_for(settings: Settings, problem: str) -> str:
    if settings.llm_provider == "anthropic":
        if "API key" in problem:
            return "Check ANTHROPIC_API_KEY in .env (create a key at console.anthropic.com)."
        if "no model" in problem or "not allowed" in problem:
            return (
                "Set LLM_MODEL to a model your key can use, or leave it empty for "
                f"{ANTHROPIC_DEFAULT_MODEL}."
            )
        return "Check the server's internet access and try again; see docs/ai-setup.md."
    if settings.llm_provider == "grok":
        if "API key" in problem and _key_starts(settings.xai_api_key, "gsk_"):
            return (
                "XAI_API_KEY holds a Groq key (gsk_...). Groq is not Grok: set "
                "LLM_PROVIDER=groq and GROQ_API_KEY=gsk_... instead."
            )
        if "API key" in problem:
            return "Check XAI_API_KEY in .env (create a key at console.x.ai under API Keys)."
        if "credits" in problem:
            return "Add credits or raise the spending limit at console.x.ai, then try again."
        if "no model" in problem or "not allowed" in problem:
            return (
                "Set LLM_MODEL to a model your key can use (see docs.x.ai models), or leave it "
                f"empty for {GROK_DEFAULT_MODEL}."
            )
        return (
            f"Check the server's internet access to {settings.xai_base_url} and try again; "
            "see docs/ai-setup.md."
        )
    if settings.llm_provider == "groq":
        if "API key" in problem and _key_starts(settings.groq_api_key, "xai-"):
            return (
                "GROQ_API_KEY holds an xAI key (xai-...). Grok is not Groq: set "
                "LLM_PROVIDER=grok and XAI_API_KEY=xai-... instead."
            )
        if "API key" in problem:
            return (
                "Check GROQ_API_KEY in .env: it starts with gsk_ and comes from "
                "console.groq.com/keys (not console.x.ai, which is Grok). No quotes or spaces."
            )
        if "rate limiting" in problem:
            return (
                "Wait a minute and try again. Free Groq keys have low per-minute limits; see "
                "console.groq.com/settings/limits."
            )
        if "no model" in problem or "not allowed" in problem or "retired" in problem:
            return (
                "Set LLM_MODEL to a model from console.groq.com/docs/models, or leave it empty "
                f"for {GROQ_DEFAULT_MODEL}."
            )
        if "capacity" in problem:
            return "Try again in a moment."
        return (
            f"Check the server's internet access to {settings.groq_base_url} and try again; "
            "see docs/ai-setup.md."
        )
    if settings.llm_provider == "ollama":
        if "ollama pull" in problem:
            return problem.split("run: ", 1)[-1] + "  (then run this check again)"
        if "reach" in problem:
            return (
                f"Start Ollama and check OLLAMA_BASE_URL ({settings.ollama_base_url}). From "
                "Docker use http://host.docker.internal:11434, or the compose profile's "
                "http://ollama:11434."
            )
        return "Try a larger model or a longer LLM_TIMEOUT_SECONDS; see docs/ai-setup.md."
    return "See docs/ai-setup.md."


async def _ollama_preflight(settings: Settings, model: str) -> str | None:
    """Ollama answers fast if it's up; catch "not running" and "model not pulled" clearly."""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            tags = (await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")).json()
    except (httpx.HTTPError, ValueError):
        return "Could not reach the local Ollama server"
    names = {m.get("name") for m in tags.get("models", [])}
    if model not in names and f"{model}:latest" not in names:
        return f"Ollama has no model called {model!r}; run: ollama pull {model}"
    return None


async def run_check(settings: Settings, provider: LLMProvider | None = None) -> CheckResult:
    name = settings.llm_provider
    if provider is None:
        if name == "anthropic" and settings.anthropic_api_key is None:
            return CheckResult(
                False, name, settings.llm_model or ANTHROPIC_DEFAULT_MODEL, 0.0,
                problem="LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is empty",
                fix="Add ANTHROPIC_API_KEY=... to .env, then restart the backend.",
            )  # fmt: skip
        if name == "grok" and settings.xai_api_key is None:
            return CheckResult(
                False, name, settings.llm_model or GROK_DEFAULT_MODEL, 0.0,
                problem="LLM_PROVIDER=grok but XAI_API_KEY is empty",
                fix="Add XAI_API_KEY=... to .env, then restart the backend.",
            )  # fmt: skip
        if name == "groq" and settings.groq_api_key is None:
            return CheckResult(
                False, name, settings.llm_model or GROQ_DEFAULT_MODEL, 0.0,
                problem="LLM_PROVIDER=groq but GROQ_API_KEY is empty",
                fix="Add GROQ_API_KEY=gsk_... to .env, then restart the backend.",
            )  # fmt: skip
        if name == "ollama":
            model = settings.llm_model or OLLAMA_DEFAULT_MODEL
            if problem := await _ollama_preflight(settings, model):
                return CheckResult(
                    False, name, model, 0.0, problem=problem, fix=_fix_for(settings, problem)
                )
        provider = build_provider(settings)
    started = time.perf_counter()
    try:
        draft = await provider.draft_email(sample_request())
    except UpstreamError as exc:
        elapsed = time.perf_counter() - started
        cause = f" ({type(exc.__cause__).__name__})" if exc.__cause__ else ""
        return CheckResult(
            False, provider.name, provider.model, elapsed,
            problem=exc.detail + cause, fix=_fix_for(settings, exc.detail),
        )  # fmt: skip
    elapsed = time.perf_counter() - started
    problem = None
    if not draft.subject.strip() or not draft.body.strip():
        problem = "The draft came back empty"
    elif "[" in draft.body and "]" in draft.body:
        problem = "The draft contains a placeholder like [Name]; try a larger model"
    return CheckResult(
        problem is None, provider.name, provider.model, elapsed, draft=draft, problem=problem
    )


def _print(result: CheckResult) -> None:
    print(f"Provider: {result.provider}")
    print(f"Model:    {result.model}")
    print(f"Time:     {result.seconds:.1f}s")
    if result.draft:
        print(f"\nSubject: {result.draft.subject}\n\n{result.draft.body}\n")
    if result.ok:
        note = (
            "  (offline template; set LLM_PROVIDER to use a real model)"
            if result.provider == "template"
            else ""
        )
        print(f"OK: the provider wrote a valid draft.{note}")
    else:
        print(f"FAILED: {result.problem}")
        if result.fix:
            print(f"Fix:    {result.fix}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--provider", choices=["template", "anthropic", "grok", "groq", "ollama"])
    parser.add_argument("--model", help="overrides LLM_MODEL")
    args = parser.parse_args()
    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.model:
        os.environ["LLM_MODEL"] = args.model
    get_settings.cache_clear()
    result = asyncio.run(run_check(get_settings()))
    _print(result)
    sys.exit(0 if result.ok else 1)


if __name__ == "__main__":
    main()
