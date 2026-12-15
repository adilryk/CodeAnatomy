<div align="center">

# CodeAnatomy

**Understand any GitHub repository in plain English, with verified line citations, step-by-step execution traces and an AI viva examiner.**

[![CI](https://github.com/adilryk/CodeAnatomy/actions/workflows/ci.yml/badge.svg)](https://github.com/adilryk/CodeAnatomy/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Node 22 · Next.js 15](https://img.shields.io/badge/node%2022-Next.js%2015-black?logo=nextdotjs)
![Docker Compose](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![Languages](https://img.shields.io/badge/languages-Python%20%C2%B7%20JS%20%C2%B7%20TS%20%C2%B7%20Java%20%C2%B7%20Go%20%C2%B7%20C%20%C2%B7%20C%2B%2B-informational)

[Features](#features) · [Quick Start](#quick-start) · [How It Works](#how-it-works) · [Benchmarks](#benchmarks) · [Configuration](#configuration) · [Development](#development)

</div>

![CodeAnatomy demo: paste a repo URL, ask a question, click a citation, trace a call path, answer a viva question](docs/assets/codeviva-demo.gif)

<sub>Recorded in offline mode (no API key), where answers are snippets taken from the code. With a key, answers are written explanations.</sub>

## Why CodeAnatomy?

Many "chat with your codebase" tools give fluent answers that you can't check. CodeAnatomy is built so you can check every answer:

- **Every answer has citations you can check.** Each claim cites `path:start-end`. A verifier node checks those lines against the code. If a citation doesn't match, the agents search again and rewrite the answer, up to twice, then flag the answer as low confidence instead of passing it off as verified.
- **Tracing shows what it couldn't resolve.** Execution traces follow a real call graph built from parsed functions and classes. When a call can't be resolved, the trace says so instead of guessing.
- **It tests what you understood.** The Viva Examiner asks questions at three difficulty levels, scores you by category and tells you what to revise first. You can export a study guide and viva report (Markdown) and Anki flashcards (CSV).

## Features

| Feature | What you get |
|---|---|
| **Cited answers** | Answers point to exact lines (`path:start-end`). Click a citation to open those lines in the code panel. |
| **Execution tracing** | Pick a symbol and click **Trace from here** to follow its call path step by step. Unresolved calls are shown as unresolved. |
| **Viva examiner** | Practice questions at three difficulty levels, with scores, feedback and a report on what to revise. |
| **Exports** | Study guide and viva report (Markdown), and Anki flashcards (CSV). |
| **Free offline mode** | Works with no API key and at no cost. Add a key for full written explanations. |
| **Supported languages** | Python, JavaScript, TypeScript, Java, Go, C and C++ |

## Quick Start

Docker runs everything for you, so you don't need to install Python, Node or a database.

**1. Install the prerequisites**

| Tool | Windows / macOS | Linux |
|---|---|---|
| Git | [git-scm.com](https://git-scm.com/downloads) | your package manager |
| Docker | [Docker Desktop](https://www.docker.com/products/docker-desktop/) | [Docker Engine](https://docs.docker.com/engine/install/) with Compose v2.24+ |

Start Docker Desktop and wait until it's running, then check both tools (in PowerShell on Windows):

```bash
git --version
docker compose version
```

**2. Clone the repository**

```bash
git clone https://github.com/adilryk/CodeAnatomy.git
cd CodeAnatomy
```

**3. Create your settings file**

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

```bash
# macOS / Linux
cp .env.example .env
```

If you leave `.env` unchanged, CodeAnatomy runs in free offline mode.

**4. Start it**

```bash
docker compose up --build
```

The first build downloads everything and can take several minutes. Keep this terminal open.

**5. Open <http://localhost:3000>**

### Your first 5 minutes

1. **Analyze a repository.** Click **Try a demo repo**, or paste a public GitHub URL such as `github.com/owner/name` and click **Analyze**. The workspace opens by itself when indexing finishes.
2. **Look around.** The left panel has **Files**, **Overview** and **Symbols**. Chat is in the middle and code is on the right. Press `Ctrl+K` (`Cmd+K` on macOS) to jump anywhere.
3. **Ask a question and check the answer.** Try `Give me an overview of this repository`, `Where is user input validated?` or `What happens when <function name> is called?`. Then click a citation to see the exact lines.
4. **Trace a function.** Find it in the **Symbols** tab and click **Trace from here**.
5. **Rehearse your viva.** Click **Examiner mode**, choose the difficulty and number of questions, and answer them one at a time. The report shows scores by category and what to **revise first**.
6. **Export.** Use the **Export** menu to download a study guide, viva report or Anki deck.

## Configuration

### Adding an LLM API key (optional)

| | Offline mode (default) | API key mode |
|---|---|---|
| **Answers** | Snippets taken from the code | Written explanations |
| **Setup** | None | A key from OpenAI, Anthropic or another provider supported by LiteLLM |
| **Cost** | Free | Your provider charges for usage |

**Just for this browser tab:** open **Settings**, paste your key under **Your own API key** and click **Use this key**. The key is cleared when you reload the page.

**For every session:** add one of these setups to `.env`.

```env
# OpenAI
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=your-key-here
```

```env
# Anthropic (with free local embeddings)
LLM_MODEL=anthropic/claude-sonnet-4-5
ANTHROPIC_API_KEY=your-key-here
EMBEDDING_MODEL=hash
```

Then apply the change:

```bash
docker compose up -d
```

> [!WARNING]
> Never commit `.env` or share it. Git already ignores it.

### Other settings

| Setting | Default | What it does |
|---|---|---|
| `DAILY_TOKEN_BUDGET` | `200000` | AI tokens allowed per user per day |
| `CHAT_RATE_PER_HOUR` | `30` | Questions per hour |
| `INDEX_RATE_PER_DAY` | `5` | Repositories analyzed per day |
| `MAX_REPO_MB` | `100` | Largest repository accepted |
| `GITHUB_TOKEN` | empty | Raises GitHub's public API rate limit |

Private repositories need a read-only GitHub App (`GITHUB_APP_*`). See [`.env.example`](.env.example) for every setting.

## How It Works

```mermaid
flowchart LR
  U[Browser] --> P[Next.js web app]
  P --> API[FastAPI]
  API --> PG[(Postgres + pgvector)]
  API --> R[(Redis)]
  R --> W[Index worker]
  W --> GH[GitHub]
  W --> TS[Tree-sitter parser + call graph]
  W --> PG
  API --> LG[LangGraph agents] --> LLM[LiteLLM: your AI provider]
```

The index worker downloads a repository and parses it with Tree-sitter into functions and classes. It then builds a call graph and stores a searchable index in Postgres, with vector search through pgvector and keyword search through full-text search. For each question, LangGraph agents retrieve the relevant code and write an answer. A verifier checks every citation against the indexed code. If a citation doesn't hold, retrieval runs again with that feedback, up to twice. After that, the answer is shown with a low-confidence banner.

Deep dives: [Architecture](docs/ARCHITECTURE.md) · [Agent graph](docs/AGENT_GRAPH.md) · [API](docs/API_SPEC.md) · [Testing](docs/TESTING.md)

### Benchmarks

Results from the project's 105-question evaluation set, in offline mode:

| Metric | Result |
|---|---|
| Correct code in the top 8 results (recall@8) | 90.5% |
| Correct code in the top 3 results (recall@3) | 80% |
| Answers with valid citations | 100% |
| Answers containing all expected key terms | 40% |
| Median response time | 39 ms |

A valid citation means the cited code exists and matches. It doesn't guarantee that the explanation is correct, so check important answers yourself.

## Operations

<details>
<summary><b>Manage, update and reset containers</b></summary>

<br>

| Task | Command |
|---|---|
| Stop | `Ctrl+C`, or `docker compose down` |
| Start again in the background | `docker compose up -d` |
| See logs | `docker compose logs -f` |
| Update to the latest version | `git pull`, then `docker compose up --build -d` |
| **Delete all saved data** and start fresh | `docker compose down -v` |

</details>

<details>
<summary><b>Troubleshooting</b></summary>

<br>

| Problem | Fix |
|---|---|
| `Cannot connect to the Docker daemon` or a `docker_engine` pipe error | Docker isn't running. Open Docker Desktop, wait for it to start, and try again. |
| `port is already allocated` | Another program uses port 3000 or 8000. Close it, or change the first number under `ports` in `docker-compose.yml` (for example `"3001:3000"`, then open `localhost:3001`). |
| The page doesn't load | Run `docker compose ps` and wait until `api` and `web` are running. If one keeps restarting, run `docker compose logs api web`. |
| "That isn't a GitHub repository URL" | Use the form `github.com/owner/name`. |
| Indexing fails | Check that the repo is public, uses a supported language and is within the size limit. `docker compose logs worker` shows the reason. |
| Answers are only code snippets | You're in offline mode. [Add an API key](#adding-an-llm-api-key-optional). |
| Rate limit reached | Wait, or raise the limits in `.env` and run `docker compose up -d`. |

Still stuck? [Open an issue](https://github.com/adilryk/CodeAnatomy/issues) with the error message. Remove any keys first.

</details>

## Development

<details>
<summary><b>Local development (without Docker Compose)</b></summary>

<br>

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node 22 and [pnpm](https://pnpm.io/). Docker is used here only for the database and Redis:

```bash
docker run -d --name codeviva-dev-db -p 5432:5432 -e POSTGRES_USER=codeviva -e POSTGRES_PASSWORD=codeviva -e POSTGRES_DB=codeviva pgvector/pgvector:pg16
docker run -d --name codeviva-dev-redis -p 6379:6379 redis:7.4-alpine
```

Set these in `.env`:

```env
DATABASE_URL=postgresql+psycopg://codeviva:codeviva@localhost:5432/codeviva
REDIS_URL=redis://localhost:6379/0
API_URL=http://localhost:8000
```

Then open three terminals, each starting in the project folder.

**1. API**

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

On Windows, replace the last line with:

```powershell
uv run uvicorn app.main:app --loop app.core.winloop:selector_loop
```

**2. Index worker**

```bash
cd backend
uv run arq app.workers.arq_worker.WorkerSettings
```

**3. Web app**

```powershell
# Windows (PowerShell)
$env:API_URL="http://localhost:8000"
```

```bash
# macOS / Linux
export API_URL=http://localhost:8000
```

```bash
cd frontend
pnpm install
pnpm dev
```

**Make targets**

| Command | What it does |
|---|---|
| `make setup` | Install dependencies and git hooks |
| `make test` | Run backend and frontend tests |
| `make lint` | Run linters and type checks |
| `make eval` | Measure retrieval and citation quality |

`make` isn't included with Windows; run the matching commands from the [`Makefile`](Makefile) instead. While the app is running, interactive API docs are at <http://localhost:8000/api/v1/docs>.

To put CodeAnatomy on a public server with HTTPS, follow [`docs/DEPLOY.md`](docs/DEPLOY.md).

</details>

## Security

Analyzed code is never executed. Detected secrets are redacted before code is stored or sent to an AI provider, though no detector catches everything. With an API key set, relevant code excerpts are sent to that provider. See [`docs/SECURITY.md`](docs/SECURITY.md).

## Academic integrity

CodeAnatomy is for understanding your own work. You are responsible for following your institution's rules.

## Contributing

Contributions are welcome. Start with [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md) and follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
