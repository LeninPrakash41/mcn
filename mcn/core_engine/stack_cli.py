"""
`mcn stack`: see what your agents did, from the run log every loop, graph and eval writes.

    mcn stack runs              # the latest runs: status, attempts, time
    mcn stack trace <run_id>    # every step of one run: plan, model, tools, guardrails, gates
    mcn stack metrics           # success rate, retries, tool errors, guardrail blocks
    mcn stack check app.mcn     # run a file, then score each harness and graph it defines
"""
from __future__ import annotations

import json
import sys


def add_parser(subparsers) -> None:
    p = subparsers.add_parser("stack", help="The Agentic Engineering Stack: agent runs, traces, metrics, readiness")
    sub = p.add_subparsers(dest="stack_command")
    runs = sub.add_parser("runs", help="List the latest agent runs")
    runs.add_argument("--limit", type=int, default=20)
    runs.add_argument("--json", action="store_true")
    trace = sub.add_parser("trace", help="Show every step of one run")
    trace.add_argument("run_id")
    trace.add_argument("--json", action="store_true")
    met = sub.add_parser("metrics", help="Success rate, retries, tool errors and guardrail blocks")
    met.add_argument("--json", action="store_true")
    chk = sub.add_parser("check", help="Score the harnesses and graphs a file defines against the stack")
    chk.add_argument("file")
    chk.add_argument("--min-score", type=int, default=0, help="Exit non-zero below this score (for CI)")
    chk.add_argument("--json", action="store_true")


def _latest(limit: int):
    from .agentic import read_log
    seen, out = set(), []
    for entry in reversed(read_log()):
        if entry.get("id") not in seen:
            seen.add(entry.get("id"))
            out.append(entry)
        if len(out) >= limit:
            break
    return out


def main(args) -> int:
    cmd = getattr(args, "stack_command", None)
    if cmd == "runs":
        runs = _latest(args.limit)
        if args.json:
            print(json.dumps(runs, indent=2, default=str))
            return 0
        if not runs:
            print("No agent runs yet. Runs appear here after a program calls loop(), graph_run() or agent_eval().")
            return 0
        for r in runs:
            extra = f"{r.get('attempts')} attempt(s)" if r.get("kind") == "loop" else \
                " → ".join(r.get("path") or []) if r.get("kind") == "graph" else \
                f"{r.get('passed')}/{r.get('total')} passed" if r.get("kind") == "eval" else ""
            print(f"{r['id']}  {r['started']}  {r['kind']:<5}  {r['name'][:24]:<24}  {r['status']:<14}  "
                  f"{r.get('ms', 0):>6} ms  {extra}")
        return 0

    if cmd == "trace":
        from .agentic import agent_trace
        try:
            run = agent_trace(args.run_id)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(run, indent=2, default=str))
            return 0
        print(f"{run['kind']} {run['name']} — {run['status']} in {run.get('ms', 0)} ms  (run {run['id']})")
        for s in run.get("spans", []):
            mark = "✓" if s["ok"] else "✗"
            detail = s.get("error") or s.get("reason") or s.get("decision") or s.get("output") or s.get("reply") or ""
            if s["type"] == "plan":
                detail = "; ".join(s.get("steps", []))
            print(f"  {s['at']:>7.3f}s {mark} {s['type']:<10} {s['name']:<22} {str(detail)[:90]}")
        return 0

    if cmd == "metrics":
        from .agentic import metrics
        m = metrics(_latest(1000))
        if args.json:
            print(json.dumps(m, indent=2))
            return 0
        rate = "—" if m["success_rate"] is None else f"{m['success_rate'] * 100:.0f}%"
        print(f"Runs {m['runs']}   success {rate}   avg attempts {m['avg_attempts'] or '—'}   "
              f"avg {m['avg_ms'] if m['avg_ms'] is not None else '—'} ms")
        print(f"Tool calls {m['tool_calls']} ({m['tool_errors']} failed)   retries {m['retries']}   "
              f"guardrail blocks {m['guardrail_blocks']}   model fallbacks {m['fallbacks']}")
        print("By status: " + (", ".join(f"{k} {v}" for k, v in m["by_status"].items()) or "—"))
        return 0

    if cmd == "check":
        return _check(args)

    print("usage: mcn stack {runs,trace,metrics,check}", file=sys.stderr)
    return 1


def _check(args) -> int:
    """Run the file (its test blocks are skipped), then check every harness and graph it left in globals."""
    from pathlib import Path
    from .agentic import stack_check
    from .mcn_interpreter import MCNInterpreter

    path = Path(args.file)
    if not path.exists():
        print(f"error: file not found: {args.file}", file=sys.stderr)
        return 1
    interp = MCNInterpreter()
    interp.execute(path.read_text(encoding="utf-8"), file_path=str(path))
    values = _globals(interp)
    harnesses = [v for v in values if isinstance(v, dict) and v.get("_kind") == "harness"]
    graphs = [v for v in values if isinstance(v, dict) and v.get("_kind") == "graph"]
    if not harnesses and not graphs:
        print(f"{path} defines no harness() or graph() to check.")
        return 1
    evals = [v for v in values if isinstance(v, dict) and "pass_rate" in v and "results" in v]
    report = stack_check({"harness": harnesses, "graph": graphs, "evals": evals[-1] if evals else None})
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{path}: {report['score']}/100 — {report['grade']}")
        for c in report["checks"]:
            print(f"  {'✓' if c['ok'] else '✗'} {c['layer']:<12} {c['check']}")
            if not c["ok"]:
                print(f"      → {c['hint']}")
    return 0 if report["score"] >= args.min_score else 1


def _globals(interp):
    return list(getattr(interp._evaluator.globals, "_vars", {}).values())
