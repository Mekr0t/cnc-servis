# ADR 0005 — Read-only AI assistant on Groq

- **Status:** accepted
- **Date:** 2026-12-07
- **Decider:** Samuel Šarkan (architect)

## Context

Dispatchers want to ask the system in plain words ("which machine is most at risk?", "why is this P1?") and get an answer grounded in the live data, in English or Slovak. The assistant must never change anything and must not invent numbers. The fleet is small (6 machines, a few dozen open recommendations), the team has 3 weeks and no budget for a paid LLM.

## Decision

1. **Provider:** Groq through its OpenAI-compatible `chat/completions` API (default model `llama-3.3-70b-versatile`, free tier), called with `httpx`, no new dependency. Base URL, model and timeout are settings.
2. **Context injection instead of tool calling:** per question the backend builds one JSON snapshot of the system from the existing services and puts it into the system prompt; one LLM call, no tool loop, no RAG, no vector store. The snapshot is a pure function (`build_context`), so it is unit tested without a DB or an LLM.
3. **Read-only by construction:** the LLM has no tools and the endpoint writes nothing; conversations are not stored (the client sends the history).
4. **The code decides what the LLM must not:** the answer language (English or Slovak only; a deterministic heuristic on the last user message that needs Slovak-specific letters or words, so other languages fall back to English, see SPEC §8.2), unit conversions (°C and % are put into the snapshot) and the model baseline (the dummy accuracy always sits next to the accuracy).
5. **The key lives only on the backend** (`GROQ_API_KEY`, Container Apps secret on Azure); without it the endpoint answers 503 and the rest of the system is unaffected.

## Alternatives considered

- *Tool calling (the LLM queries the API)*: more flexible, but several round trips, more failure modes and a bigger attack surface; with 6 machines the whole state fits in the prompt.
- *RAG over documentation*: the questions are about live data, not documents.
- *A local model (Ollama)*: no data leaves the machine, but it needs a GPU or is slow and complicates the Azure deployment.
- *Azure OpenAI or another paid API*: better SLA, but costs credit the team needs for the database.

## Consequences

- The snapshot (synthetic data from the simulator) is sent to a third party. This is acceptable only because the data is synthetic; real customer data would need another provider or a local model.
- Answers can still be wrong: the prompt forbids inventing numbers but cannot prove it. The UI shows the `sources` list.
- The free tier is rate limited (429 is passed on) and adds an external dependency and latency of a few seconds.
- The snapshot size grows with the fleet; the limits in `context.py` (30 recommendations, 20 open work orders) keep it bounded, and tool calling would be the next step for a bigger fleet.
