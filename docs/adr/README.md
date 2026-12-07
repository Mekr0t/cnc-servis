# Architecture decisions (ADR)

Short records of decisions that would otherwise have to be explained again. A new ADR = a new file `NNNN-short-name.md` following the template below, submitted via PR.

| # | Decision |
|---|---|
| [0001](0001-stack-and-architecture.md) | Stack and architecture (FastAPI + React + PostgreSQL, Docker Compose) |
| [0002](0002-dataset-ai4i-2020.md) | AI4I 2020 dataset |
| [0003](0003-hybrid-ml-and-rules.md) | Hybrid ML + domain rules, transparent cost model |
| [0004](0004-azure-deployment.md) | Azure deployment (Container Apps + PostgreSQL Flexible Server) |
| [0005](0005-llm-assistant-groq.md) | Read-only AI assistant on Groq (context injection, no tool calling) |

## Template

```markdown
# ADR NNNN — Title

- **Status:** proposed | accepted | superseded by ADR XXXX
- **Date:** YYYY-MM-DD
- **Decider:** name (role)

## Context
What we are solving and why now.

## Decision
What we decided to do.

## Alternatives considered
What else was considered and why not.

## Consequences
What follows from it (including the negatives).
```
