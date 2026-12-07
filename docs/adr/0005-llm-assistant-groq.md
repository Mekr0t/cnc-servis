# ADR 0005 — Read-only AI assistant on Groq

- **Status:** accepted
- **Date:** 2026-12-07
- **Decider:** Samuel Šarkan (architect)

## Context

Dispatchers want to ask the system in plain words ("which machine is most at risk?", "why is this P1?") and get an answer grounded in the live data, in English or Slovak. The assistant must never change anything and must not invent numbers. The fleet is small (6 machines, a few dozen open recommendations), the team has 3 weeks and no budget for a paid LLM.

## Decision

1. **Provider:** Groq through its OpenAI-compatible `chat/completions` API (default model `openai/gpt-oss-120b`, free tier), called with `httpx`, no new dependency. Base URL, model and timeout are settings.
2. **Context injection instead of tool calling:** per question the backend builds one JSON snapshot of the system from the existing services and puts it into the system prompt; one LLM call, no tool loop, no RAG, no vector store. The snapshot is a pure function (`build_context`), so it is unit tested without a DB or an LLM.
3. **Read-only by construction:** the LLM has no tools and the endpoint writes nothing; conversations are not stored (the client sends the history).
4. **The code decides what the LLM must not:** unit conversions (°C and % are put into the snapshot) and the model baseline (the dummy accuracy always sits next to the accuracy). The answer language is decided by the system prompt only (Slovak if the last user message is Slovak, otherwise English, never another language, page names kept in English); an earlier heuristic in code (`language.py`) was removed because the prompt rule worked on the project's data and removes a second source of truth and the `language` field from the contract.
5. **The key lives only on the backend** (`GROQ_API_KEY`, Container Apps secret on Azure); without it the endpoint answers 503 and the rest of the system is unaffected.
6. **Model choice:** `openai/gpt-oss-120b`. It was compared with `qwen/qwen3.8-27b` in live calls on the demo data on 2026-12-07: gpt-oss answered faster (0.4-1.0 s against 1.0-1.9 s), kept the English page names in Slovak answers, and correctly refused an unknown machine and a request to change data. The previous default `llama-3.3-70b-versatile` is not offered on the account. gpt-oss is a reasoning model, so `reasoning_effort` is sent (`low` by default, setting `ASSISTANT_REASONING_EFFORT`) and `max_tokens` is 500; an empty answer is reported as 502.

## Alternatives considered

- *Tool calling (the LLM queries the API)*: more flexible, but several round trips, more failure modes and a bigger attack surface; with 6 machines the whole state fits in the prompt.
- *RAG over documentation*: the questions are about live data, not documents.
- *A local model (Ollama)*: no data leaves the machine, but it needs a GPU or is slow and complicates the Azure deployment.
- *Azure OpenAI or another paid API*: better SLA, but costs credit the team needs for the database.

## Consequences

- The snapshot (synthetic data from the simulator) is sent to a third party. This is acceptable only because the data is synthetic; real customer data would need another provider or a local model.
- Answers can still be wrong: the prompt forbids inventing numbers but cannot prove it. The UI shows the `sources` list.
- The free tier allows 8,000 tokens per minute, so the snapshot is kept compact: repeated records are tables of columns + rows, values the rationale already states are left out, and the demo system prompt shrank from 5,614 to 3,473 characters (SPEC §8.2). Still only a few questions fit into a minute; the rate limit (429) is passed on with a friendly message. The external API is also a dependency that can fail (502).
- The snapshot size grows with the fleet; the limits in `context.py` (30 recommendations, 20 open work orders) keep it bounded, and tool calling would be the next step for a bigger fleet.
