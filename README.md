# thoth

A configurable, agentic support bot that becomes an expert in any team's domain via RAG.

Each team runs **its own instance**: the same image, pointed at that team's docs and config, with its own database. Teams never share data, and one team's setup can't affect another's. [Platform Engineering](examples/platform-engineering/README.md) is the first example.

> Named after Thoth, the Egyptian god of knowledge and writing.

## Status

🚧 **Early days.** Right now thoth is a streaming chat API in front of a local model, with Open WebUI as the chat window. It answers questions from a team's docs, and lists the pages it used. The project is being built in small, reviewable PRs, phase by phase. See [docs/PLAN.md](docs/PLAN.md) for the full plan, current status, and decision log.

## Architecture

```mermaid
flowchart LR
    slack("Slack")

    subgraph compose["Docker Compose"]
        webui("<b>Open WebUI</b><br/>chat window")
        thoth("<b>thoth</b><br/>chat API")
        gateway("<b>LiteLLM</b><br/>model gateway")
        db[("<b>Team docs</b><br/>Postgres + pgvector")]
        agent("<b>Agent and tools</b><br/>LangGraph + MCP")
        traces("<b>Phoenix</b><br/>tracing")
    end

    ollama("<b>Ollama</b><br/>local models")
    ingest("<b>Ingestion</b><br/>LlamaIndex")

    webui --> thoth --> gateway --> ollama
    thoth --> db
    slack -.-> thoth
    thoth -.-> agent
    thoth -.-> traces
    ingest --> db
    ingest --> gateway

    classDef built fill:#1f6feb,stroke:#1f6feb,color:#ffffff
    classDef planned fill:#8c959f22,stroke:#8c959f,stroke-dasharray:5 4
    class webui,thoth,gateway,ollama,db,ingest built
    class slack,agent,traces planned
    style compose fill:#8c959f11,stroke:#8c959f55
```

Solid blue boxes are built. Dashed boxes and arrows are planned. Ollama runs directly on the host, outside Docker, so it can use the GPU. Ingestion is a command you run when the docs change.

[How thoth works, step by step](docs/flows.md) has sequence diagrams for loading docs and asking a question.

## Quickstart

**Setting up a bot for your own team?** Follow [Set up thoth for your team](docs/new-team.md). The steps below are for trying thoth with the sample docs, or working on it.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and, optionally, Docker.

```bash
make install   # create .venv and install pinned deps from uv.lock
make run       # API with auto-reload on http://localhost:8000
curl localhost:8000/healthz
```

Other targets: `make test`, `make lint`, `make fmt`, `make docker-build`, `make docker-run`. Run `make` to list them.

Configuration comes from `THOTH_*` environment variables, or a local `.env` file. See [.env.example](.env.example).

### Model gateway

thoth reaches models through a [LiteLLM Proxy](https://docs.litellm.ai/docs/simple_proxy) container, which forwards to [Ollama](https://ollama.com/) running on your host. You need Ollama installed and running, plus Docker.

```bash
make models          # pull the chat and embedding models into Ollama
make up              # start LiteLLM (:4000), thoth (:8000), Postgres (:5432), and Open WebUI (:3000)
make gateway-check   # one chat and one embedding request through the gateway
make down
```

Model aliases (`chat-default`, `embed-default`) are defined in [litellm/config.yaml](litellm/config.yaml). Change the backing model there, then run `make down && make up`, because `make up` alone doesn't notice changes inside that file.

### Database

Postgres with [pgvector](https://github.com/pgvector/pgvector) holds the team's docs as searchable chunks. `make psql` opens a SQL prompt. If something else on your machine already uses port 5432, set `POSTGRES_PORT` in `.env`, and change the port in `THOTH_DATABASE_URL` to match.

### Loading docs

With the stack up:

```bash
make ingest                                  # the Platform Engineering sample docs
uv run thoth ingest path/to/docs             # your own folder of Markdown pages
uv run thoth ingest path/to/docs --rebuild   # process every page again
```

The database ends up matching the folder: new and changed pages are processed, and pages that are gone from the folder are removed. So always pass the whole docs folder, not part of it. Use `--rebuild` after changing the embedding model or how pages are split, because neither changes the pages themselves.

To see the chunks, run `make psql` and then:

```sql
SELECT metadata_->>'path' AS page, text FROM data_chunks LIMIT 5;
```

### Checking search

`/debug/retrieve` shows which chunks thoth finds for a question, best match first, without a model writing an answer:

```bash
curl -G localhost:8000/debug/retrieve -d limit=3 --data-urlencode "q=How do I roll back a release?"
```

You can also open [localhost:8000/debug/retrieve?q=roll back a release](http://localhost:8000/debug/retrieve?q=roll%20back%20a%20release) in a browser. A score closer to 1 is a better match. When an answer is wrong, look here first: if the right chunk isn't listed, the problem is the search or the docs, not the model.

### Scoring the answers

With the stack up and the docs loaded, see whether a change made the answers better or worse:

```bash
make eval                                    # the sample questions
make eval QUESTIONS=path/to/questions.toml   # your own
```

It asks each question three times, because answers vary, and prints a score for each:

- **found:** whether search returned every page the answer needs. If not, the problem is the search or the docs, not the model. It can't tell whether it was the right part of the page. To see what the model got, [check the search](#checking-search).
- **cited:** how many answers cited one of those pages.
- **facts:** how many answers had all the key facts, and nothing known to be wrong.

Then it prints every answer that failed, and why. The checks only look for certain words, so they miss an answer that is clumsy, or that adds something the docs don't say. They can also fail a good answer that puts things differently. Read a few yourself now and then. [The sample questions](examples/platform-engineering/questions.toml) explain the format.

### Chat

With the stack up and the [docs loaded](#loading-docs), open [http://localhost:3000](http://localhost:3000). There's no login, and the `thoth` model is already selected. Chats are kept in a Docker volume, so they survive `make down`. Open WebUI's settings live in [compose.yaml](compose.yaml): changes made in its settings screens are lost on restart.

thoth answers only from the loaded docs, and says so when they don't cover a question. Numbers like [1] show which page each fact came from, and thoth lists those pages under the answer. The model picks the numbers and can get them wrong, so check the page before running anything risky.

thoth treats every loaded page as true, and may answer from an outdated one even if the page says it's deprecated. Keep the folder clean: delete or update old pages, then run `thoth ingest` again.

### API

thoth speaks the OpenAI Chat Completions protocol, so any OpenAI client works with it. With the stack up:

```bash
curl localhost:8000/v1/models
curl -N localhost:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "thoth", "stream": true, "messages": [{"role": "user", "content": "Say hello in five words."}]}'
```

The reply streams in as it's generated. Leave out `stream` to get it all at once. The first request can pause while the model loads. If you hang up, the model stops generating. `make logs` shows the time to first chunk, total time, and tokens per second for each reply.

The model's thinking is off by default to keep replies fast. Add `"reasoning_effort": "medium"` to a request to turn it on. There's no authentication yet, so Compose only opens the ports to your own machine.

Standard options such as `temperature`, `tools`, and `reasoning_effort` are passed on to the model. The full list is `FORWARDED` in [src/thoth/chat.py](src/thoth/chat.py). Other fields are ignored, and `THOTH_LOG_LEVEL=debug` logs their names.

## Planned stack

| Layer | Tool |
|---|---|
| API | Python, [FastAPI](https://fastapi.tiangolo.com/) (OpenAI-compatible, streaming over SSE) |
| Models | [Ollama](https://ollama.com/) (local chat and embedding models) |
| Model gateway | [LiteLLM Proxy](https://docs.litellm.ai/) |
| Ingestion and retrieval | [LlamaIndex](https://developers.llamaindex.ai/) |
| Agent orchestration | [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview), with tools over [MCP](https://modelcontextprotocol.io/) |
| Vector store | Postgres + [pgvector](https://github.com/pgvector/pgvector) |
| Chat UI | [Open WebUI](https://docs.openwebui.com/) |
| Tracing | [Phoenix](https://github.com/Arize-ai/phoenix) |
| Evals | `make eval`, our own script |
| Runtime | Docker Compose, then local Kubernetes |

## Roadmap

0. Plan ✅
1. Core chat service with streaming ✅
2. Basic RAG with citations ✅
3. Configurable for any team ✅
4. Scoring answers with one command ✅
5. Tracing (Phoenix) and agentic workflows (LangGraph, MCP tools, human-in-the-loop)
6. Retrieval quality and hardening (hybrid search, reranking, guardrails)
7. Local Kubernetes deployment

## License

[MIT](LICENSE)
