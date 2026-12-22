# AskBot code audit

Audit of the implementation against [askbot.md](askbot.md). Run on 22 Dec 2026.

## What was checked

| Area | Method | Result |
|---|---|---|
| Lint / format | `ruff` (E, F, I, B, UP, SIM, ASYNC, S) | clean |
| Types | `mypy --strict` on `askbot/` (29 files) | clean |
| Tests | 98 offline tests (unit, integration, contract), no real LLM calls | pass, 98% line coverage (gate: 80%) |
| Error mapping | Every response, success and error, validated against its Pydantic schema | pass |
| Secret / detail leakage | Provider error text and exception messages must not appear in client bodies | pass |
| XSS | `<img onerror>` message in a real browser; all text via `textContent` | inert |
| Failure UX | Offline then Retry, mid-request Clear Chat (late reply discarded), refresh persistence | pass |
| Layout | 375px viewport, dark mode | pass |
| Fail-fast config | Malformed chain, no usable key, persistence without Supabase, deadline < timeout | refuse to start |

## Defects found and fixed during the audit

1. **The 20s deadline was not enforced.** httpx timeouts are per phase, so one provider call could run about 16s and overrun the browser's 25s abort. Each call is now wrapped in `asyncio.timeout`, with a real-clock regression test.
2. **`APP_ENV` failed open.** An unset value meant development (docs exposed, fake provider allowed). It now defaults to `production` and also honours Vercel's `VERCEL_ENV`.
3. **A config value could lock a chat.** `REPLY_MAX_CHARS` above the 4,000-char history item limit would make the next request 422 forever. It is now bounded.
4. **A deadline under 3s made every request 504.** `REQUEST_DEADLINE_SECONDS` now has a 3s floor. The router's attempt/retry floors are constructor parameters.
5. **Clear Chat ran its network call before resetting the UI.** The UI now resets first, and `deleteSession` cannot throw.
6. **Ruff 0.17 reformats Python snippets inside Markdown** and rewrote a block in `askbot.md`. It was restored byte for byte, and `*.md` is now excluded from ruff.
7. **The live smoke test never reached a real provider.** The test suite's echo setting overrode `.env`, so it could pass with broken keys. The test now clears it and rejects an echo reply.
8. **The Gemini fallback rejected every request.** `gemini-flash-latest` does not support the plan's `minimal` thinking level (HTTP 400). The default is now `low`. A successful Gemini reply is still unconfirmed: the retests got HTTP 503 (high demand).
9. **A plain `pytest` run called the real API** once keys existed. Live and e2e tests are now excluded unless requested with `-m`.

## Deliberate deviations from the plan

- Rate limiting is a route dependency on `POST /api/chat`, not global middleware, so health checks and session deletes don't consume quota.
- `DELETE /api/chat/{id}` is idempotent and returns 204 even when persistence is off, so the frontend needs no feature probe.
- `providers/factory.py` was added to build the router from settings.

## Known limits (not defects)

- The rate limiter and quota cache are per serverless instance (best effort). Use a shared store for real production traffic.
- `x-forwarded-for` is trusted for the client IP, which is only safe where the platform overwrites it (Vercel).
- Not verifiable locally, so check on the first deploy: the `functions` path in `vercel.json`, the `[tool.vercel]` entrypoint, and the strict CSP under Vercel's CDN. The strict CSP is only applied by Vercel, so it was never exercised in the local browser runs.
- Browser end-to-end (Playwright) tests are not written; the UI was exercised manually in a browser.
- Live provider behaviour (Groq/Gemini model IDs, quotas, the `thinkingLevel` field) is untested without keys. Run `pytest -m live` once keys are set, and re-check §5.1 of the plan.
- No dependency vulnerability scan was run.
