# Task-Delegation Agent — LLM Planning, Tool Use & Evaluation

An AI agent that takes a natural-language request — *"Schedule a call with Sarah tomorrow at 3pm and email her the agenda"* — and **decomposes it into actionable, dependency-ordered steps**, delegates each step to the right tool (calendar, contacts, email, to-dos, order lookup), executes the plan, and reports a full trace. Built around the workflow of human-in-the-loop executive-assistant platforms, where AI breaks down client requests into steps a person or system can act on.

```
"Schedule a call with Sarah tomorrow at 3pm and email her the agenda"
        │
        ▼  PLANNER (LLM or deterministic mock) → JSON plan
   1. contacts_lookup(name="Sarah Chen")
   2. calendar_create_event(date="tomorrow", time="3pm",
        attendees=["$step1.email"])          depends_on: [1]
   3. draft_email(to="$step1.email", ...)    depends_on: [1]
        │
        ▼  VALIDATOR — schema, unknown tools, unresolvable dependencies
        ▼  EXECUTOR  — resolves $stepN.field references, runs tools, traces results
```

## Evaluation

The eval harness scores every scenario on four axes (12 scenarios, including a no-tool distractor):

| Metric | Offline (mock planner) |
|---|---|
| Plan validity (schema + resolvable deps) | **100%** |
| Tool-selection precision | **100%** |
| Tool-selection recall | **100%** |
| Execution success | **100%** |

Two planner backends share one interface:

- **Live LLM** (`--live`): Groq `llama-3.3-70b` or Gemini `gemini-2.0-flash` (both free tier), prompted to emit the JSON plan format with strict rules (no invented tools, explicit `depends_on`).
- **Mock planner** (default): a deterministic rule-based test double, so the executor, validator, and eval harness run reproducibly in CI without an API key — live-model runs are then measured against the same harness with `python eval/run_eval.py --live`.

## Quickstart

```bash
pip install -r requirements.txt

# run the agent on a request (offline mock planner)
python -m src.agent "Add renew passport to my todo list for Friday"

# full evaluation
python eval/run_eval.py

# with a real LLM (set GROQ_API_KEY or GEMINI_API_KEY first)
python -m src.agent --live "Schedule a meeting with Omar on 2026-07-10 at 2pm"
python eval/run_eval.py --live
```

## Design decisions

- **Plan-then-execute over ReAct.** Emitting the whole plan first makes it validatable *before* any side effects run — bad plans are rejected at the schema/dependency check, not discovered halfway through execution.
- **Cross-step references (`$stepN.field`)** let the planner wire tool outputs into later steps (a looked-up email becomes an event attendee) without the executor trusting free text.
- **Tools are stubs by design.** Each has the signature a production integration would have (Google Calendar, Gmail, an order API); swapping one in changes no agent code. The project's substance is the planning, validation, and evaluation layer.
- **Deterministic backend for CI.** Agent behavior is tested the way software is tested: the harness runs on every change with zero token cost, and live-LLM quality is measured separately against the same metrics.

## Roadmap

- [ ] Clarifying-questions channel when the request is underspecified
- [ ] Retry-with-feedback loop: feed validator errors back to the LLM for one repair attempt
- [ ] Multi-turn memory so follow-ups ("actually make it 4pm") patch the existing plan
- [ ] n8n wrapper exposing the agent as a webhook (companion project: [rag-support-agent](https://github.com/Aittrah/rag-support-agent))
