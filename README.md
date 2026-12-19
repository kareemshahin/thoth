# thoth

A configurable, agentic support bot that becomes an expert in any team's domain via RAG.

One engine serves many **team profiles**. Each profile (say, Platform Engineering or another team) brings its own knowledge base, system prompt, tools, and escalation rules. In the chat UI, each profile shows up as its own "model".

> Named after Thoth, the Egyptian god of knowledge and writing.

## Status

🚧 **Early days, nothing runnable yet.** The project is being built in small, reviewable PRs, phase by phase. See [docs/PLAN.md](docs/PLAN.md) for the full plan, current status, and decision log.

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
| Tracing | [Langfuse](https://langfuse.com/) |
| Evals | [Ragas](https://docs.ragas.io/) |
| Runtime | Docker Compose, then local Kubernetes |

## Roadmap

0. Plan ✅ (in review)
1. Core chat service with streaming
2. Basic RAG with citations
3. Multi-team profiles and tenant isolation
4. Observability and eval baseline
5. Agentic workflows (LangGraph, MCP tools, human-in-the-loop)
6. Retrieval quality and hardening (hybrid search, reranking, guardrails)
7. Local Kubernetes deployment

## License

[MIT](LICENSE)
