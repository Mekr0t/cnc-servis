# ADR 0002 — AI4I 2020 dataset

- **Status:** accepted
- **Date:** 2026-12-01
- **Decider:** Roman Šafranko (AI expert), Martin Saxa (domain expert)

## Context

The assignment requires a dataset with at least 1 000 records. UCI AI4I 2020 is proposed. We considered the alternatives: Microsoft Azure Predictive Maintenance, CNC Mill Tool Wear (Univ. of Michigan) and milling tool wear (Leibniz Univ. Hannover).

## Decision

We use **AI4I 2020** (10 000 records, CC BY 4.0, modeled on a milling machine).

## Rationale

- The domain fits (CNC milling).
- The failure types (TWF, HDF, PWF, OSF) map directly to maintenance actions, so the prescriptive part has a natural foundation.
- The scope is manageable in 3 weeks.

## Consequences and limitations

- The data is synthetic and HDF/PWF/OSF are deterministic → high scores. We state this in the documentation and show the benefit of derived features.
- TWF and RNF cannot be predicted → ADR 0003.
- The dataset has no machine ID or time → we simulate the machine fleet with a generator (SPEC §6).
- Label inconsistencies are handled in cleaning (SPEC §4.1, `data/README.md`).
- The Azure PdM alternative remains a candidate for extension (time series, maintenance history).
