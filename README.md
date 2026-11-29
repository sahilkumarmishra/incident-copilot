# Incident Copilot

A RAG-based assistant that finds **why** a small microservices app broke.

When an alert fires, Incident Copilot collects the logs and metrics around that moment,
looks up runbooks and similar past incidents, and reports:
- which service is the real cause,
- what went wrong,
- the log lines that prove it,
- how to fix it.

> Status: Phase 0 (setup). No code yet.

## Folder layout

| Folder | What goes there |
|---|---|
| `app/` | The mini food-ordering app: gateway, orders, payments, delivery + Postgres |
| `loadgen/` | Fake users placing orders, to keep normal traffic going |
| `chaos/` | Scripts that break the app on purpose, plus the answer-key labels |
| `collector/` | Pulls logs and stats, groups similar log lines into templates |
| `knowledge/` | Runbooks, service dependency map, past incident write-ups |
| `copilot/` | Retriever and LLM diagnosis code |
| `eval/` | Runs many incidents and scores the diagnoses |
| `dashboard/` | Streamlit demo page |

## Setup

1. Install Docker Desktop (Apple Silicon), memory limit ~4 GB.
2. `cp .env.example .env` and add your Groq API key to `.env`.
