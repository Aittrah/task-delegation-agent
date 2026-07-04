"""LLM backends for the planner.

Live backends (set one env var):
    GROQ_API_KEY    -> Groq, llama-3.3-70b-versatile (free tier)
    GEMINI_API_KEY  -> Google Gemini, gemini-2.0-flash (free tier)

MockPlanner is a deterministic, rule-based test double so the executor and
evaluation harness run reproducibly with no API key — the same pattern used
to CI-test agent frameworks without burning tokens on every commit.
"""

import json
import os
import re

import requests


class LiveLLM:
    """Calls whichever provider has a key set. Raises if none is configured."""

    def __init__(self) -> None:
        self.groq_key = os.environ.get("GROQ_API_KEY")
        self.gemini_key = os.environ.get("GEMINI_API_KEY")
        if not (self.groq_key or self.gemini_key):
            raise RuntimeError("Set GROQ_API_KEY or GEMINI_API_KEY to use --live mode.")
        self.name = "groq/llama-3.3-70b" if self.groq_key else "gemini-2.0-flash"

    def complete(self, system: str, user: str) -> str:
        if self.groq_key:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.groq_key}"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                },
                timeout=60,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
            params={"key": self.gemini_key},
            json={
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]


class MockPlanner:
    """Deterministic rule-based planner used for offline tests and CI.

    Produces the same JSON plan format a live LLM is prompted to produce.
    """

    name = "mock-planner"

    def complete(self, system: str, user: str) -> str:  # noqa: ARG002 (mirrors LiveLLM API)
        text = user.lower()
        steps: list[dict] = []

        def add(description: str, tool: str | None = None, args: dict | None = None,
                depends_on: list[int] | None = None) -> int:
            steps.append({
                "id": len(steps) + 1, "description": description,
                "tool": tool, "args": args or {}, "depends_on": depends_on or [],
            })
            return len(steps)

        person = None
        m = re.search(r"\b(?:[Ww]ith|[Ee]mail|[Ii]nvite|[Tt]o)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)", user)
        if m:
            person = m.group(1)

        order = re.search(r"\b(ord-\d+)\b", text)
        date = re.search(r"\b(\d{4}-\d{2}-\d{2}|tomorrow|friday|thursday|monday)\b", text)
        time_ = re.search(r"\b(\d{1,2}(?::\d{2})?\s?(?:am|pm))\b", text)

        lookup_id = None
        if person and any(w in text for w in ("email", "call", "invite", "meeting", "schedule")):
            lookup_id = add(f"Find contact details for {person}", "contacts_lookup", {"name": person})

        if any(w in text for w in ("free", "available", "availability")):
            check_id = add("Check calendar availability", "calendar_check",
                           {"date": date.group(1) if date else "tomorrow"})
        else:
            check_id = None

        if any(w in text for w in ("schedule", "book", "meeting", "call", "dinner", "appointment")):
            add("Create the calendar event", "calendar_create_event", {
                "title": "Requested event",
                "date": date.group(1) if date else "tomorrow",
                "time": time_.group(1) if time_ else "12:00 pm",
                "attendees": [f"$step{lookup_id}.email"] if lookup_id else [],
            }, depends_on=[i for i in (lookup_id, check_id) if i])

        if "email" in text and person:
            add(f"Draft the email to {person}", "draft_email", {
                "to": f"$step{lookup_id}.email" if lookup_id else person,
                "subject": "Follow-up on your request",
                "body": "Drafted per the request.",
            }, depends_on=[lookup_id] if lookup_id else [])

        if any(w in text for w in ("todo", "to-do", "task list", "remind")):
            add("Add the task to the to-do list", "todo_add", {
                "task": user.strip(), "due": date.group(1) if date else None,
            })

        if order:
            add(f"Look up status of {order.group(1).upper()}", "order_status",
                {"order_id": order.group(1).upper()})

        if not steps:
            add("No suitable tool — summarize the request for a human", None, {})

        return json.dumps({"steps": steps})


def get_backend(live: bool):
    return LiveLLM() if live else MockPlanner()
