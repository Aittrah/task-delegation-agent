"""Tool registry the agent can delegate steps to.

Tools are deliberately simple stubs backed by in-memory fixtures — the point
of this project is the planning, delegation, and evaluation layer. Each stub
has the same signature shape a production integration (Google Calendar,
Gmail, an order API) would have, so swapping one in changes no agent code.
"""

CONTACTS = {
    "sarah chen": {"name": "Sarah Chen", "email": "sarah.chen@example.com"},
    "sarah": {"name": "Sarah Chen", "email": "sarah.chen@example.com"},
    "omar": {"name": "Omar Farooq", "email": "omar.farooq@example.com"},
    "design team": {"name": "Design Team", "email": "design-team@example.com"},
}

CALENDAR_BUSY = {"2026-07-10": ["09:00-09:30"], "tomorrow": []}

ORDERS = {"ORD-1042": {"order_id": "ORD-1042", "status": "in transit", "eta": "2026-07-08"}}

_counter = {"event": 0, "todo": 0, "draft": 0}


def contacts_lookup(name: str) -> dict:
    hit = CONTACTS.get(name.lower())
    return hit or {"error": f"no contact found for '{name}'"}


def calendar_check(date: str) -> dict:
    return {"date": date, "busy": CALENDAR_BUSY.get(date, []), "free": not CALENDAR_BUSY.get(date, [])}


def calendar_create_event(title: str, date: str, time: str, attendees: list | None = None) -> dict:
    _counter["event"] += 1
    return {"event_id": f"EVT-{_counter['event']:03d}", "title": title, "date": date,
            "time": time, "attendees": attendees or []}


def todo_add(task: str, due: str | None = None) -> dict:
    _counter["todo"] += 1
    return {"todo_id": f"TODO-{_counter['todo']:03d}", "task": task, "due": due}


def draft_email(to: str, subject: str, body: str) -> dict:
    _counter["draft"] += 1
    return {"draft_id": f"DRAFT-{_counter['draft']:03d}", "to": to, "subject": subject,
            "body_preview": body[:80]}


def order_status(order_id: str) -> dict:
    return ORDERS.get(order_id, {"error": f"unknown order '{order_id}'"})


REGISTRY = {
    "contacts_lookup": contacts_lookup,
    "calendar_check": calendar_check,
    "calendar_create_event": calendar_create_event,
    "todo_add": todo_add,
    "draft_email": draft_email,
    "order_status": order_status,
}

TOOL_DESCRIPTIONS = "\n".join(
    f"- {name}({', '.join(fn.__code__.co_varnames[: fn.__code__.co_argcount])})"
    for name, fn in REGISTRY.items()
)
