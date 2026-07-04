"""Evaluation harness for the task-delegation agent.

Scores every scenario on four axes:
  plan validity      — planner returned schema-valid JSON with resolvable dependencies
  tool precision     — of the tools the agent used, how many were expected
  tool recall        — of the expected tools, how many the agent used
  execution success  — all delegated steps ran without error

Run offline (deterministic mock planner):   python eval/run_eval.py
Run against a real LLM (needs an API key):  python eval/run_eval.py --live
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.agent import run  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="use a real LLM backend")
    args = parser.parse_args()

    scenarios = json.loads((ROOT / "eval" / "scenarios.json").read_text(encoding="utf-8"))

    valid = exec_ok = 0
    precisions: list[float] = []
    recalls: list[float] = []
    lines: list[str] = []
    backend = "?"

    for sc in scenarios:
        out = run(sc["request"], live=args.live)
        backend = out["backend"]
        expected = set(sc["expected_tools"])

        if not out["valid"]:
            lines.append(f"INVALID  {sc['request']!r}: {out['problems']}")
            precisions.append(0.0)
            recalls.append(0.0 if expected else 1.0)
            continue
        valid += 1

        used = {s["tool"] for s in out["plan"]["steps"] if s.get("tool")}
        tp = len(used & expected)
        precisions.append(tp / len(used) if used else (1.0 if not expected else 0.0))
        recalls.append(tp / len(expected) if expected else 1.0)
        if used != expected:
            lines.append(f"TOOLS    {sc['request']!r}: used {sorted(used)}, expected {sorted(expected)}")

        ex = out.get("execution", {})
        if ex and ex["steps_ok"] == ex["steps_total"]:
            exec_ok += 1
        elif ex:
            lines.append(f"EXEC     {sc['request']!r}: {ex['steps_ok']}/{ex['steps_total']} steps ok")

    n = len(scenarios)
    report = (
        f"Backend:            {backend}\n"
        f"Scenarios:          {n}\n"
        f"Plan validity:      {valid}/{n} = {valid / n:.1%}\n"
        f"Tool precision:     {sum(precisions) / n:.1%}\n"
        f"Tool recall:        {sum(recalls) / n:.1%}\n"
        f"Execution success:  {exec_ok}/{n} = {exec_ok / n:.1%}\n"
    )
    if lines:
        report += "\nNotes:\n  " + "\n  ".join(lines) + "\n"

    print(report)
    suffix = "live" if args.live else "mock"
    (ROOT / "eval" / f"report_{suffix}.txt").write_text(report, encoding="utf-8")
    print(f"Saved to eval/report_{suffix}.txt")


if __name__ == "__main__":
    main()
