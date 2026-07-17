# 🔬 ResearchPilot AI — Autonomous Research Advisor

> An AI agent that wakes up every morning, decides what research matters to you today, reads the literature, and delivers a personalized briefing to your inbox — completely on its own.

Built for the **AWS Builder Center Weekend Agent Challenge**. 100% serverless, 100% AWS-native, effectively $0/month.

## What makes it an _agent_?

ResearchPilot AI is not a chatbot and not a summarizer pipeline. Every run it:

| Behaviour             | How                                                                                                                           |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| **Plans**             | Amazon Bedrock (Nova Micro) picks today's focus topic based on your interests _and its own memory_ of what it already covered |
| **Acts**              | Searches arXiv and PubMed with the keywords it chose                                                                          |
| **Remembers**         | DynamoDB memory — never recommends the same paper twice, rotates topics across days                                           |
| **Reasons**           | Bedrock analyses each paper: plain-English summary, why it matters, key findings, difficulty, audience, reading time          |
| **Recommends**        | Deterministic ranking engine selects the top papers; the Reasoner suggests tomorrow's learning topic                          |
| **Reports**           | Responsive HTML briefing delivered via Amazon SES                                                                             |
| **Runs autonomously** | EventBridge Scheduler triggers it every morning — zero user interaction                                                       |

## Architecture

```mermaid
flowchart LR
    EB[EventBridge<br/>Scheduler] --> L[Lambda]
    L --> B1[Bedrock<br/>Planner]
    B1 --> API[arXiv +<br/>PubMed]
    API --> R[Ranking<br/>Engine]
    R --> B2[Bedrock<br/>Reasoner]
    B2 --> H[HTML<br/>Reporter]
    H --> SES[Amazon<br/>SES]
    L <--> DB[(DynamoDB<br/>Memory)]
    L -.-> CW[CloudWatch]
```

Full details and design decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## AWS services

| Service                             | Role                                                                     |
| ----------------------------------- | ------------------------------------------------------------------------ |
| **AWS Lambda** (Python 3.12, arm64) | Executes the agent loop                                                  |
| **Amazon Bedrock — Nova Micro**     | Planner + Reasoner LLM                                                   |
| **Amazon EventBridge Scheduler**    | Daily autonomous trigger                                                 |
| **Amazon DynamoDB**                 | Agent memory (papers seen + run history, TTL-managed)                    |
| **Amazon SES**                      | Briefing delivery                                                        |
| **Amazon CloudWatch**               | Structured execution logs, 14-day retention                              |
| **AWS IAM**                         | Least-privilege role (single model ARN, single table, sender-locked SES) |

## Features

- 🧠 **Self-directing** — the Planner reads its own run history and avoids repeating topics
- 🔍 **Multi-source retrieval** — arXiv primary, PubMed secondary, provider failures isolated
- 📊 **Deterministic ranking** — transparent keyword + recency scoring, fully unit-tested
- 📬 **Polished briefing** — responsive HTML with difficulty badges, reading time, key findings, and a "next topic" recommendation
- 🛡️ **Graceful degradation** — LLM failures fall back to deterministic planning / abstract-based summaries; the briefing always ships
- 💾 **Write-after-send memory** — history is only persisted once SES confirms delivery
- 💰 **Free-Tier friendly** — ≈ $0/month (see cost table in the architecture doc)

## Repository layout

```
├── src/
│   ├── lambda_handler.py    # Orchestration only (composition root)
│   ├── config.py            # Env-var configuration, validated
│   ├── models.py            # Pydantic domain models
│   ├── planner.py           # Bedrock planner + deterministic fallback
│   ├── retriever.py         # arXiv + PubMed providers
│   ├── ranking.py           # Deterministic dedupe/score/select
│   ├── summarizer.py        # Bedrock reasoner (insights + next topic)
│   ├── reporter.py          # Responsive HTML + plain-text rendering
│   ├── email_service.py     # SES delivery
│   ├── memory.py            # DynamoDB persistence
│   ├── bedrock_client.py    # Shared Bedrock JSON transport
│   ├── prompts.py           # All LLM prompts in one place
│   └── utils.py             # Logging, retry/backoff, JSON extraction
├── tests/                   # Unit tests (no AWS or network required)
├── docs/                    # Architecture + deployment guides, diagram
├── template.yaml            # AWS SAM infrastructure as code
└── requirements.txt
```

## Quick start

```bash
# 1. Enable Bedrock Nova Micro model access + verify SES addresses (see docs/DEPLOYMENT.md)

# 2. Deploy
sam build
sam deploy --guided

# 3. Trigger a test run now
aws lambda invoke --function-name researchpilot-ai-agent --payload '{}' /tmp/out.json
```

Full walkthrough: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)

## Running tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -v
```

All tests run offline — AWS clients and HTTP calls are faked/mocked.

## Configuration

Everything is parameterised — no hardcoded secrets, emails, or regions:

| Env var                            | Purpose                            | Default                  |
| ---------------------------------- | ---------------------------------- | ------------------------ |
| `SENDER_EMAIL` / `RECIPIENT_EMAIL` | SES identities                     | _(required)_             |
| `USER_INTERESTS`                   | Comma-separated research interests | _(required)_             |
| `TABLE_NAME`                       | DynamoDB memory table              | _(set by SAM)_           |
| `BEDROCK_MODEL_ID`                 | Planner/Reasoner model             | `amazon.nova-micro-v1:0` |
| `MAX_PAPERS_IN_DIGEST`             | Papers per briefing                | `5`                      |
| `MAX_RESULTS_PER_SOURCE`           | Retrieval cap per API              | `25`                     |
| `RECENCY_WINDOW_DAYS`              | Recency bonus window               | `14`                     |
| `HISTORY_LOOKBACK_RUNS`            | Runs fed to the Planner            | `7`                      |

## Screenshots

> _Add a screenshot of the email briefing and the CloudWatch execution log here for the challenge submission._

## License

[MIT](LICENSE)
