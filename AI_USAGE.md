# AI-Assisted Development Disclosure

This repository demonstrates a production-ready support ticket triage system. This document discloses the development methodology used.

## Methodology: Human-in-the-Loop AI Engineering

This project was architected, directed, and verified by me, while implementation was accelerated using AI pair programming tools (**Claude Code**, **Claude 3.5 Sonnet**).

### 🛠 My Responsibilities (The Engineer)
*   **System Architecture**: Designed the end-to-end flow: ingestion → classification → extraction → KB search → confidence routing → human review.
*   **Data Modeling**: Defined Pydantic schemas for ticket input, classification output, entities, and KB suggestions with strict validation.
*   **Classification Logic**: Engineered the few-shot prompt, defined the label taxonomy (type, urgency, product_area), and set confidence thresholds based on cost/benefit analysis.
*   **Routing Rules**: Created the configurable routing map and fallback logic for ambiguous classifications.
*   **Evaluation Framework**: Built the labeled test set (200 tickets), wrote the evaluation script, and established accuracy benchmarks.
*   **Human-in-the-Loop Design**: Specified the review queue data model, correction capture, and feedback loop for continuous improvement.
*   **Production Hardening**: Structured logging, Prometheus metrics, Docker multi-stage build, Alembic migrations, health checks.

### 🤖 AI Agent Responsibilities (The Accelerator)
*   **Boilerplate & Scaffolding**: FastAPI project structure, SQLAlchemy models, Pydantic schemas, Docker/Compose files, Alembic setup.
*   **Service Implementations**: Initial drafts of classifier, entity extractor, KB search, router, and review queue services.
*   **Prompt Templates**: First-pass system prompts and few-shot examples, refined by me for consistency and edge cases.
*   **Test Fixtures**: Sample tickets, mock KB data, and test scaffolding.
*   **Frontend Boilerplate**: Streamlit review UI structure and API integration.
*   **Documentation Drafts**: API docs, deployment guide structure, evaluation methodology outline.

### Why This Matters for a Junior Role
This project demonstrates that I can:
1.  **Design systems**, not just write scripts — clear boundaries, contracts, and failure modes.
2.  **Use AI responsibly** — as a force multiplier for implementation, not a substitute for judgment.
3.  **Think about operations** — logging, metrics, deployments, evaluations from day one.
4.  **Communicate technically** — architecture diagrams, API docs, and honest AI disclosure.

---
*All code reviewed, tested, and validated by me prior to commit. I can explain, debug, and extend any component in this repository.*