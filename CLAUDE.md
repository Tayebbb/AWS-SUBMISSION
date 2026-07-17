# ResearchPilot AI

## Project Mission

ResearchPilot AI is an autonomous research advisor.

It is NOT a chatbot.

It is NOT an interactive assistant.

It works completely on its own.

Every morning it wakes up automatically, discovers new research, reasons about relevance, remembers previous recommendations, and sends a personalized research briefing.

The project is built specifically for the AWS Builder Center Weekend Agent Challenge.

---

# Guiding Principles

The project should feel like a real AI agent.

It should:

✔ Plan

✔ Retrieve

✔ Remember

✔ Reason

✔ Recommend

✔ Report

rather than simply summarize information.

---

# Definition of Agent

The system should exhibit these behaviors:

1. Autonomy

Runs without user interaction.

2. Memory

Remembers previous recommendations.

3. Planning

Decides today's focus.

4. Reasoning

Determines importance.

5. Action

Produces an email.

6. Persistence

Stores history.

---

# AWS Services

EventBridge Scheduler

↓

Lambda

↓

Bedrock Nova Micro

↓

DynamoDB

↓

SES

↓

CloudWatch

---

# External APIs

Primary

arXiv

Secondary

PubMed

No paid APIs.

No OpenAI.

No Gemini.

Everything should remain deployable using AWS Free Tier credits.

---

# Software Design

Prefer

Small modules

Loose coupling

Dependency injection

Pure functions

Pydantic models

Typed code

Avoid

God classes

Massive utility files

Business logic inside Lambda

---

# Folder Philosophy

Every file should have one responsibility.

planner.py

Plans.

retriever.py

Retrieves.

ranking.py

Ranks.

memory.py

Stores.

reasoner.py

Reasons.

reporter.py

Formats.

email.py

Sends.

lambda_handler.py

Coordinates.

---

# Quality Standard

Write code that would be acceptable in a professional production repository.

Prefer readability over clever optimizations.

Every public function should include:

Purpose

Arguments

Returns

Exceptions

---

# Documentation Standard

Every feature should be documented.

Every AWS resource should have a purpose.

Architecture decisions should be explained.

README should be understandable by someone unfamiliar with AWS.

---

# Challenge Goal

Maximize the chance of producing an impressive AWS Builder Challenge submission.

The codebase should demonstrate

Serverless

Bedrock

Automation

AI

Cloud Architecture

Good Engineering

rather than simply satisfying the minimum requirements.

Always prefer production-quality implementations over shortcuts.