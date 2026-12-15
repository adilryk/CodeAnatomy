# CodeViva

> Understand any GitHub repo in plain English: ask questions, get answers that cite exact lines, trace how code runs, and rehearse your viva with an AI examiner.

[![CI](https://github.com/adilryk/Codex/actions/workflows/ci.yml/badge.svg)](https://github.com/adilryk/Codex/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![Next.js 15](https://img.shields.io/badge/Next.js-15-black)

![CodeViva demo: paste a repo URL, ask a question, click a citation, trace a call path, answer a viva question](docs/assets/codeviva-demo.gif)

<sub>Recorded in offline mode (no API key). With a key, answers are written explanations instead of extracted snippets.</sub>

**Contents:** [Features](#features) · [Install](#install-on-your-computer) · [How to use it](#how-to-use-it) · [Add an API key](#add-an-ai-key-optional) · [Stop, update, reset](#stop-update-or-reset) · [Troubleshooting](#troubleshooting) · [Development](#development) · [How it works](#how-it-works)

## Features

- **Cited answers:** answers point to exact lines (`path:start-end`), and a verifier checks those citations against the code.
- **Execution tracing:** follow what happens when a function runs, step by step. Calls it can't resolve are shown, not guessed.
- **Viva examiner:** practice questions at three difficulty levels, with scores, feedback and a report on what to revise.
- **Exports:** study guide and viva report (Markdown), and Anki flashcards (CSV).
- **Works without an API key:** offline mode is free. Add a key for full written explanations.

Supported languages: Python, JavaScript, TypeScript, Java, Go, C and C++.

## Install on your computer

Docker runs everything for you, so you don't need to install Python, Node or a database.

### 1. Install the requirements

| Tool | Windows / macOS | Linux |
|---|---|---|
| Git | [git-scm.com](https://git-scm.com/downloads) | your package manager |
| Docker | [Docker Desktop](https://www.docker.com/products/docker-desktop/) | [Docker Engine](https://docs.docker.com/engine/install/) with Compose v2.24+ |

Open Docker Desktop and wait until it says it is running. Then check both tools in a terminal (PowerShell on Windows):

```bash
git --version
docker compose version
```

### 2. Download the project

```bash
git clone https://github.com/adilryk/Codex.git
cd Codex
```

### 3. Create your settings file

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
```

macOS / Linux:

```bash
cp .env.example .env
```

You can leave `.env` unchanged. CodeViva then runs in free offline mode.

### 4. Start it

```bash
docker compose up --build
```

The first start downloads and builds everything, so it can take several minutes. Keep this terminal open.

### 5. Open it

Go to **<http://localhost:3000>** in your browser.

## How to use it

1. **Choose a repository.** Click **Try a demo repo**, or paste a public GitHub URL such as `github.com/owner/name` and click **Analyze**.
2. **Wait for indexing.** The workspace opens by itself when the progress bar finishes.
3. **Explore.** The left panel has **Files**, **Overview** and **Symbols**. Chat is in the middle and code is on the right. Press `Ctrl+K` (`Cmd+K` on macOS) to jump around quickly.
4. **Ask a question** in the chat, for example:
   - `Give me an overview of this repository`
   - `Where is user input validated?`
   - `What happens when <function name> is called?`
5. **Check the answer.** Click a citation to see the exact lines in the code panel.
6. **Trace a function.** Find it in the **Symbols** tab and click **Trace from here**.
7. **Rehearse your viva.** Click **Examiner mode**, choose the difficulty and number of questions, and answer them one at a time. Your report shows scores by category and what to **revise first**.
8. **Save your work.** Use the **Export** menu to download a study guide.

## Add an AI key (optional)

Without a key, answers are snippets taken from the code. With one, you get written explanations. Your provider charges for usage.

**Just for this browser tab:** open **Settings**, paste your key under **Your own API key**, and click **Use this key**. It is cleared when you reload the page.

**For every session:** edit `.env` with one of these setups.

OpenAI:

```ini
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=your-key-here
```

Anthropic (with free local embeddings):

```ini
LLM_MODEL=anthropic/claude-sonnet-4-5
ANTHROPIC_API_KEY=your-key-here
EMBEDDING_MODEL=hash
```

Then apply the change:

```bash
docker compose up -d
```

Never commit `.env` or share it. Git already ignores it.

<details>
<summary><b>Other useful settings</b></summary>

| Setting | Default | What it does |
|---|---|---|
| `DAILY_TOKEN_BUDGET` | `200000` | AI tokens allowed per user per day |
| `CHAT_RATE_PER_HOUR` | `30` | Questions per hour |
| `INDEX_RATE_PER_DAY` | `5` | Repositories analyzed per day |
| `MAX_REPO_MB` | `100` | Largest repository accepted |
| `GITHUB_TOKEN` | empty | Raises GitHub's public API rate limit |

Private repositories need a read-only GitHub App (`GITHUB_APP_*`). See [`.env.example`](.env.example) for every setting.

</details>

## Stop, update or reset

| Task | Command |
|---|---|
| Stop | `Ctrl+C`, or `docker compose down` |
| Start again in the background | `docker compose up -d` |
| See logs | `docker compose logs -f` |
| Update to the latest version | `git pull`, then `docker compose up --build -d` |
| **Delete all saved data** and start fresh | `docker compose down -v` |

## Troubleshooting

| Problem | Fix |
|---|---|
| `Cannot connect to the Docker daemon` or a `docker_engine` pipe error | Docker isn't running. Open Docker Desktop, wait for it to start, and try again. |
| `port is already allocated` | Another program uses port 3000 or 8000. Close it, or change the first number under `ports` in `docker-compose.yml` (for example `"3001:3000"`, then open `localhost:3001`). |
| The page doesn't load | Run `docker compose ps` and wait until `api` and `web` are running. If one keeps restarting, run `docker compose logs api web`. |
| "That isn't a GitHub repository URL" | Use the form `github.com/owner/name`. |
| Indexing fails | Check that the repo is public, uses a supported language and is within the size limit. `docker compose logs worker` shows the reason. |
| Answers are only code snippets | You're in offline mode. [Add an API key](#add-an-ai-key-optional). |
| Rate limit reached | Wait, or raise the limits in `.env` and run `docker compose up -d`. |

Still stuck? [Open an issue](https://github.com/adilryk/Codex/issues) with the error message. Remove any keys first.

## Development

<details>
<summary><b>Run the app without Docker Compose</b></summary>

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node 22 and [pnpm](https://pnpm.io/). Docker is used here only for the database and Redis:

```bash
docker run -d --name codeviva-dev-db -p 5432:5432 -e POSTGRES_USER=codeviva -e POSTGRES_PASSWORD=codeviva -e POSTGRES_DB=codeviva pgvector/pgvector:pg16
docker run -d --name codeviva-dev-redis -p 6379:6379 redis:7.4-alpine
```

Set these in `.env`:

```ini
DATABASE_URL=postgresql+psycopg://codeviva:codeviva@localhost:5432/codeviva
REDIS_URL=redis://localhost:6379/0
API_URL=http://localhost:8000
```

Then use three terminals, each starting in the project folder.

API:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

On Windows, replace the last line with `uv run uvicorn app.main:app --loop app.core.winloop:selector_loop`.

Index worker:

```bash
cd backend
uv run arq app.workers.arq_worker.WorkerSettings
```

Web app (PowerShell: run `$env:API_URL="http://localhost:8000"` first; macOS / Linux: `export API_URL=http://localhost:8000`):

```bash
cd frontend
pnpm install
pnpm dev
```

</details>

| Command | What it does |
|---|---|
| `make setup` | Install dependencies and git hooks |
| `make test` | Run backend and frontend tests |
| `make lint` | Run linters and type checks |
| `make eval` | Measure retrieval and citation quality |

`make` isn't included with Windows; run the matching commands from the [`Makefile`](Makefile) instead. While the app is running, interactive API docs are at <http://localhost:8000/api/v1/docs>.

To put CodeViva on a public server with HTTPS, follow [`docs/DEPLOY.md`](docs/DEPLOY.md).

## How it works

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

The worker downloads a repo, parses it into functions and classes, builds a call graph and stores a searchable index. For each question, the agents find relevant code, write an answer, and check its citations, retrying up to twice if the check fails.

Details: [Architecture](docs/ARCHITECTURE.md) · [Agent graph](docs/AGENT_GRAPH.md) · [API](docs/API_SPEC.md) · [Testing](docs/TESTING.md)

### Measured results

From the project's 105-question evaluation set, in offline mode:

| Metric | Result |
|---|---|
| Correct code found in top 8 results (recall@8) | 90.5% |
| Correct code found in top 3 results (recall@3) | 80% |
| Answers with valid citations | 100% |
| Answers containing all expected key terms | 40% |
| Median response time | 39 ms |

A valid citation means the cited code exists and matches. It doesn't guarantee that the explanation is right, so check important answers yourself.

### Security

Analyzed code is never executed. Detected secrets are redacted before code is stored or sent to an AI provider, though no detector catches everything. With an API key set, relevant code excerpts go to that provider. See [`docs/SECURITY.md`](docs/SECURITY.md).

## Contributing

Contributions are welcome. Start with [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md).

## Academic integrity

CodeViva is for understanding your own work. You are responsible for following your institution's rules.

## License

[MIT](LICENSE)
