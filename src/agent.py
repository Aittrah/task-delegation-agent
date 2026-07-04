"""Task-delegation agent: plan -> validate -> execute -> summarize.

Given a natural-language request, the planner (LLM or mock) decomposes it into
a JSON plan of steps, each optionally delegated to a tool. The executor
validates the plan against a schema, resolves dependencies and cross-step
references ($stepN.field), runs the tools, and reports an execution trace.

CLI:
    python -m src.agent "Schedule a call with Sarah tomorrow at 3pm and email her the agenda"
    python -m src.agent --live "..."     # use a real LLM (GROQ_API_KEY / GEMINI_API_KEY)
"""

import argparse
import json
import re
import sys

from .llm import get_backend
from .tools import REGISTRY, TOOL_DESCRIPTIONS

SYSTEM_PROMPT = f"""You are a task-delegation planner for an executive-assistant platform.
Decompose the user's request into the smallest set of concrete, actionable steps.

Respond with ONLY a JSON object: {{"steps": [{{"id": <int, 1-based>, "description": <str>,
"tool": <tool name or null>, "args": {{...}}, "depends_on": [<ids>]}}]}}

Available tools:
{TOOL_DESCRIPTIONS}

Rules:
- Use a tool only when one fits; otherwise set "tool": null and describe the manual step.
- A step may reference an earlier step's output in args as "$stepN.field" (e.g. "$step1.email").
- depends_on must list every step whose output the step uses.
- Never invent tools, contact details, or order numbers."""


def validate_plan(plan: dict) -> list[str]:
    """Schema + referential checks. Returns a list of problems (empty = valid)."""
    problems: list[str] = []
    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["plan has no steps list"]
    seen: set[int] = set()
    for s in steps:
        sid = s.get("id")
        if not isinstance(sid, int):
            problems.append(f"step id missing/not int: {s}")
            continue
        if not s.get("description"):
            problems.append(f"step {sid}: empty description")
        tool = s.get("tool")
        if tool is not None and tool not in REGISTRY:
            problems.append(f"step {sid}: unknown tool '{tool}'")
        for dep in s.get("depends_on", []):
            if dep not in seen:
                problems.append(f"step {sid}: depends on {dep}, which is not an earlier step")
        seen.add(sid)
    return problems


def _resolve_refs(value, results: dict):
    """Replace "$stepN.field" references with actual outputs of earlier steps."""
    if isinstance(value, str):
        m = re.fullmatch(r"\$step(\d+)\.(\w+)", value)
        if m:
            step_out = results.get(int(m.group(1)), {})
            return step_out.get(m.group(2), value)
        return value
    if isinstance(value, list):
        return [_resolve_refs(v, results) for v in value]
    if isinstance(value, dict):
        return {k: _resolve_refs(v, results) for k, v in value.items()}
    return value


def execute_plan(plan: dict) -> dict:
    results: dict[int, dict] = {}
    trace: list[dict] = []
    for step in plan["steps"]:
        entry = {"id": step["id"], "description": step["description"], "tool": step.get("tool")}
        tool = step.get("tool")
        if tool is None:
            entry["status"] = "manual"
        else:
            try:
                args = _resolve_refs(step.get("args", {}), results)
                out = REGISTRY[tool](**args)
                results[step["id"]] = out if isinstance(out, dict) else {"result": out}
                entry["status"] = "error" if isinstance(out, dict) and "error" in out else "ok"
                entry["output"] = out
            except Exception as exc:  # noqa: BLE001
                entry["status"] = "error"
                entry["output"] = {"error": str(exc)}
        trace.append(entry)
    ok = sum(1 for t in trace if t["status"] in ("ok", "manual"))
    return {"trace": trace, "steps_ok": ok, "steps_total": len(trace)}


def run(request: str, live: bool = False) -> dict:
    backend = get_backend(live)
    raw = backend.complete(SYSTEM_PROMPT, request)
    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        return {"backend": backend.name, "valid": False,
                "problems": ["planner did not return valid JSON"], "raw": raw}
    problems = validate_plan(plan)
    result = {"backend": backend.name, "valid": not problems, "problems": problems, "plan": plan}
    if not problems:
        result["execution"] = execute_plan(plan)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Task-delegation agent")
    parser.add_argument("request", help="natural-language request to delegate")
    parser.add_argument("--live", action="store_true", help="use a real LLM backend")
    args = parser.parse_args()
    out = run(args.request, live=args.live)
    json.dump(out, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
