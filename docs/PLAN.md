# thoth: project plan

> **This is the durable plan.** It's the source of truth across work sessions: what we're building, why it's shaped this way, what's done, and what's next. Update the [Status](#status) and [Decision log](#decision-log) sections in every PR that moves a phase forward.

## Goal

Build **thoth**, a configurable, agentic support bot that becomes an expert in any team's domain through RAG. Each team runs **its own instance**: the same image with that team's docs, system prompt, tools, and escalation rules, and its own database. The first test case is Platform Engineering.

This is also a **learning project**. The point is to understand the architecture and the open source tooling that's common in industry, so each step lands as a small, reviewable PR with a walkthrough and reading links.

### Working agreements

- Every change is a small PR. Nothing goes directly to `main`.
- Branches get descriptive names with a type prefix, matching the PR's scope: `feat/fastapi-skeleton`, `feat/sse-streaming`, `docs/project-plan`, `fix/stream-cancellation`, `chore/ci`. Prefixes are `feat/`, `fix/`, `docs/`, `chore/`, `refactor/`, and `test/`.
- Each PR description includes a walkthrough of the architecture and tooling choices, plus links to docs worth reading.
- The README is updated whenever a PR changes how you run or use thoth.
- The architecture diagram in the README is updated in any PR that adds, removes, or finishes a component. Keep it to components, not details.
- The sequence diagrams in [flows.md](flows.md) are updated in any PR that changes a flow. Keep them to steps between components, not function names.
- This file is updated as phases progress.
- Claude writes the code and the maintainer reviews. The focus is architecture and tooling tradeoffs, not LLM basics.
- **Keep code simple.** Prefer the obvious approach and the fewest moving parts. No abstractions until there's a second real use for them.
- **Test what matters.** Strong functional, integration, and end-to-end tests that exercise real behavior (the API contract, streaming, retrieval, agent flows) beat a pile of small unit tests. Add a unit test only for logic that's tricky on its own. Don't bloat the codebase with tests.
- Keep personal details out of the repo, PRs, and commits. No names, and no specifics about anyone's machine or setup.
- Streaming gets real depth (see [Streaming thread](#the-streaming-thread)). Building chat UIs does not.
- **Nothing team-specific in thoth's code.** A team's docs, prompt, and settings live in its own folder (`examples/<team>/` for the samples), and real teams keep theirs outside this repo. Adding a team must never need a code change (see decision 14).
- **Streaming stays a thin layer at the edge.** RAG and agent code produce an answer without knowing how it's delivered, and every feature also works without streaming (see decision 12).

## Target architecture

The [diagram in the README](../README.md#architecture) shows the main components, and which ones are built so far. [flows.md](flows.md) shows what happens in what order. What they leave out:

- **Inside thoth:** settings and an optional instructions file set the name, tone, and search for a team (Phase 3). A LangGraph agent calls the team's MCP tool servers, and LlamaIndex handles retrieval from Postgres.
- **Several teams:** each has its own thoth and database. They can share LiteLLM, Ollama, and even one Open WebUI, where each instance shows up as its own model.
- **Protocol:** clients talk to thoth, and thoth talks to LiteLLM, over the OpenAI protocol. Replies stream over SSE.
- **Cross-cutting:** Phoenix (traces), fed by both thoth and LiteLLM, and offline evals.
- **Runtime:** Docker Compose, then local Kubernetes (kind/k3d + Helm) in Phase 7.

### Key design choices (and why)

| Choice | Why | Tradeoff to keep an eye on |
|---|---|---|
| **thoth speaks the OpenAI Chat Completions protocol** | Open WebUI, Slack bridges, eval tools, and SDKs all speak it, so the UI is free. Each instance shows up as a "model" with its own name, so one chat window can offer several teams' bots. | We bend agent output (steps, citations, tool calls) into a protocol designed for plain chat. Phase 5 deals with this directly. |
| **LiteLLM Proxy as a separate gateway**, not just the Python library | It's the industry pattern: one place for model aliases, retries and fallbacks, rate limits, virtual keys, cost tracking, and tracing callbacks. thoth only knows model *aliases* (`chat-default`, `embed-default`). | One more hop and one more container. We could embed `litellm` as a library instead. We'll compare the two in PR 1.2. |
| **Ollama for all models** | Local, free, private. It has an OpenAI-compatible API and serves embedding models too. | Small local models are weaker at tool calling and at acting as eval judges. Model choice is tracked in the decision log. |
| **LlamaIndex for ingestion and retrieval; LangGraph for orchestration** | Each is the strongest at its own job. LlamaIndex has the best loaders, chunkers, and retrievers. LangGraph gives explicit, checkpointed state machines. Retrieval becomes a *tool* the graph calls. | The two overlap (both have agents and both have RAG). We draw a hard line and explain it rather than mixing them. |
| **Postgres + pgvector** (one DB for vectors, metadata, full-text search, and agent checkpoints) | Fewer moving parts. LlamaIndex's `PGVectorStore` creates the table and supports hybrid search through built-in `tsvector`. Operationally boring is good. | At very large scale, a dedicated vector DB (Qdrant, Weaviate) is faster. A single team's docs are unlikely to get there. |
| **One instance per team** | The code stays simple, and separate databases keep teams' data apart. Each team can choose its own settings and upgrade when it likes. | Every team runs and upgrades its own copy, and no bot can answer across teams. Fine for a handful of teams, less so for hundreds. |
| **Team config in `.env`, plus a Markdown file for instructions** | One place to look, and nothing new to learn or parse. In Phase 7 both become a ConfigMap. | No runtime admin UI, and `.env` doesn't suit nested settings. Fine while there are only a few. |
| **Evals and tracing before agents** | Debugging an agent loop without traces is guesswork. Baseline scores (Phase 4) and Phoenix (5.0) go in *before* LangGraph, so we can measure whether "agentic" actually helps. | One more container to run, and traces hold full questions and answers, so they need the same care as the docs. |

### Model choices (initial, revisit in PR 1.2)

- **Chat / tool calling:** a ~7–8B instruct model with solid tool calling (e.g. `qwen3:8b` or `llama3.1:8b`). Bigger if the hardware allows.
- **Embeddings:** `nomic-embed-text` (768-dim, fast) to start. We'll compare against `bge-m3` or similar in Phase 6.
- **Reranker (Phase 6):** a local cross-encoder (e.g. `bge-reranker`), run in-process or as a small service.

> **Where Ollama runs (see decision 4):** Ollama runs **natively on the host**, and Compose services reach it at `host.docker.internal:11434`. This works on any OS and uses the GPU in cases where Docker can't (for example, Docker on macOS has no GPU access). On Linux with an NVIDIA GPU, running Ollama in Compose is an option. This decision follows us into Phase 7.

## The streaming thread

Streaming runs through the whole project instead of being a single task. Here's where each part gets covered:

| Where | What we look at |
|---|---|
| PR 1.4 | The full chain: Ollama's NDJSON stream → LiteLLM's SSE re-framing → thoth's SSE in OpenAI `chat.completion.chunk` format → Open WebUI. Async generators in FastAPI, `StreamingResponse` vs `sse-starlette`, `data: [DONE]`, keep-alives, **client-disconnect cancellation** (stopping generation upstream so tokens aren't wasted), backpressure, and measuring **time-to-first-token** vs total latency. |
| PR 2.4 | Streaming a RAG answer: retrieval is a blocking phase before the first token. What to send early (status events, sources first or last), and how to deliver citations in a protocol that has no slot for them. |
| PR 5.5 | Streaming an agent: LangGraph `stream_mode` (`messages`, `updates`, `custom`), interleaving tokens with step and tool events, how tool-call deltas are streamed and reassembled, and surfacing progress in Open WebUI. |
| PR 7.4 | Streaming through infrastructure: ingress and proxy buffering (`X-Accel-Buffering`, nginx `proxy_buffering`), idle timeouts, HTTP/1.1 vs HTTP/2, and why SSE breaks behind a misconfigured load balancer. |

## Phases and PRs

Each phase ends with something that works end to end. Each numbered item is one PR, sized to review in one sitting. Every PR lists its learning goals and the docs worth reading, and those carry into the PR description.

### Phase 0: Plan (this PR)

- **0.1 Durable plan, README, .gitignore.** This document.

### Phase 1: Core chat service

*Outcome:* chat with a local model through thoth in Open WebUI, with real token streaming.

- **1.1 Project skeleton.** `uv`-managed Python project, FastAPI app with `/healthz`, `pydantic-settings` config, `ruff`, `pytest`, Dockerfile, Makefile, and CI (lint and test on PRs).
  *Learn:* modern Python packaging with uv, settings management, and app factory layout.
  *Read:* [uv](https://docs.astral.sh/uv/), [FastAPI](https://fastapi.tiangolo.com/), [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- **1.2 Model gateway.** Docker Compose with LiteLLM Proxy in front of Ollama, model aliases in `litellm/config.yaml`, and `make models` to pull models. Compares the proxy and library approaches and settles host vs container Ollama.
  *Learn:* gateway pattern, aliasing, fallbacks, and how OpenAI-compatible APIs became the lingua franca.
  *Read:* [LiteLLM Proxy](https://docs.litellm.ai/docs/simple_proxy), [LiteLLM + Ollama](https://docs.litellm.ai/docs/providers/ollama), [Ollama docs](https://github.com/ollama/ollama/tree/main/docs), [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)
- **1.3 OpenAI-compatible chat endpoint (non-streaming).** `/v1/chat/completions` and `/v1/models` in thoth, forwarding to LiteLLM through the `openai` async client. Request and response schemas, plus error mapping.
  *Learn:* the Chat Completions contract and where thoth adds value on top of a pass-through.
  *Read:* [OpenAI Chat Completions API reference](https://platform.openai.com/docs/api-reference/chat)
- **1.4 Streaming, in depth.** SSE streaming end to end, cancellation on client disconnect, TTFT and tokens/sec logging, and tests that use a fake upstream stream. *(See [Streaming thread](#the-streaming-thread).)*
  *Read:* [SSE spec](https://html.spec.whatwg.org/multipage/server-sent-events.html), [FastAPI StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse), [sse-starlette](https://github.com/sysid/sse-starlette), [OpenAI streaming](https://platform.openai.com/docs/api-reference/chat-streaming)
- **1.5 Open WebUI.** Add it to Compose, pointed at thoth as an OpenAI connection (not directly at Ollama).
  *Learn:* how Open WebUI's connections, model list, and auth work, and what it does for us for free.
  *Read:* [Open WebUI docs](https://docs.openwebui.com/)

### Phase 2: Basic RAG

*Outcome:* the Platform Eng bot answers from its own docs, with citations.

- **2.1 Postgres + pgvector.** Add it to Compose. LlamaIndex's `PGVectorStore` creates its own table, so there are no migrations to manage. Compares exact search, HNSW, and IVFFlat on synthetic data to see when an index starts to pay off, and covers distance metrics.
  *Read:* [pgvector README](https://github.com/pgvector/pgvector)
- **2.2 Sample corpus: Platform Engineering.** Lives in `examples/platform-engineering/`. A fictional company's platform docs: runbooks, on-call guides, a deploy pipeline overview, Kubernetes conventions, and incident postmortems. They're written to include tricky cases (near-duplicate pages, outdated vs current versions, and answers that need two documents).
  *Learn:* why the test corpus shapes everything downstream.
- **2.3 Ingestion pipeline.** A `thoth ingest` command: load Markdown, split it by heading with LlamaIndex, embed through LiteLLM, and save to `PGVectorStore`. Running it again only processes pages that changed.
  *Learn:* chunking strategy tradeoffs, metadata design, and embedding dimension and cost.
  *Read:* [LlamaIndex ingestion pipeline](https://developers.llamaindex.ai/python/framework/module_guides/loading/ingestion_pipeline/), [Node parsers](https://developers.llamaindex.ai/python/framework/module_guides/loading/node_parsers/), [Postgres vector store](https://developers.llamaindex.ai/python/framework/integrations/vector_stores/postgres/)
- **2.4 Retrieval and grounded answers with citations.** Retrieve top-k, build a grounded prompt, stream the answer, and attach the sources. Also covers "I don't know" behavior when retrieval is weak.
  *Learn:* prompt assembly, context budgeting, and citation strategies.
- **2.5 Retrieval debug endpoint.** `/debug/retrieve` returns the chunks and scores for a query. Retrieval quality is the main lever, so we need to be able to see it.

### Phase 3: Make it configurable

*Outcome:* a new team can run its own bot on its own docs by changing settings, with no code changes.

One PR, with no second instance or second set of sample docs (see decision 21).

- **3.1 Team settings and a setup guide.** Four new settings, next to the existing ones in `.env`:
  - the bot's name, as shown in the chat window
  - an optional Markdown file with the team's instructions, such as tone and where to send urgent issues. It's added to thoth's own rules on using and citing sources, which stay fixed
  - the web address where the docs are published, which makes the sources clickable
  - how many chunks to search for

  A test changes all four and checks that they take effect. A short guide covers the steps: copy `.env.example`, point it at your docs, `make up`, ingest. It also says that an instance is for one machine only until there's a login (6.6).
  *Learn:* what belongs in config and what should stay in code, and how far prompt steering goes vs retrieval grounding.

### Phase 4: Score the answers

*Outcome:* one command shows whether a change made the answers better or worse, before we add agents.

One small PR, with no new containers and no model grading the answers (see decision 23).

- **4.1 `make eval`.** Asks the sample questions, three times each because answers vary, and checks each answer: did it cite the right page, does it have the key fact (such as "3 minutes"), and does it say so when the docs don't cover the question? The first scores become the baseline for Phases 5 and 6. These checks can't tell that an answer is clumsy or misleading, so read a few by hand now and then.
  *Learn:* what simple checks can and can't measure, and why one run isn't enough.
  *Read:* [Ragas metrics](https://docs.ragas.io/), for what model-graded evals would add

### Phase 5: Make it agentic

*Outcome:* the bot decides between searching, clarifying, calling team tools, and escalating to a human, and you can watch it think in the UI.

- **5.0 Tracing with Phoenix.** One more container in Compose (see decision 22). Open a page, click a question, and see each step: the search, the chunks it found, the prompt, the reply, and how long each took. Traces come from thoth and LiteLLM over OpenTelemetry. Phoenix has to stay on `127.0.0.1` like the rest of the stack, because traces hold full questions and answers.
  *Learn:* trace and span design for LLM apps, and what to capture vs redact.
  *Read:* [Phoenix](https://github.com/Arize-ai/phoenix), [LiteLLM ↔ Phoenix](https://docs.litellm.ai/docs/observability/phoenix_integration), [OpenTelemetry traces](https://opentelemetry.io/docs/concepts/signals/traces/)
- **5.1 Port to LangGraph, no behavior change.** The Phase 2–3 flow becomes an explicit graph (retrieve → generate) with a Postgres checkpointer. Scores from `make eval` must stay level.
  *Read:* [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview), [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- **5.2 Routing and clarification.** A router node chooses between answering directly, retrieving, or asking a clarifying question, and query rewriting runs before retrieval.
  *Learn:* conditional edges, state design, and loop limits.
- **5.3 Tools.** Tools against small mock services: service status lookup and ticket creation. Ticket creation uses a **human-in-the-loop interrupt** for approval.
  *Read:* [LangGraph interrupts / human-in-the-loop](https://docs.langchain.com/oss/python/langgraph/interrupts)
- **5.4 MCP.** Move the tools into MCP servers so teams can plug in their own. thoth acts as an MCP client, and each team's settings list its MCP servers.
  *Read:* [Model Context Protocol](https://modelcontextprotocol.io/), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [langchain-mcp-adapters](https://github.com/langchain-ai/langchain-mcp-adapters)
- **5.5 Streaming agent events.** Tokens plus step and tool events through the OpenAI-compatible stream, surfaced in Open WebUI. *(See [Streaming thread](#the-streaming-thread).)*
  *Read:* [LangGraph streaming](https://docs.langchain.com/oss/python/langgraph/streaming)
- **5.6 Escalation and agent evals.** Handoff rules from the team's instructions, plus evals for tool-selection accuracy and agent trajectories.

### Phase 6: Retrieval quality and production hardening

- **6.1 Hybrid search.** Postgres full-text (`tsvector`) plus vector search, fused with Reciprocal Rank Fusion. Measured against the Phase 4 baseline.
- **6.2 Reranking.** A local cross-encoder reranker over the top-N results, with a latency vs quality comparison.
- **6.3 Guardrails.** Input and output checks, PII redaction, and defenses against prompt injection *from retrieved documents* (an underrated RAG risk).
- **6.4 Feedback loop.** Open WebUI thumbs up/down flows into Phoenix and becomes candidate golden-set entries.
- **6.5 Slack adapter (optional).** A second front end, which shows the value of the OpenAI-compatible core.
- **6.6 Login.** Needed before an instance is shared beyond one machine: thoth, `/debug/retrieve`, and Open WebUI are all open to anyone who can reach them.
- **To consider: LlamaIndex's `IngestionPipeline`.** Worth another look if we want its ready-made steps, such as a model writing a summary or keywords for each chunk, or if ingestion gets slow enough to need its cache or parallel workers. Use it only for splitting and embedding, and keep our own change tracking and saving (see decision 18).

### Phase 7: Local Kubernetes

*Outcome:* the whole stack runs on a local cluster, deployed declaratively, with one Helm install per team.

- **7.1 Cluster choice.** kind vs k3d vs minikube, a local registry, and how pods reach Ollama (host vs in-cluster).
  *Read:* [kind](https://kind.sigs.k8s.io/), [k3d](https://k3d.io/)
- **7.2 Helm chart for thoth.** Deployment, Service, a ConfigMap for the team's settings, Secrets, and probes. Each team is one install of the chart.
  *Read:* [Helm docs](https://helm.sh/docs/)
- **7.3 Dependencies.** Postgres via CloudNativePG, plus the upstream Helm charts for LiteLLM, Open WebUI, and Phoenix.
  *Read:* [CloudNativePG](https://cloudnative-pg.io/documentation/current/)
- **7.4 Ingress, streaming, and ingestion jobs.** Ingress config that doesn't break SSE, and ingestion as a Kubernetes `Job` or `CronJob`.
- **7.5 GitOps (optional).** Argo CD syncing the cluster from this repo.

## Status

> Update this table in every PR. Status values: ⬜ not started · 🟡 in progress (PR open) · ✅ merged.

| PR | Title | Status | Link |
|---|---|---|---|
| 0.1 | Durable plan, README, .gitignore | ✅ | [#1](https://github.com/kareemshahin/thoth/pull/1) |
| 1.1 | Project skeleton | ✅ | [#2](https://github.com/kareemshahin/thoth/pull/2) |
| 1.2 | Model gateway (LiteLLM + Ollama) | ✅ | [#3](https://github.com/kareemshahin/thoth/pull/3) |
| 1.3 | OpenAI-compatible chat endpoint | ✅ | [#4](https://github.com/kareemshahin/thoth/pull/4) |
| 1.4 | Streaming, in depth | ✅ | [#5](https://github.com/kareemshahin/thoth/pull/5) |
| 1.5 | Open WebUI | ✅ | [#6](https://github.com/kareemshahin/thoth/pull/6) |
| 2.1 | Postgres + pgvector | ✅ | [#9](https://github.com/kareemshahin/thoth/pull/9) |
| 2.2 | Sample corpus: Platform Engineering | ✅ | [#10](https://github.com/kareemshahin/thoth/pull/10) |
| 2.3 | Ingestion pipeline | ✅ | [#11](https://github.com/kareemshahin/thoth/pull/11) |
| 2.5 | Retrieval debug endpoint (built before 2.4) | ✅ | [#12](https://github.com/kareemshahin/thoth/pull/12) |
| 2.4 | Grounded answers with citations | ✅ | [#13](https://github.com/kareemshahin/thoth/pull/13) |
| – | Sequence diagrams, and a shorter Phase 3 | ✅ | [#14](https://github.com/kareemshahin/thoth/pull/14) |
| 3.1 | Team settings and a setup guide | ✅ | [#15](https://github.com/kareemshahin/thoth/pull/15) |
| 4.1 | Score the answers with `make eval` | 🟡 | (this PR) |
| 5.x–7.x | See phases above | ⬜ | |

**Current focus:** Phase 3 is done. Phase 4 (score the answers) is done after PR 4.1.
**Next up:** PR 5.0 (tracing with Phoenix).

## Decision log

Short entries, newest last. Record what we chose, what we didn't, and why.

| # | Date | Decision | Alternatives considered | Rationale |
|---|---|---|---|---|
| 1 | 2026-12-19 | Python, FastAPI, Ollama, LiteLLM, LlamaIndex, LangGraph, pgvector, Open WebUI, Langfuse, Ragas, Docker Compose | TypeScript; hosted LLM APIs; a dedicated vector DB | Deepest Python ecosystem; local and free; fewest moving parts |
| 2 | 2026-12-19 | thoth exposes an OpenAI-compatible API; team profiles appear as models | Custom API plus a custom UI | Free UI (Open WebUI), and tenancy maps to model selection |
| 3 | 2026-12-19 | Observability and evals (Phase 4) come before agents (Phase 5) | Evals at the end | Measure whether the agent actually improves on plain RAG |
| 4 | 2026-12-19 | Ollama runs natively on the host; containers reach it at `host.docker.internal:11434` | Ollama in Docker | Works on any OS and keeps GPU acceleration where Docker has none |
| 5 | 2026-12-19 | uv for packaging (`src/` layout, committed `uv.lock`), FastAPI app factory run with `uvicorn --factory`, settings from `THOTH_*` env vars | Poetry; pip-tools; a module-level `app` | One fast tool for Python, venv, deps, and lockfile; the factory lets tests build an app with their own settings and keeps import free of side effects |
| 6 | 2026-12-19 | LiteLLM runs as a separate **proxy** container; thoth will call it with the plain `openai` client and only knows aliases (`chat-default`, `embed-default`) | The `litellm` Python library inside thoth | Model routing, retries, keys, and tracing callbacks live in one place that any service (thoth, evals, ingestion) can share; the proxy's image and dependency tree stay out of thoth. Costs one extra hop (local, negligible next to inference) and one container |
| 7 | 2026-12-19 | Initial models: `qwen3:8b` for chat and tool calling, `nomic-embed-text` for embeddings | `llama3.1:8b`, `qwen3.5:9b`; `bge-m3` | Solid native tool calling at a size that runs on ordinary laptops; nomic is small and fast. Swapping is a one-line change in `litellm/config.yaml` |
| 8 | 2026-12-28 | thoth exposes its own model name (`thoth`) and validates only the request fields it reads. A short list of standard options is forwarded; other fields are ignored | Exposing gateway aliases; modelling the full OpenAI request schema; forwarding everything | Clients don't depend on gateway names, and Phase 3 can swap in one model per team. LiteLLM reads its own controls (`fallbacks`, `num_retries`) from the request body, so forwarding everything would hand callers those controls under thoth's key |
| 9 | 2026-12-28 | No gateway retries or cooldowns while there is one local backend | LiteLLM's retries (2) and default cooldown | A retry repeats slow work the caller may have given up on, and a cooldown fails everyone's requests after one error. Revisit with a second backend |
| 10 | 2026-12-28 | Stream with Starlette's plain `StreamingResponse` | `sse-starlette`; FastAPI's own `fastapi.sse` | The format is a few lines, and we need control over closing the gateway stream and over errors before the first chunk. Revisit for keep-alive pings when a proxy sits in front (Phase 7) |
| 11 | 2026-12-28 | Thinking is off by default (`reasoning_effort: none` on `chat-default`) | qwen3's default (on) | Clearly faster in testing, and a streamed answer would otherwise start with a long pause. Requests can turn it on. Revisit for agents (Phase 5) |
| 12 | 2026-12-28 | Support streaming, but only as a thin layer at the API edge | No streaming; streaming built into the RAG and agent code | Open WebUI streams by default and local models are slow, so it's worth having. Clients like a Slack bot may not use it, so it must be easy to ignore or remove. How much live agent progress to stream is decided in Phase 5 |
| 13 | 2026-12-28 | Open WebUI is only a chat window: no login, its built-in tools and most background model calls are off, and its settings come from `compose.yaml` | Its defaults; the full image instead of `-slim` | By default it sent 32 tool definitions (about 43 KB) with a one-line message, which is slow on a local model and competes with thoth's own tools in Phase 5. RAG and tools belong in thoth, so the bundled models in the full image aren't needed. Revisit login when team access matters (Phase 3) |
| 14 | 2026-12-30 | One thoth instance per team, each with its own config and database. Replaces the team profiles in decision 2 | One service for many teams, with a `team_id` on every chunk | Simpler code, and separate databases keep teams' data apart without filtering every query. It also suits Kubernetes: one Helm install per team. We give up answers across teams, cheap scaling to hundreds of teams, and learning tenant isolation in a shared database |
| 15 | 2026-12-30 | Store chunks with LlamaIndex's `PGVectorStore` | Our own tables and SQL, with Alembic migrations | Less code, with search, metadata filters, and hybrid search included. Our own tables mainly helped keep teams apart, which decision 14 makes unnecessary. Easy to reverse, because the table can be rebuilt from the docs |
| 16 | 2026-12-30 | No vector index: compare every chunk (exact search) with cosine distance | HNSW; IVFFlat | One team's docs are likely hundreds to a few thousand chunks. At 5,000, exact search took about 5 ms and never misses a match, while the model takes seconds. Beyond roughly 50,000 (about 110 ms), use HNSW, which found 98% of the best matches in about 1 ms. Measured on made-up data; the full results and script are in the [PR 2.1 description](https://github.com/kareemshahin/thoth/pull/9) |
| 17 | 2026-12-30 | Split pages by heading, and start every chunk with its page's introduction | Fixed-size chunks; an LLM-written summary per chunk | Each chunk is one complete section, and the introduction keeps the title, date, and warnings such as "Deprecated" with it. Costs some repeated text |
| 18 | 2026-12-30 | Store each page's hash on its chunks, and save new chunks before deleting old ones | LlamaIndex's `IngestionPipeline` with a document store | The pipeline deletes a changed page's chunks before embedding the new ones, and keeps its hashes in a separate table. In a test, a failed run followed by undoing the edit left a page missing for good, with no error. This way the two can't disagree, and there's one less table and dependency. `--rebuild` fills a new table and swaps it in, for the same reason |
| 19 | 2026-12-30 | The model cites sources by number in its answer, and thoth lists the cited pages underneath as plain text | A list of every page found; Open WebUI's own source display | You can see which page backs each fact, it works in every client, and page names can't be made up. A small model may still cite the wrong number. Open WebUI's display could be added on top |
| 20 | 2026-12-30 | Give the model the 10 closest chunks, and let it decide when the docs don't cover a question | 5 chunks; a minimum score | In a test with `nomic-embed-text`, 5 chunks missed a page that one of the 12 sample questions needs. A minimum score can't work: a question with no answer in the docs scored 0.678, higher than one with an answer (0.615) |
| 21 | 2026-12-30 | Make Phase 3 one PR: a few settings in `.env`, a Markdown file for instructions, and a guide | A YAML config file; a second sample team running next to the first | Everything else is already set in `.env`, so a second config file would mean two places to look. The second team would mostly have tested things a normal test can. The cost: Platform Engineering assumptions we've missed won't show up until a real team uses it |
| 22 | 2026-12-30 | Phoenix for tracing, instead of Langfuse (decision 1). No prompt management step | Langfuse, which needs seven containers, including ClickHouse, Redis, and file storage | Phoenix is one container and can keep its data in a single file. It's built on OpenTelemetry, so changing tools later is easier. Its Elastic License allows running it yourself, but not selling it as a hosted service. The instructions file already covers changing the prompt |
| 23 | 2026-12-30 | Shrink Phase 4 to `make eval` with simple checks, and move tracing to the start of Phase 5 | Skipping Phase 4; tracing first (decision 3); Ragas, where a model grades the answers | Phases 5 and 6 need scores to show whether they help. Tracing adds little while every question follows the same steps, which `/debug/retrieve` and the logs already show. A small local model may not be a reliable grader |
| 24 | 2027-01-01 | Keep `src/thoth` flat. Start the agent as one `agent.py`, and make an `agent/` folder once it needs a third file | Folders by area now, such as `search/` for `ingest`, `retrieval`, and `store` | It's 12 small files with no tangled imports, and moving them later is cheap. The agent is the only part likely to gain several files |

## Open questions

None right now.

## Session handoff notes

Notes for whoever (human or Claude) picks this up next. Keep them short and current.

- Repo started with only a LICENSE and GitHub's Python `.gitignore`. PR 0.1 adds this plan, a README, and project-specific ignores.
- PR 1.1 adds the runnable skeleton: `make install`, `make run`, `make test`, `make lint`, `make docker-build`. CI runs only the lockfile check, lint, and tests; check the Docker image and the Compose stack locally. Broader CI checks are deferred.
- PR 1.2 adds `compose.yaml` (LiteLLM gateway + thoth) and `litellm/config.yaml`. `make models` pulls models into the host's Ollama, `make up` starts the stack, and `make gateway-check` sends a real chat and embedding request through the gateway.
- PR 1.3 adds `/v1/models` and non-streaming `/v1/chat/completions` (`src/thoth/chat.py`), with OpenAI-shaped errors (`src/thoth/errors.py`). Tests fake only the gateway's HTTP responses. There's no authentication on thoth yet, so Compose binds its ports to `127.0.0.1`.
- PR 1.4 adds streaming (`src/thoth/streaming.py`). Hanging up cancels the model through every hop, before or after the first chunk. Before the first chunk, that depends on `cancel_on_disconnect` in `litellm/config.yaml`; CI can't check it, so re-test hang-ups by hand when upgrading LiteLLM. Errors before the first chunk get a real status; later ones arrive as an event with no `[DONE]`. `THOTH_GATEWAY_TIMEOUT` limits silence, not total time.
- PR 1.5 adds Open WebUI on `localhost:3000`, talking only to thoth. Login can only be turned off on a fresh install, so turning it on and off again later means deleting the `open-webui` volume, and the chats in it. When upgrading the image, check that the settings in `compose.yaml` still work, especially `builtin_tools`.
- PR 2.1 adds Postgres 18 with pgvector 1.0 to `compose.yaml`. Nothing uses it yet. `PGVectorStore` 0.10.0 was checked against it: search, hybrid search, deletes, and an HNSW index all work. Advice written for older pgvector versions may not apply: 1.0 changed the IVFFlat `probes` default from 1 to `sqrt(lists)`.
- PR 2.2 adds 21 made-up pages in `examples/platform-engineering/docs/`. Its README lists the deliberate traps and the test questions (14 since PR 2.4) with the pages that answer them. Use those to check PRs 2.3 to 2.5, and as the start of the golden dataset in PR 4.1. Dates and "deprecated" notes are plain text at the top of a page, so ingestion has to carry them into every chunk.
- PR 2.3 adds `thoth ingest` (`src/thoth/ingest.py`). Its database tests skip themselves when Postgres isn't running, and CI has no Postgres, so run `make up` and then `make test` before pushing. `nomic-embed-text` expects a prefix on every text: documents get `search_document: ` and questions get `search_query: `. Known limits, left until they matter: two runs at once can save duplicates (fix before scheduling ingestion in PR 7.4), sections over 1,024 tokens can be cut inside a table or code block, hidden folders are loaded, symlinked ones are skipped, and unusual code fences (```` ```like this``` ```` or `~~~`) can confuse the splitter. The chunk table has no text search column yet; adding one in Phase 6 means running `--rebuild`.
- PR 2.5 came before 2.4, so search could be checked before a model writes answers from it. It adds `Retriever` (`src/thoth/retrieval.py`), which PR 2.4 should use too, and `/debug/retrieve`. The endpoint has no login, like the rest of thoth, so it needs one or should be turned off before thoth is opened beyond one machine.
- PR 2.4 answers from the docs (`src/thoth/answers.py`). Each request searches with the last two user messages, so follow-ups like "how long does it take?" work. Query rewriting in PR 5.2 is the fuller fix. `num_ctx` in `litellm/config.yaml` has to fit 10 chunks plus the conversation; Ollama cuts longer prompts without an error. Known gap: "permission denied on a rollback" doesn't find `access/requesting-access` even in the top 20, though the rollback page links to it. Try it again with hybrid search in PR 6.1.
- First results with `qwen3:8b` on the 14 sample questions, judged by hand: 12 right, 1 incomplete ("permission denied"), 1 wrong (below). Answers vary between runs, so treat this as a rough starting point for Phase 4. The model also copies relative links from the docs, which don't work in the chat window. `THOTH_DOCS_URL` (PR 3.1) makes the sources clickable, but doesn't change links inside an answer.
- PR 4.1 adds `make eval` (`src/thoth/evaluate.py`), which scores answers through the running API. Checked against 46 real answers from PR 2.4, it agrees with every score given by hand. It needs the real model, so it isn't part of CI.
- **Baseline from `make eval` (2027-01-01, `qwen3:8b`, 10 chunks, 17 questions, 3 runs): 40 of 51 answers right.** It was run with a one-line team instructions file: "If the docs don't cover a question, suggest asking in #platform-help." Compare later changes with this, one question at a time. The total can move by about 4 between runs of the same setup. What failed:
  - "Permission denied" on a rollback, 0/3. Search doesn't find `access/requesting-access.md`, so the answer doesn't say how to get emergency access. Hybrid search (6.1) may fix it.
  - "Can I ship a fix on Saturday?" 0/3. The rule is in the "Exceptions" section of the freeze page, which was 11th when the model gets 10. It then guesses, and often says no. *Found* says yes, because it checks pages and not sections.
  - "How do I roll back checkout?" 0/3, only for missing citations. The steps are right, but the model copies most of the page and leaves out the [1]. It cited the shorter, older page every time.
  - "Why do we wait 7 days?" and the VPN question, 2/3 each.
- Before the deploy pages were rewritten, the baseline was 36 of 42. The Saturday check was looser then.
- The sample deploy pages were rewritten around GitOps on 2027-01-01: promotions and rollbacks are pull requests in a `deploy-config` repository, and Argo CD applies them. The first version had longer introductions on two pages, and search stopped finding the migrations page for the "7 days" question. Shortening them brought it back.
- "Who approves a production deploy?" used to be answered from a deprecated Jenkins page, 0/3. The current page never said who approves. Once it did, the answer was right 3/3, with the Jenkins page still loaded. So check for gaps in the docs before blaming the model. The Jenkins page has been deleted since. Hiding deprecated pages in code was tried in PR 2.4 and dropped, because it also hid current pages and set rules for how teams write. Keeping docs current is the team's job.
- The plan changed after PR 1.5: from one service for many teams to one instance per team (decision 14). Older decisions still mention team profiles and one model per team.
- Commit messages and PR descriptions carry no session or thread links.
