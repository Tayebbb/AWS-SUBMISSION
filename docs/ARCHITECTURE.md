# Architecture

## Overview

ResearchPilot AI is a fully serverless, event-driven agent. One Lambda function executes the entire agent loop each morning; every AWS service was chosen to stay inside the Free Tier.

## Diagram

![Architecture diagram](diagrams/architecture.png)

> `docs/diagrams/architecture.png` — export the diagram below (draw.io / Excalidraw) to this path.

```mermaid
flowchart TD
    EB[Amazon EventBridge Scheduler<br/>cron 07:00 UTC daily] -->|invoke| L[AWS Lambda<br/>lambda_handler.py]
    L --> DDB1[(DynamoDB<br/>load run history + seen papers)]
    DDB1 --> PL[Planner — Bedrock Nova Micro<br/>topic, keywords, avoid list]
    PL --> AX[arXiv API]
    PL --> PM[PubMed E-utilities]
    AX --> RK[Ranking Engine<br/>dedupe + relevance + recency]
    PM --> RK
    RK --> RS[Reasoner — Bedrock Nova Micro<br/>summaries, impact, difficulty,<br/>audience, reading time, next topic]
    RS --> RP[Reporter<br/>responsive HTML]
    RP --> SES[Amazon SES] --> INBOX[User inbox]
    SES --> DDB2[(DynamoDB<br/>persist papers + run record)]
    L -. logs .-> CW[CloudWatch Logs]
```

## Agent loop

| Step     | Module                                          | Behaviour                                                                                        |
| -------- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Remember | [src/memory.py](../src/memory.py)               | Loads recent run records and all previously recommended paper ids                                |
| Plan     | [src/planner.py](../src/planner.py)             | Bedrock chooses today's focus, avoiding recent topics; deterministic fallback if the model fails |
| Retrieve | [src/retriever.py](../src/retriever.py)         | arXiv (primary) + PubMed (secondary); provider failures are isolated                             |
| Rank     | [src/ranking.py](../src/ranking.py)             | Deterministic: history filter → cross-source dedupe → keyword/recency scoring → top-N            |
| Reason   | [src/summarizer.py](../src/summarizer.py)       | Bedrock produces structured JSON insights + next-topic suggestion                                |
| Report   | [src/reporter.py](../src/reporter.py)           | Inline-CSS responsive HTML + plain-text alternative                                              |
| Act      | [src/email_service.py](../src/email_service.py) | SES delivery with retries                                                                        |
| Persist  | [src/memory.py](../src/memory.py)               | Written **after** the email succeeds, so a failed send never poisons memory                      |

## Key decisions

### One Lambda, many modules

The workflow is strictly sequential with a single trigger, so Step Functions would add cost and complexity without value. Modularity lives in the code (one responsibility per file, constructor injection), not in the infrastructure.

### Deterministic ranking

Ranking uses transparent keyword/recency scoring instead of an LLM: reproducible, unit-testable, zero token cost, and immune to prompt drift. LLM calls are reserved for the two places they add real value — planning and reasoning.

### Single DynamoDB table

Two item shapes share one on-demand table:

| Key                | Purpose                                     | Notes                      |
| ------------------ | ------------------------------------------- | -------------------------- |
| `PAPER#<paper_id>` | Never recommend the same paper twice        | TTL `expires_at` = 90 days |
| `RUN#<iso-date>`   | Execution history fed back into the Planner | One item per day           |

At agent scale (≤ ~450 paper items live at any time thanks to TTL) a filtered `Scan` is well under 1 RCU-second per run, so no GSI is needed.

### Memory written last

DynamoDB writes happen only after SES confirms the send. If any earlier stage fails, the next run retries the same ground rather than "remembering" papers the user never received.

### Graceful degradation

- Planner LLM failure → deterministic interest rotation (briefing still ships).
- Reasoner LLM failure → abstract-based fallback insights (briefing still ships).
- One paper API down → the other still feeds the pipeline.
- Email failure → run fails loudly (visible in CloudWatch + Lambda error metrics), memory untouched.

### Least-privilege IAM

The function role can only: invoke the one configured Bedrock model, read/write the one memory table, and send SES email **from the configured sender address** (enforced via the `ses:FromAddress` condition).

## Cost model (monthly, daily runs)

| Service                | Usage                      | Cost                 |
| ---------------------- | -------------------------- | -------------------- |
| Lambda (arm64, 512 MB) | ~30 invocations × <60 s    | Free Tier            |
| EventBridge Scheduler  | 30 invocations             | Free Tier (14M free) |
| Bedrock Nova Micro     | ~60 calls, ~5k tokens each | ≈ $0.01–0.05         |
| DynamoDB on-demand     | a few hundred RRU/WRU      | Free Tier            |
| SES                    | 30 emails                  | Free Tier            |
| CloudWatch Logs        | 14-day retention           | Free Tier            |

**Effective total: ≈ $0.**
