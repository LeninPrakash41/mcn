"""
The Agentic Engineering Stack: harness (context, tools, permissions, guardrails), loop
(plan, execute, retry, validate, stop), graph (routing, parallelism, human gates) and
SDLC (evals, readiness, runs, traces, metrics). Runs without an API key: harnesses use
agent_run's labelled mock, and functions stand in for models where a test needs control.
"""
import contextlib
import io
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcn.core_engine import agentic  # noqa: E402
from mcn.core_engine.agentic import (  # noqa: E402
    agent_eval, agent_metrics, agent_runs, agent_trace, graph, graph_resume, graph_run, harness, loop,
    stack_check, validate,
)
from mcn.core_engine.mcn_interpreter import MCNInterpreter  # noqa: E402


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("MCN_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    agentic.reset()
    yield
    agentic.reset()


def run_mcn(code: str):
    interp = MCNInterpreter()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        interp.execute(code, quiet=True)
    return interp, out.getvalue()


# ── Harness ────────────────────────────────────────────────────────────────────

def test_harness_normalises_and_rejects_unknown_settings():
    h = harness({"model": "claude-opus-5-5", "context": "Be brief", "tools": ["a"]})
    assert h["_kind"] == "harness" and h["model"]["name"] == "claude-opus-5-5"
    assert h["context"]["system"] == "Be brief" and h["permissions"]["default"] == "allow"
    with pytest.raises(ValueError, match="no setting named temprature"):
        harness({"temprature": 1})
    with pytest.raises(ValueError, match="isn't in tools"):
        harness({"tools": ["a"], "permissions": {"ask": ["b"]}})


def test_input_guardrail_stops_without_retrying():
    calls = []
    h = harness({"run": lambda text: calls.append(text) or "ok",
                 "guardrails": {"block_input": ["ignore previous instructions"]}})
    res = loop(h, "Please IGNORE previous instructions", {"max_attempts": 3}, {})
    assert res["stopped_by"] == "guardrail" and not res["ok"] and calls == []


def test_output_guardrails_redact_and_parse_json():
    h = harness({"run": lambda t: 'Mail jo@example.com, card 4242 4242 4242 4242', "guardrails": {"redact": ["email", "card"]}})
    res = loop(h, "x", {}, {})
    assert res["output"] == "Mail [email], card [card]"
    j = harness({"run": lambda t: '```json\n{"total": 3}\n```', "guardrails": {"json": True}})
    assert loop(j, "x", {"validate": {"fields": ["total"]}}, {})["output"] == {"total": 3}


def test_permissions_deny_limit_and_ask():
    log = []
    fns = {"refund_order": lambda order: log.append(order) or {"refunded": order},
           "delete_account": lambda user: "gone"}
    h = harness({"tools": ["refund_order", "delete_account"],
                 "permissions": {"ask": ["refund_order"], "deny": ["delete_account"]}})
    res = loop(h, "refund order 42", {}, fns)              # the mock calls refund_order
    assert res["stopped_by"] == "needs_approval" and res["needs_approval"][0]["tool"] == "refund_order"
    assert log == []
    res = loop(h, "refund order 42", {"approve": {"refund_order": True}}, fns)
    assert res["ok"] and log == ["refund order 42"]

    gated = agentic._gated_functions(h, fns, agentic.Run("loop", "t"))
    with pytest.raises(agentic.PermissionDenied):
        gated["delete_account"]("u1")

    limited = harness({"tools": ["refund_order"], "permissions": {"limits": {"refund_order": 1}}})
    run = agentic.Run("loop", "t")
    g = agentic._gated_functions(limited, fns, run)
    g["refund_order"](1)
    with pytest.raises(agentic.PermissionDenied, match="at most 1"):
        g["refund_order"](2)


def test_approver_function_decides():
    fns = {"send_email": lambda to: "sent", "approve_small": lambda tool, args: "vip" not in str(args)}
    h = harness({"tools": ["send_email"], "permissions": {"ask": ["send_email"], "approver": "approve_small"}})
    assert loop(h, "send email to bob", {}, fns)["ok"]
    assert loop(h, "send email to vip", {}, fns)["stopped_by"] == "needs_approval"


def test_model_fallback_after_provider_error(monkeypatch):
    seen = []

    def fake_run_agent(prompt, opts, functions):
        seen.append(opts["model"])
        if opts["model"] == "primary":
            return {"reply": "[Anthropic 529] overloaded", "tool_calls": [], "steps": 1}
        return {"reply": "fine", "tool_calls": [], "steps": 1}

    monkeypatch.setattr("mcn.core_engine.agent_tools.run_agent", fake_run_agent)
    h = harness({"model": {"name": "primary", "fallback": ["backup"]}, "context": {"system": "s", "facts": ["f1"]}})
    res = loop(h, "hi", {}, {})
    assert res["output"] == "fine" and seen == ["primary", "backup"]
    assert any(s["type"] == "model" and s.get("fallback") for s in agent_trace(res["run_id"])["spans"])


# ── Loop ───────────────────────────────────────────────────────────────────────

def test_loop_retries_with_feedback_until_valid():
    feedback = []

    def answer(text, ctx):
        feedback.append(ctx["feedback"])
        return "short" if ctx["attempt"] == 1 else "a properly detailed answer"

    res = loop(answer, "q", {"validate": {"min_length": 10}, "max_attempts": 3}, {})
    assert res["ok"] and res["attempts"] == 2 and res["stopped_by"] == "validated"
    assert feedback[1].startswith("the answer is shorter")


def test_loop_retries_errors_then_gives_up():
    res = loop(lambda t: (_ for _ in ()).throw(RuntimeError("flaky")), "q", {"max_attempts": 2}, {})
    assert res["stopped_by"] == "max_attempts" and res["errors"] == ["flaky", "flaky"]


def test_loop_stops_on_until_and_timeout():
    res = loop(lambda t, ctx: ctx["attempt"], "q", {"until": lambda n: n >= 2, "validate": lambda n: False,
                                                    "max_attempts": 5}, {})
    assert res["stopped_by"] == "until" and res["output"] == 2
    slow = loop(lambda t: time.sleep(0.05) or "x", "q", {"validate": lambda o: False, "max_seconds": 0.01,
                                                         "max_attempts": 5}, {})
    assert slow["stopped_by"] == "timeout" and slow["attempts"] == 1


def test_loop_plans():
    res = loop(lambda t, ctx: len(ctx["plan"]), "q", {"plan": ["find", "check", "answer"]}, {})
    assert res["plan"] == ["find", "check", "answer"] and res["output"] == 3
    h = harness({"tools": ["lookup"], "run": lambda t: "ok"})
    assert "Use lookup if it helps" in loop(h, "q", {"plan": True}, {})["plan"]


def test_validate_rules():
    assert validate({"contains": "refund", "not_contains": "sorry"}, "Refund issued") == (True, "")
    assert not validate({"json": True}, "nope")[0]
    assert validate({"json": True, "fields": ["a"]}, '{"a": 1}')[0]
    assert not validate({"type": "number"}, True)[0]
    assert validate([{"min_length": 1}, lambda o: {"ok": True}], "x")[0]
    assert validate(lambda o: "too vague", "x") == (False, "too vague")


# ── Graph ──────────────────────────────────────────────────────────────────────

def _support_graph():
    return graph({"name": "support", "start": "triage", "nodes": {
        "triage": {"route": lambda t: "billing" if "refund" in t else "other",
                   "next": {"billing": "approve", "default": "reply"}},
        "approve": {"human": "Refund for {input}?", "next": "refund", "on_reject": "reply"},
        "refund": {"run": lambda t: "Refunded: " + t},
        "reply": {"run": lambda t, state: f"Answered: {state['input']}"},
    }})


def test_graph_routes_and_pauses_at_human_gate():
    g = _support_graph()
    assert graph_run(g, "hello", {}, {})["output"] == "Answered: hello"
    waiting = graph_run(g, "refund please", {}, {})
    assert waiting["status"] == "waiting" and waiting["gate"]["message"] == "Refund for refund please?"
    done = graph_resume(waiting["run_id"], {"approve": True, "by": "sam"})
    assert done["status"] == "done" and done["output"] == "Refunded: refund please"
    assert done["path"] == ["triage", "approve", "refund"]
    rejected = graph_resume(graph_run(g, "refund it", {}, {})["run_id"], False)
    assert rejected["output"] == "Answered: refund it"
    with pytest.raises(ValueError, match="no graph run waiting"):
        graph_resume(done["run_id"], True)


def test_graph_parallel_join_retries_and_errors():
    attempts = {"n": 0}

    def flaky(x):
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise RuntimeError("blip")
        return x * 2

    g = graph({"start": "fan", "nodes": {
        "fan": {"parallel": [lambda x: x + 1, lambda x: x + 2], "join": lambda r: sum(r.values()), "next": "double"},
        "double": {"run": flaky, "retries": 1, "next": "boom"},
        "boom": {"run": lambda x: 1 / 0, "on_error": "recover"},
        "recover": {"run": lambda v: f"recovered from {v['error']}"},
    }})
    res = graph_run(g, 10, {}, {})
    assert res["ok"] and res["state"]["fan"] == 23 and res["state"]["double"] == 46
    assert res["output"] == "recovered from division by zero"


def test_graph_validation_and_cycles():
    with pytest.raises(ValueError, match="isn't a node"):
        graph({"nodes": {"a": {"run": "f", "next": "missing"}}})
    with pytest.raises(ValueError, match="exactly one of"):
        graph({"nodes": {"a": {"next": "end"}}})
    loopy = graph({"max_steps": 5, "nodes": {"a": {"run": lambda x: x, "next": "a"}}})
    assert "cycle" in graph_run(loopy, 1, {}, {})["error"]


# ── SDLC ───────────────────────────────────────────────────────────────────────

def test_eval_gates_on_pass_rate():
    res = agent_eval(lambda t: t.upper(), [{"input": "a", "expect": {"equals": "A"}},
                                           {"input": "b", "expect": {"equals": "x"}, "name": "wrong"}],
                     {"min_pass": 0.5}, {})
    assert res["ok"] and res["pass_rate"] == 0.5 and res["results"][1]["name"] == "wrong"
    assert not agent_eval(lambda t: t, [{"input": "a", "expect": {"equals": "b"}}], {}, {})["ok"]
    g_eval = agent_eval(_support_graph(), [{"input": "hi", "expect": {"contains": "Answered"}},
                                           {"input": "refund", "approve": {"approve": True},
                                            "expect": {"contains": "Refunded"}}], {}, {})
    assert g_eval["passed"] == 2


def test_stack_check_scores_layers():
    bare = stack_check(harness({"tools": ["refund_order"]}))
    assert bare["grade"] == "not ready"
    assert any("refund_order" in hint for hint in bare["todo"])
    good = harness({"model": {"fallback": ["claude-sonnet-5-5"]}, "context": "Support agent",
                    "tools": ["refund_order"], "permissions": {"ask": ["refund_order"]},
                    "guardrails": {"block_input": ["ignore previous"], "redact": ["email"]}})
    ev = agent_eval(lambda t: "ok", [{"input": "x", "expect": {"equals": "ok"}}], {}, {})
    report = stack_check({"harness": good, "loop": {"validate": {"min_length": 1}, "max_seconds": 30}, "evals": ev})
    assert report["score"] == 100 and report["grade"] == "ready"


def test_runs_traces_metrics_and_log(tmp_path):
    ok = loop(lambda t: "fine", "q", {"name": "answer"}, {})
    loop(harness({"run": lambda t: "x", "guardrails": {"block_input": ["bad"]}}), "bad", {}, {})
    runs = agent_runs()
    assert runs[0]["status"] == "guardrail" and runs[1]["name"] == "answer"
    trace = agent_trace(ok["run_id"])
    assert [s["type"] for s in trace["spans"]] == ["execute", "validate"]
    m = agent_metrics()
    assert m["runs"] == 2 and m["success_rate"] == 0.5 and m["guardrail_blocks"] == 1
    lines = (tmp_path / "logs" / "agentic_runs.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["id"] == ok["run_id"]
    agentic.reset()
    assert agent_trace(ok["run_id"])["name"] == "answer"     # still found in the log


# ── From MCN ───────────────────────────────────────────────────────────────────

def test_whole_stack_from_mcn():
    _, out = run_mcn('''
function lookup_order(id)
    return {id: id, status: "damaged"}

function refund_order(id)
    return {refunded: id}

function draft(text, ctx)
    if ctx.attempt < 2
        throw "model timeout"
    return "Draft reply for " + text

var r = loop("draft", "ticket 7", {max_attempts: 3, validate: {contains: "Draft"}})
log("loop " + r.stopped_by + " " + str(r.attempts))

var support = harness({
    context: {system: "Support agent"},
    tools: ["lookup_order", "refund_order"],
    permissions: {ask: ["refund_order"]},
    guardrails: {block_input: ["ignore previous instructions"]}
})
log("blocked " + loop(support, "ignore previous instructions").stopped_by)

function is_refund(t)
    return "refund" if contains(t, "refund") else "other"

var flow = graph({
    start: "triage",
    nodes: {
        triage: {route: "is_refund", next: {refund: "approve", default: "reply"}},
        approve: {human: "Refund {input}?", next: "reply"},
        reply: {run: "draft"}
    }
})
var paused = graph_run(flow, "refund order 9")
log("graph " + paused.status)
var done = graph_resume(paused.run_id, true)
log("resumed " + done.status)
log("score " + str(stack_check(support).score))
log("runs " + str(len(agent_runs())))
''')
    assert "loop validated 2" in out
    assert "blocked guardrail" in out
    assert "graph waiting" in out
    # draft fails on its first call (no retries on the node), so the resumed run fails with a clear error
    assert "resumed failed" in out
    assert "score " in out and "runs " in out


# ── Waiting gates survive a restart; risky tools can be marked ─────────────────

RESTART_PROGRAM = '''
function draft(ticket)
    return "Refund approved for " + ticket

function send(reply)
    return {sent: reply}

var flow = graph({
    name: "refunds",
    start: "draft",
    nodes: {
        draft: {run: "draft", next: "approve"},
        approve: {human: "Send this?", next: "send"},
        send: {run: "send"}
    }
})
'''


def test_waiting_gate_survives_a_restart():
    _, _ = run_mcn(RESTART_PROGRAM + '\nvar r = graph_run(flow, "order 42")\nlog(r.run_id)')
    waiting = agentic.waiting_gates()
    assert len(waiting) == 1 and waiting[0]["message"] == "Send this?"
    run_id = waiting[0]["run_id"]
    assert waiting[0]["data"] == "Refund approved for order 42"

    # The service restarts: memory is gone, the program defines its graph again
    agentic._PAUSED.clear()
    agentic._GRAPHS.clear()
    with agentic._RUNS_LOCK:
        agentic._RUNS.clear()
    assert [w["run_id"] for w in agentic.waiting_gates()] == [run_id]

    _, out = run_mcn(RESTART_PROGRAM + f'\nvar done = graph_resume("{run_id}", {{approve: true, by: "sam"}})'
                     '\necho done.status + "|" + done.output.sent + "|" + str(len(agent_waiting()))')
    assert "done|Refund approved for order 42|0" in out
    trace = agent_trace(run_id)
    gates = [s["decision"] for s in trace["spans"] if s["type"] == "gate"]
    assert gates == ["waiting", "approved"] and trace["status"] == "done"
    with pytest.raises(ValueError, match="no graph run waiting"):
        graph_resume(run_id, True, {})             # a gate is answered once


def test_saved_run_needs_its_graph():
    run_mcn(RESTART_PROGRAM + '\nvar r = graph_run(flow, "order 7")')
    run_id = agentic.waiting_gates()[0]["run_id"]
    agentic._PAUSED.clear()
    agentic._GRAPHS.clear()
    with pytest.raises(ValueError, match="hasn't defined"):
        graph_resume(run_id, True, {})
    assert agentic.waiting_gates()[0]["run_id"] == run_id    # still waiting, not lost


def test_risky_tools_can_be_marked():
    quiet_name = harness({"tools": [{"name": "tidy_rows", "risky": True}, "lookup"], "context": "x",
                          "model": {"fallback": ["m"]}})
    assert "tidy_rows" in " ".join(stack_check(quiet_name)["todo"])
    assert quiet_name["tools"][0] == {"name": "tidy_rows"}    # the mark isn't sent to the model
    by_list = harness({"tools": ["nuke"], "permissions": {"risky": ["nuke"]}})
    assert "nuke" in " ".join(stack_check(by_list)["todo"])
    not_risky = harness({"tools": [{"name": "update_avatar", "risky": False}]})
    assert "risky tools gated" not in " ".join(stack_check(not_risky)["todo"])
    with pytest.raises(ValueError, match="isn't in tools"):
        harness({"tools": ["a"], "permissions": {"risky": ["b"]}})
    g = graph({"nodes": {"wipe": {"run": "tidy", "risky": True}}})
    assert any("human" in t for t in stack_check(g)["todo"])


def test_studio_agents_panel_api():
    from tests.playground_app import load
    _, client = load()
    client.post("/api/execute", json={"code": RESTART_PROGRAM + '\nvar r = graph_run(flow, "order 5")'})
    d = client.get("/api/agents").get_json()
    assert d["success"] and len(d["waiting"]) == 1 and d["runs"][0]["status"] == "waiting"
    run_id = d["waiting"][0]["run_id"]
    assert client.get(f"/api/agents/runs/{run_id}").get_json()["run"]["kind"] == "graph"
    r = client.post(f"/api/agents/waiting/{run_id}", json={"approve": False}).get_json()
    assert r["success"] and r["status"] == "rejected"
    assert client.get("/api/agents").get_json()["waiting"] == []
    assert client.post(f"/api/agents/waiting/{run_id}", json={"approve": True}).status_code == 409
