# CodeViva

> Understand any GitHub repo in plain English — trace execution paths, get cited answers, and rehearse your viva with an AI examiner.

<!-- hero GIF here -->

## Features
- Three-pane workspace: context · chat · code viewer
- Cited answers (`path:lines`) verified against the code
- Execution-path tracing via Tree-sitter call graphs
- Viva examiner mode + Markdown/Anki export
- Secret redaction, read-only access, token budgets

## Quickstart
```bash
git clone <repo> && cd codeviva
cp .env.example .env   # add an LLM API key
docker compose up
# open http://localhost:3000
```

## Docs
See [`docs/`](docs/) — architecture, agent graph, API, security, testing.

## Academic integrity
Built for understanding your own work. You are responsible for following your institution's rules.

## License
MIT
