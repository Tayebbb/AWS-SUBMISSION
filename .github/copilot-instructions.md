# ResearchPilot AI - GitHub Copilot Instructions

## Project Overview

ResearchPilot AI is an autonomous AI research advisor built for the AWS Builder Center Weekend Agent Challenge.

The agent runs automatically every morning using AWS EventBridge Scheduler.

The workflow:

EventBridge Scheduler
↓
AWS Lambda
↓
Planner (Amazon Bedrock Nova Micro)
↓
Retrieve papers from arXiv + PubMed
↓
Deduplicate
↓
Ranking Engine
↓
Reasoner (Amazon Bedrock Nova Micro)
↓
Generate HTML Report
↓
Amazon SES
↓
User Inbox
↓
Store History in DynamoDB

This project demonstrates an AI agent that proactively works in the background without user interaction.

---

## Primary Goal

The repository must remain production-quality while keeping the implementation simple enough to complete within a weekend.

Priorities:

1. Clean Architecture
2. Serverless
3. AWS-native
4. Maintainability
5. Minimal Cost
6. Readability

Never sacrifice architecture quality for shorter code.

---

# Technology Stack

Language

- Python 3.12

AWS

- Lambda
- EventBridge Scheduler
- Bedrock Nova Micro
- DynamoDB
- SES
- CloudWatch
- IAM

External APIs

- arXiv
- PubMed

Libraries

- boto3
- requests
- feedparser
- pydantic

---

# Architecture

The Lambda function should only orchestrate work.

Business logic belongs inside services.

Never place large logic inside lambda_handler.py.

Architecture:

lambda_handler

↓

Planner

↓

Retriever

↓

Memory

↓

Ranking

↓

Reasoner

↓

Reporter

↓

Email

---

# Coding Standards

Use

- type hints everywhere
- dataclasses or Pydantic models
- docstrings
- logging
- dependency injection where practical

Avoid

- global variables
- duplicated code
- long functions
- magic numbers
- print()

Use logging instead.

---

# Project Structure

src/

config.py

lambda_handler.py

planner.py

retriever.py

ranking.py

memory.py

summarizer.py

reporter.py

email.py

prompts.py

models.py

utils.py

tests/

docs/

.github/

---

# Lambda Rules

lambda_handler.py should only:

1. Initialize

2. Load config

3. Execute workflow

4. Catch exceptions

5. Log results

Nothing else.

---

# Planner

Planner is responsible for deciding today's search focus.

It receives

- previous recommendations
- user interests
- current date

Returns JSON

{
  "topic": "...",
  "keywords": [],
  "avoid_topics": []
}

Planner must use Amazon Bedrock.

---

# Retriever

Responsible only for collecting papers.

Supported providers

- arXiv
- PubMed

Retriever must never summarize.

---

# Ranking

Ranking should sort papers based on

- relevance
- recency
- duplicate detection
- user interests

Ranking must remain deterministic.

---

# Reasoner

Reasoner uses Amazon Bedrock.

Responsibilities

- summarize

- explain importance

- estimate difficulty

- estimate reading time

- recommend audience

- suggest next topic

Always return structured JSON.

---

# Reporter

Reporter generates responsive HTML.

Email should include

Today's Focus

Top Recommendation

Why it Matters

Other Papers

Next Learning Recommendation

Footer

---

# Memory

Use DynamoDB.

Never recommend the same paper twice.

Keep execution history.

---

# Logging

Every important step should be logged.

Example

Searching arXiv...

Searching PubMed...

Generating summaries...

Sending email...

Execution completed.

---

# Error Handling

Retry transient failures.

Log detailed exceptions.

Do not silently ignore errors.

---

# Security

Never hardcode

- credentials
- email
- secrets
- regions

Everything comes from environment variables.

IAM permissions must follow least privilege.

---

# Infrastructure

Infrastructure must use AWS SAM.

Resources

Lambda

EventBridge

DynamoDB

SES permissions

CloudWatch

IAM Role

---

# Documentation

Every module should have

- purpose
- inputs
- outputs

README should include

Overview

Architecture

Features

Deployment

AWS Services

Screenshots

License

---

# Testing

Write unit tests where appropriate.

Mock AWS services.

Keep modules independently testable.

---

# AI Expectations

When generating code

Always

- explain design briefly
- generate production-quality code
- avoid placeholders
- avoid unnecessary abstractions

If a better architecture exists, suggest it before generating code.

Optimize for readability and maintainability rather than cleverness.