# AskBot

A friendly, concise AI chat assistant in the browser.
**FastAPI** backend · **vanilla JS** frontend · free LLM APIs (**Groq → Gemini** fallback chain) · optional **Supabase** · deployed on **Vercel**.

The full plan, requirements traceability and architecture decisions are in [askbot.md](askbot.md).

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
copy .env.example .env      # add GROQ_API_KEY and/or GEMINI_API_KEY (keeps APP_ENV=development)
```

Run the API and the static site as two processes:

```powershell
.venv\Scripts\python -m uvicorn askbot.main:app --reload --port 8000
python -m http.server 5500 --directory public
```

Open <http://localhost:5500/?api=http://localhost:8000> (the `?api=` override only works on localhost).
Or use `vercel dev`, which serves both together on <http://localhost:3000>.

**Save your free quota while developing:** set `LLM_CHAIN=fake:echo` (development only) to use an echo provider.

## Checks

```powershell
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
.venv\Scripts\python -m mypy askbot
.venv\Scripts\python -m pytest -m "not live and not e2e" --cov=askbot --cov-fail-under=80
```

No test calls a real LLM. CI runs the same four commands.

## Layout

| Path | Purpose |
|---|---|
| `askbot/api` | HTTP routes only |
| `askbot/services` | Prompt assembly, history trimming, reply post-processing |
| `askbot/providers` | Groq/OpenAI-compatible and Gemini adapters, quota cache, fallback router |
| `askbot/repositories` | Optional Supabase persistence (no-op when disabled) |
| `askbot/core` | Config-independent plumbing: errors, logging, middleware, rate limiting, prompt |
| `public/` | Static frontend (no build step, strict-CSP friendly) |

Dependencies point downward: `api → services → providers/repositories`.

## Configuration

Everything is an environment variable validated at startup; see [.env.example](.env.example).
Startup fails fast on a malformed `LLM_CHAIN`, when no chain entry has a usable key, or when persistence is
enabled without Supabase settings. Model IDs live in `LLM_CHAIN`, so a retired model is a config change.

## Deploying to Vercel

1. Import the repo; Vercel uses `[tool.vercel] entrypoint = "askbot.main:app"` from `pyproject.toml`.
2. Set the environment variables from `.env.example` for Production and Preview.
3. Smoke test: `/api/health`, one chat message, Clear Chat, security headers on `/`, `/api/docs` returns 404 in production.
4. Confirm the `functions` key in `vercel.json` matches the function path in the first build output.

## Notes and known limits

- The rate limiter and quota cache are per serverless instance (best effort). Move them to a shared store for real production traffic.
- The client IP comes from the first `x-forwarded-for` value, which Vercel sets itself; do not rely on it behind an untrusted proxy.
- Free-tier providers may use prompts to improve their products. The UI warns users not to share personal information.
- Message content is never logged.

License: MIT
