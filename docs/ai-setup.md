# Setting up a real AI model for email drafts

Out of the box, "Draft email" uses the offline **template** provider. It needs no key or network
access, but every draft follows the same pattern. Switch to Claude or Grok for drafts from a
hosted model, or to Ollama for a free model that runs on your own machine. Then confirm it works with the check
command below.

| | Claude (Anthropic API) | Grok (xAI API) | Ollama (local) |
|---|---|---|---|
| Quality | Best | Very good | Good with 7–8B models, weaker with small ones |
| Cost | Pay per use, roughly a cent per draft with `claude-opus-5-5` | Pay per use, under a cent per draft with `grok-4.7` ($2 / $6 per million input / output tokens) | Free |
| Needs | An API key and internet access from the server | An API key and internet access from the server | 8 GB+ RAM for an 8B model, 4 GB for a 3B one. A GPU helps but isn't required |
| Data | Draft inputs are sent to Anthropic | Draft inputs are sent to xAI (not stored: the app sends `store: false`) | Nothing leaves the machine |

## Option A: Claude

1. Create an API key at <https://console.anthropic.com/> under **API keys**. New accounts must
   add a little credit first.
2. In `.env`:
   ```
   LLM_PROVIDER=anthropic
   ANTHROPIC_API_KEY=sk-ant-...
   LLM_MODEL=            # empty = claude-opus-5-5
   ```
3. Restart: `docker compose up -d backend worker`
4. Check it (see below).

Notes:
- The app asks Claude for structured output (a subject and a body) at low effort, and turns
  on Anthropic's server-side fallback. If the model declines a request, it is retried on a
  fallback model in the same call.
- `AI_DRAFTS_PER_HOUR` (default 30) caps how many drafts each user can make per hour, which
  bounds your bill.
- Never commit `.env`. In production the API refuses to start with `LLM_PROVIDER=anthropic`
  and no key.

## Option B: Grok (xAI)

1. Sign in at <https://console.x.ai/>, add some credit under **Billing**, and create a key under
   **API Keys**. It starts with `xai-`.
2. In `.env`:
   ```
   LLM_PROVIDER=grok
   XAI_API_KEY=xai-...
   LLM_MODEL=            # empty = grok-4.7; grok-4.3 is cheaper
   ```
   Leave `XAI_BASE_URL=https://api.x.ai/v1` as it is.
3. Restart: `docker compose up -d backend worker`
4. Check it (see below).

Notes:
- The app calls xAI's Responses API (`POST /v1/responses`) with a strict JSON schema, so Grok
  must answer with exactly a subject and a body, which the app validates again.
- Rate limits and xAI server errors are retried twice with a short backoff.
- `AI_DRAFTS_PER_HOUR` caps drafts per user, and in production the API refuses to start with
  `LLM_PROVIDER=grok` and no key.
- Model names change; see <https://docs.x.ai/developers/models> for the current list.

## Option C: Ollama

**Ollama installed on your computer** (simplest on Windows and macOS):

1. Install Ollama from <https://ollama.com/download> and start it.
2. Download a model: `ollama pull llama3.1:8b`. On a machine with less memory, use
   `ollama pull llama3.2:3b`.
3. In `.env`:
   ```
   LLM_PROVIDER=ollama
   LLM_MODEL=llama3.1:8b
   OLLAMA_BASE_URL=http://host.docker.internal:11434
   ```
   `host.docker.internal` is how the containers reach your computer. Docker Desktop provides it,
   and `docker-compose.yml` maps it on Linux too.
4. Restart: `docker compose up -d backend worker`

**Ollama in Docker** (nothing to install on the computer):

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull llama3.1:8b
```
In `.env`, set `LLM_PROVIDER=ollama`, `LLM_MODEL=llama3.1:8b` and
`OLLAMA_BASE_URL=http://ollama:11434`. Then run `docker compose up -d backend worker`.
Models are kept in the `ollama_models` volume.

The first draft after a restart is slow while the model loads into memory. If drafts time out
on a slow machine, raise `LLM_TIMEOUT_SECONDS` (default 60).

## Check that it works

```bash
docker compose exec backend python -m app.ai_check
```

This makes one real draft for a made-up lead with the provider from your settings. It prints
the draft, the time it took, and **OK** or **FAILED** with a suggested fix. It needs no database
and no signed-in user. The exit code is 0 for OK and 1 for FAILED. You can also try another
provider or model without editing `.env`:

```bash
docker compose exec backend python -m app.ai_check --provider ollama --model llama3.2:3b
docker compose exec backend python -m app.ai_check --provider grok --model grok-4.3
```

| Message | Meaning |
|---|---|
| `ANTHROPIC_API_KEY is empty` | The key isn't in `.env`, or the backend wasn't restarted after adding it |
| `XAI_API_KEY is empty` | Same, for Grok |
| `The AI provider rejected the API key` | The key is wrong or was revoked |
| `The xAI account has no credits left or hit its spending limit` | Add credit or raise the limit at console.x.ai |
| `The AI provider has no model called ...` | `LLM_MODEL` has a typo; leave it empty for the default |
| `Could not reach the local Ollama server` | Ollama isn't running, or `OLLAMA_BASE_URL` is wrong for where it runs |
| `Ollama has no model called ...; run: ollama pull ...` | The model hasn't been downloaded yet |
| `The local model returned an unexpected response` | The model didn't return valid JSON. Try a larger model |
| `The draft contains a placeholder like [Name]` | The model ignored the instructions. Try a larger model |

Then open a lead in the app and click **Draft email**. The note under the draft names the
model, or says "offline template mode" if the app is still using the template.

## Live tests (optional)

`backend/tests/live/` holds one test that calls the real model and checks the draft:

- it greets the lead
- it is signed by the rep
- it stays short
- it doesn't invent a discount

It is skipped unless you ask for it, so CI never spends money:

```bash
cd backend
LIVE_LLM_TESTS=1 LLM_PROVIDER=ollama LLM_MODEL=llama3.1:8b uv run pytest tests/live -v
LIVE_LLM_TESTS=1 LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=sk-ant-... uv run pytest tests/live -v
LIVE_LLM_TESTS=1 LLM_PROVIDER=grok XAI_API_KEY=xai-... uv run pytest tests/live -v
```
