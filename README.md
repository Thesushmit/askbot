# 🤖 AskBot

**A friendly, concise AI chat assistant that runs in your browser.**

[![CI](https://github.com/Thesushmit/askbot/actions/workflows/ci.yml/badge.svg)](https://github.com/Thesushmit/askbot/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Deployed on Vercel](https://img.shields.io/badge/Deployed%20on-Vercel-000000?logo=vercel)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

### 🔗 Live demo: [askbot-1.vercel.app](https://askbot-1.vercel.app/)

![AskBot home screen](docs/screenshots/home.png)

---

## Contents

- [Features](#-features)
- [Tech stack](#-tech-stack)
- [How it works](#-how-it-works)
- [Project structure](#-project-structure)
- [Getting started](#-getting-started)
- [Configuration](#-configuration)
- [API](#-api)
- [Testing and quality](#-testing-and-quality)
- [Deployment](#-deployment)
- [Security and privacy](#-security-and-privacy)
- [Known limits and roadmap](#-known-limits-and-roadmap)

## ✨ Features

**Chat experience**
- Replies from real large language models, using free API tiers
- A consistent persona: helpful, short, plain language, and honest when it doesn't know
- Conversation memory: recent turns are sent as context
- Chat survives a page refresh (`sessionStorage`, no database needed)
- Typing indicator, **Retry** on failed messages, and **Clear Chat** (which also cancels a pending reply)
- Responsive layout from phone to desktop, automatic dark mode, keyboard friendly

**Reliability**
- Ordered fallback chain across models and vendors (Groq, then Gemini)
- One retry for temporary failures, quota-aware skipping of exhausted models
- Hard 20-second request deadline, so users get a friendly message instead of a platform error
- One predictable JSON shape for every error, with a request ID for tracing

**Engineering**
- Layered, fully typed code (`mypy --strict`)
- Offline test suite that never calls a real model, with an 80% coverage gate
- Structured JSON logs that never contain message content
- Optional Supabase persistence behind a feature flag

## 🛠 Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Backend | FastAPI, Pydantic, pydantic-settings, httpx |
| Frontend | HTML, CSS, vanilla JavaScript (ES modules), no build step |
| AI models | Groq `gpt-oss-20b` → `gpt-oss-120b` → Google Gemini Flash |
| Database (optional) | Supabase Postgres via REST |
| Testing | pytest, pytest-asyncio, pytest-cov, respx |
| Quality | Ruff, mypy, pre-commit |
| CI/CD | GitHub Actions, Dependabot, Vercel |
| Packaging | `pyproject.toml`, `uv` |

## 🔄 How it works

### Architecture

```mermaid
flowchart LR
    subgraph Client["Browser"]
        UI["Static UI<br/>HTML · CSS · JS"]
        SS[("sessionStorage")]
        UI <--> SS
    end

    subgraph Vercel["Vercel"]
        CDN["CDN<br/>public/"]
        subgraph API["FastAPI function"]
            MW["Request ID<br/>and logging"]
            RL["Rate limiter"]
            SVC["Chat service"]
            RT{"Provider router"}
            MW --> RL --> SVC --> RT
        end
    end

    CDN -->|serves| UI
    UI -->|POST /api/chat| MW
    RT -->|1st| G1["Groq<br/>gpt-oss-20b"]
    RT -->|2nd| G2["Groq<br/>gpt-oss-120b"]
    RT -->|3rd| GM["Google Gemini<br/>Flash"]
    SVC -.->|optional| DB[("Supabase")]
```

### Life of a message

```mermaid
flowchart TD
    A([User sends a message]) --> B{Under the rate limit?}
    B -- No --> E1["429: please wait"]
    B -- Yes --> C{Valid input?}
    C -- No --> E2["422: invalid input"]
    C -- Yes --> D["Trim history and add the system prompt"]
    D --> F["Pick the next model in the chain"]
    F --> G{Reply within the time limit?}
    G -- Yes --> H["Clean up and cap the reply length"]
    H --> I([Show the reply])
    G -- "Temporary error" --> R["Retry once if time allows"]
    R --> G
    G -- "Quota or other error" --> J{More models and time left?}
    J -- Yes --> F
    J -- No --> E3["503 or 504: friendly error with Retry"]
```

## 📁 Project structure

```text
askbot/
├── askbot/              # Backend package
│   ├── api/             # HTTP routes only
│   ├── core/            # Prompt, errors, logging, middleware, rate limiting
│   ├── providers/       # Groq and Gemini adapters, fallback router, quota cache
│   ├── repositories/    # Optional Supabase persistence
│   ├── schemas/         # Request and response models
│   ├── services/        # History trimming and reply post-processing
│   ├── config.py        # Validated settings
│   └── main.py          # Application factory (Vercel entrypoint)
├── public/              # Static frontend served by the CDN
├── tests/               # Unit, integration and contract tests
├── supabase/            # SQL migration
├── pyproject.toml
└── vercel.json          # Function duration and security headers
```

## 🚀 Getting started

**You need:** Python 3.12 and a free API key from [Groq](https://console.groq.com) and/or [Google AI Studio](https://aistudio.google.com).

```powershell
git clone https://github.com/Thesushmit/askbot.git
cd askbot
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
copy .env.example .env
```

On macOS or Linux, use `source .venv/bin/activate` and `cp`. Then add your keys to `.env`.

Start the API:

```powershell
.venv\Scripts\python -m uvicorn askbot.main:app --reload --port 8000
```

In a second terminal, start the frontend:

```powershell
python -m http.server 5500 --directory public
```

Open <http://localhost:5500/?api=http://localhost:8000>. The `?api=` override works only on localhost.

> **Tip:** set `LLM_CHAIN=fake:echo` (development only) to work on the UI without using any quota.

## ⚙ Configuration

All settings are environment variables, validated at startup. See [.env.example](.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | none | Groq access |
| `GEMINI_API_KEY` | none | Gemini access |
| `LLM_CHAIN` | Groq 20b, Groq 120b, Gemini Flash | Ordered `provider:model` fallback list |
| `APP_ENV` | `production` (or `VERCEL_ENV`) | `development` enables the fake provider and API docs |
| `RATE_LIMIT_PER_MINUTE` | `6` | Per client; `0` disables |
| `REPLY_MAX_CHARS` | `1500` | Hard cap on reply length |
| `REQUEST_DEADLINE_SECONDS` | `20` | Total time budget for one reply |
| `ENABLE_PERSISTENCE` | `false` | Save chats to Supabase |

## 📡 API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a message and get a reply |
| `DELETE` | `/api/chat/{session_id}` | Delete stored messages for a session |
| `GET` | `/api/health` | Status and active model chain (uses no quota) |

```bash
curl -X POST https://askbot-1.vercel.app/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is an API?"}'
```

```json
{
  "reply": "An API is a set of rules that lets different programs talk to each other...",
  "provider": "groq",
  "model": "openai/gpt-oss-20b",
  "request_id": "req_3b7f8c55"
}
```

Errors always look like this:

```json
{
  "error": {
    "code": "LLM_BUSY",
    "message": "AskBot is very busy right now. Please try again shortly.",
    "retryable": true,
    "request_id": "req_8f2a1c"
  }
}
```

Interactive docs are at `/api/docs` outside production.

## ✅ Testing and quality

```powershell
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
.venv\Scripts\python -m mypy askbot
.venv\Scripts\python -m pytest --cov=askbot --cov-fail-under=80
```

CI runs these on every push to `main` and every pull request. To call the real models on purpose (this uses quota), run `pytest -m live`.

The audit results are in [AUDIT.md](AUDIT.md).

## ☁ Deployment

1. Import this repository at [vercel.com/new](https://vercel.com/new).
2. Add `GROQ_API_KEY` and `GEMINI_API_KEY` as environment variables.
3. Deploy. The entrypoint is already set in `pyproject.toml`.
4. Check `/api/health`, then send a message.

## 🔒 Security and privacy

- API keys stay on the server and are never sent to the browser or logged
- Strict Content Security Policy, `X-Frame-Options`, `nosniff` and `Referrer-Policy`
- Messages are rendered as plain text, which prevents script injection
- Clients cannot send `system` messages; the system prompt is added by the server
- Input length limits and per-client rate limiting
- Free AI tiers may use prompts to improve their products, so **don't share personal information**

## 🧭 Known limits and roadmap

- The rate limiter and quota cache are per serverless instance. A shared store such as Redis would be needed for real traffic.
- Free quotas are small, so the bot can be temporarily busy.
- Planned: streaming replies, Markdown rendering, browser end-to-end tests, user accounts.

The full design document, including architecture decisions, is [askbot.md](askbot.md).

## 📄 License

[MIT](LICENSE)
