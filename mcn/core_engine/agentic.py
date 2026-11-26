"""
The Agentic Engineering Stack: reliable systems of agents and people.

Each layer is a plain MCN value or built-in, so a program can use one layer
on its own or all of them together:

    Model     which model, how hard it thinks, what to fall back to
    Harness   context, tools, permissions, guardrails       harness({...})
    Loop      plan, execute, retry, validate, stop           loop(target, input, {...})
    Graph     routing, parallelism, human gates              graph({...}), graph_run(), graph_resume()
    SDLC      orchestration, delivery, observability         agent_eval(), stack_check(),
                                                             agent_runs(), agent_trace(), agent_metrics()

    var support = harness({
        model: {name: "claude-opus-5-5", fallback: ["claude-sonnet-5-5"]},
        context: {system: "You are a support agent for Acme.", facts: ["Refunds within 30 days"]},
        tools: ["lookup_order", "refund_order"],
        permissions: {ask: ["refund_order"], limits: {refund_order: 1}},
        guardrails: {redact: ["email", "card"], block_input: ["ignore previous instructions"]}
    })
    var result = loop(support, "Order 42 arrived broken", {validate: {min_length: 20}, max_attempts: 3})

A target is a harness, the name of an MCN function, or a function value, so
loops and graphs also make plain code reliable (retries, validation, gates).
Without ANTHROPIC_API_KEY a harness runs agent_run's labelled mock, so every
layer still works in class and CI.
"""
from __future__ import annotations

import inspect
import json
import os
import re
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Tuple

# ── Errors ─────────────────────────────────────────────────────────────────────


class GuardrailError(Exception):
    """A guardrail refused the input or output. Retrying won't change the answer."""


class PermissionDenied(Exception):
    """A tool call the harness doesn't allow."""


class NeedsApproval(Exception):
    """A tool call that waits for a person."""


# Tools that change money, people's data or the outside world: stack_check() expects
# them to be gated, and harness() never allows them silently by pattern alone
RISKY = re.compile(r"(delete|remove|drop|refund|pay|charge|transfer|send|email|cancel|deploy|publish|"
                   r"wipe|purge|approve|grant|revoke|update|write|post)", re.I)

_PROVIDER_ERROR = ("[Anthropic", "[Claude declined]")

# ── Observability: runs and spans ──────────────────────────────────────────────

_RUNS: "deque[Run]" = deque(maxlen=200)
_RUNS_LOCK = threading.Lock()
_LOG_LIMIT = 5_000_000          # bytes; the log starts again once it passes this


def _log_path():
    from .paths import mcn_home
    return mcn_home("logs") / "agentic_runs.jsonl"


class Run:
    """One loop, graph or eval run: what happened, step by step."""

    def __init__(self, kind: str, name: str, parent: Optional["Run"] = None):
        self.id = uuid.uuid4().hex[:12]
        self.kind, self.name = kind, name or kind
        self.parent = parent.id if parent else None
        self.started = time.time()
        self.spans: List[dict] = []
        self.status = "running"
        self.summary: Dict[str, Any] = {}
        self.tool_counts: Dict[str, int] = {}
        self.approvals: Dict[str, Any] = {}      # tool or node name → decision
        self.pending: List[dict] = []
        self._lock = threading.Lock()
        with _RUNS_LOCK:
            _RUNS.append(self)

    @classmethod
    def restore(cls, saved: dict) -> "Run":
        """Bring back a run that was waiting at a gate when the service stopped."""
        run = cls.__new__(cls)
        run.id, run.kind, run.name = saved["id"], saved.get("kind", "graph"), saved.get("name", "graph")
        run.parent, run.started = saved.get("parent"), float(saved.get("started_at") or time.time())
        run.spans, run.status, run.summary = list(saved.get("spans") or []), "running", {}
        run.tool_counts, run.approvals, run.pending = {}, dict(saved.get("approvals") or {}), []
        run._lock = threading.Lock()
        with _RUNS_LOCK:
            _RUNS.append(run)
        return run

    def span(self, type_: str, name: str, ok: bool = True, started: Optional[float] = None, **detail) -> dict:
        entry = {"type": type_, "name": name, "ok": ok,
                 "at": round((started or time.time()) - self.started, 3),
                 "ms": int((time.time() - started) * 1000) if started else 0}
        entry.update({k: _jsonable(v) for k, v in detail.items() if v is not None})
        with self._lock:
            self.spans.append(entry)
        return entry

    def finish(self, status: str, **summary) -> None:
        self.status = status
        self.summary.update({k: _jsonable(v) for k, v in summary.items()})
        self.summary["ms"] = int((time.time() - self.started) * 1000)
        try:
            path = _log_path()
            if path.exists() and path.stat().st_size > _LOG_LIMIT:
                path.unlink()
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(self.to_dict(), default=str) + "\n")
        except OSError:
            pass                                   # observability never breaks the program

    def to_dict(self, spans: bool = True) -> dict:
        out = {"id": self.id, "kind": self.kind, "name": self.name, "status": self.status,
               "parent": self.parent, "started": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.started)),
               **self.summary}
        if spans:
            out["spans"] = list(self.spans)
        return out


def _jsonable(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)[:2000]


def _short(value: Any, n: int = 300) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= n else text[:n] + "…"


# ── Calling MCN functions ──────────────────────────────────────────────────────


def _resolve(target: Any, functions: Dict[str, Callable], what: str = "function") -> Callable:
    if callable(target):
        return target
    if isinstance(target, str):
        fn = functions.get(target)
        if callable(fn):
            return fn
        raise ValueError(f"there's no {what} named '{target}' in this program")
    raise ValueError(f"expected a {what} name or a function, got {type(target).__name__}")


def _fn_name(fn: Callable) -> str:
    name = getattr(fn, "mcn_name", None) or getattr(fn, "__name__", "") or "function"
    return "function" if name in ("user_func", "<lambda>") else name


def _arity(fn: Callable) -> int:
    params = getattr(fn, "mcn_params", None)
    if params is not None:
        return len(params)
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


def _call(fn: Callable, *args: Any) -> Any:
    """Call with as many of args as the function takes: f(), f(input) or f(input, extra)."""
    n = _arity(fn)
    return fn(*args[:n]) if n < len(args) else fn(*args)


def _as_list(value: Any) -> List[Any]:
    if value is None or value is False:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _has_key() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


# ── Model + Harness ────────────────────────────────────────────────────────────

_HARNESS_KEYS = {"name", "model", "context", "tools", "permissions", "guardrails", "run"}


def harness(spec: Any) -> dict:
    """Bundle a model with its context, tools, permissions and guardrails."""
    if not isinstance(spec, dict):
        raise ValueError("harness() takes a map: harness({model, context, tools, permissions, guardrails})")
    unknown = set(spec) - _HARNESS_KEYS
    if unknown:
        raise ValueError(f"harness() has no setting named {', '.join(sorted(unknown))}. "
                         f"Use {', '.join(sorted(_HARNESS_KEYS))}")

    model = spec.get("model") or {}
    if isinstance(model, str):
        model = {"name": model}
    model = {
        "name": str(model.get("name") or os.getenv("MCN_AI_MODEL", "claude-opus-5-5")),
        "fallback": [str(m) for m in _as_list(model.get("fallback"))],
        "effort": model.get("effort"),
        "max_steps": max(1, min(int(model.get("max_steps") or 8), 25)),
    }

    context = spec.get("context") or {}
    if isinstance(context, str):
        context = {"system": context}
    context = {
        "system": str(context.get("system") or ""),
        "facts": [str(f) for f in _as_list(context.get("facts"))],
        "load": context.get("load"),                   # function(input) → more context
        "max_chars": int(context.get("max_chars") or 24_000),
        "history": context.get("history"),
    }

    perms = spec.get("permissions") or {}
    tools, risk = [], {}
    for t in _as_list(spec.get("tools")):
        if isinstance(t, dict):
            if not t.get("name"):
                raise ValueError("a tool written as a map needs a name: {name: \"refund_order\", risky: true}")
            if "risky" in t:                       # an explicit mark beats the name heuristic
                risk[str(t["name"])] = bool(t["risky"])
            t = {k: v for k, v in t.items() if k != "risky"}
        tools.append(t if isinstance(t, (str, dict)) else str(t))
    tool_names = [t["name"] if isinstance(t, dict) else t for t in tools]
    for name in _as_list(perms.get("risky")):      # permissions.risky: ["nuke_rows"] marks them too
        if str(name) not in tool_names:
            raise ValueError(f"permissions.risky names '{name}', which isn't in tools")
        risk[str(name)] = True
    limits = perms.get("limits") or {}
    permissions = {
        "allow": [str(t) for t in _as_list(perms.get("allow"))],
        "ask": [str(t) for t in _as_list(perms.get("ask"))],
        "deny": [str(t) for t in _as_list(perms.get("deny"))],
        "limits": {str(k): int(v) for k, v in limits.items()},
        "approver": perms.get("approver"),
        "default": str(perms.get("default") or "allow"),     # allow | ask | deny for unlisted tools
    }
    if permissions["default"] not in ("allow", "ask", "deny"):
        raise ValueError("permissions.default must be \"allow\", \"ask\" or \"deny\"")
    for listed in ("allow", "ask", "deny"):
        for name in permissions[listed]:
            if name not in tool_names:
                raise ValueError(f"permissions.{listed} names '{name}', which isn't in tools")

    guards = spec.get("guardrails") or {}
    guardrails = {
        "block_input": [str(p) for p in _as_list(guards.get("block_input"))],
        "block_output": [str(p) for p in _as_list(guards.get("block_output"))],
        "redact": [str(p) for p in _as_list(guards.get("redact"))],
        "max_input_chars": int(guards.get("max_input_chars") or 0),
        "max_output_chars": int(guards.get("max_output_chars") or 0),
        "json": bool(guards.get("json")),
        "check_input": guards.get("check_input"),
        "check_output": guards.get("check_output"),
    }

    return {"_kind": "harness", "name": str(spec.get("name") or "agent"), "model": model,
            "context": context, "tools": tools, "permissions": permissions,
            "guardrails": guardrails, "run": spec.get("run"), "risk": risk}


_REDACTIONS = {
    "email": (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    "phone": (re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)"), "[phone]"),
    "card": (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[card]"),
    "ssn": (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[ssn]"),
    "ip": (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[ip]"),
    "secret": (re.compile(r"\b(?:sk|pk|rk|ghp|xox[bpa])[-_][A-Za-z0-9_-]{12,}\b"), "[secret]"),
}


def _redact(text: str, kinds: List[str]) -> Tuple[str, int]:
    count = 0
    for kind in kinds:
        pattern, label = _REDACTIONS.get(kind, (None, None))
        if pattern is None:
            pattern, label = re.compile(kind), "[redacted]"
        text, n = pattern.subn(label, text)
        count += n
    return text, count


def _blocked(text: str, patterns: List[str]) -> Optional[str]:
    low = text.lower()
    for p in patterns:
        if p.lower() in low:
            return p
        try:
            if re.search(p, text, re.I):
                return p
        except re.error:
            pass
    return None


def _check_input(h: dict, text: str, functions, run: Run) -> None:
    g = h["guardrails"]
    started = time.time()
    hit = _blocked(text, g["block_input"])
    if hit:
        run.span("guardrail", "block_input", ok=False, started=started, matched=hit)
        raise GuardrailError(f"the input was blocked by a guardrail ({hit})")
    if g["max_input_chars"] and len(text) > g["max_input_chars"]:
        run.span("guardrail", "max_input_chars", ok=False, started=started)
        raise GuardrailError(f"the input is longer than {g['max_input_chars']} characters")
    if g["check_input"]:
        ok, reason = _verdict(_call(_resolve(g["check_input"], functions), text))
        if not ok:
            run.span("guardrail", "check_input", ok=False, started=started, reason=reason)
            raise GuardrailError(f"the input was refused: {reason}")


def _check_output(h: dict, output: Any, functions, run: Run) -> Any:
    g = h["guardrails"]
    started = time.time()
    if isinstance(output, str):
        hit = _blocked(output, g["block_output"])
        if hit:
            run.span("guardrail", "block_output", ok=False, started=started, matched=hit)
            raise GuardrailError(f"the answer was blocked by a guardrail ({hit})")
        if g["redact"]:
            output, n = _redact(output, g["redact"])
            if n:
                run.span("guardrail", "redact", started=started, count=n)
        if g["max_output_chars"] and len(output) > g["max_output_chars"]:
            output = output[:g["max_output_chars"]]
            run.span("guardrail", "max_output_chars", started=started)
        if g["json"]:
            try:
                output = json.loads(_strip_fences(output))
            except json.JSONDecodeError:
                run.span("guardrail", "json", ok=False, started=started)
                raise ValueError("the answer isn't valid JSON")
    if g["check_output"]:
        ok, reason = _verdict(_call(_resolve(g["check_output"], functions), output))
        if not ok:
            run.span("guardrail", "check_output", ok=False, started=started, reason=reason)
            raise ValueError(f"the answer was refused: {reason}")
    return output


def _strip_fences(text: str) -> str:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return m.group(1).strip() if m else text.strip()


def _permission(h: dict, tool: str) -> str:
    p = h["permissions"]
    for level in ("deny", "ask", "allow"):
        if tool in p[level]:
            return level
    return p["default"]


def _gated_functions(h: dict, functions: Dict[str, Callable], run: Run) -> Dict[str, Callable]:
    """The program's functions, with each harness tool wrapped by its permission and limits."""
    gated = dict(functions)
    p = h["permissions"]
    for tool in _tool_names(h):
        fn = functions.get(tool)
        if not callable(fn):
            continue
        level = _permission(h, tool)

        def wrapper(*args, _fn=fn, _tool=tool, _level=level):
            started = time.time()
            if _level == "deny":
                run.span("permission", _tool, ok=False, started=started, decision="deny")
                raise PermissionDenied(f"{_tool} isn't allowed for this agent")
            limit = p["limits"].get(_tool)
            with run._lock:
                used = run.tool_counts.get(_tool, 0)
            if limit is not None and used >= limit:
                run.span("permission", _tool, ok=False, started=started, decision="limit")
                raise PermissionDenied(f"{_tool} may be called at most {limit} time(s) per run")
            if _level == "ask":
                decision = run.approvals.get(_tool)
                if decision is None and p["approver"]:
                    approver = _resolve(p["approver"], functions, "approver function")
                    decision = _verdict(_call(approver, _tool, list(args)))[0]
                if not decision:
                    request = {"tool": _tool, "args": _jsonable(list(args))}
                    run.pending.append(request)
                    run.span("approval", _tool, ok=False, started=started, decision="waiting")
                    raise NeedsApproval(f"{_tool} needs a person's approval first; the request was recorded")
                run.span("approval", _tool, started=started, decision="approved")
            with run._lock:
                run.tool_counts[_tool] = run.tool_counts.get(_tool, 0) + 1
            try:
                out = _fn(*args)
                run.span("tool", _tool, started=started, input=_short(list(args)), output=_short(out))
                return out
            except Exception as exc:
                run.span("tool", _tool, ok=False, started=started, error=str(exc))
                raise

        wrapper.mcn_params = getattr(fn, "mcn_params", None) or _py_params(fn)
        wrapper.mcn_required = getattr(fn, "mcn_required", None) or wrapper.mcn_params
        gated[tool] = wrapper
    return gated


def _py_params(fn: Callable) -> List[str]:
    try:
        return [n for n, prm in inspect.signature(fn).parameters.items()
                if prm.kind in (prm.POSITIONAL_ONLY, prm.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        return []


def is_risky(name: str, marks: Optional[Dict[str, bool]] = None) -> bool:
    """A tool is risky when it's marked so, or (unmarked) when its name says it changes things."""
    if marks and name in marks:
        return marks[name]
    return bool(RISKY.search(name))


def _tool_names(h: dict) -> List[str]:
    return [t["name"] if isinstance(t, dict) else t for t in h["tools"]]


def _system_prompt(h: dict, text: str, functions, plan: List[str]) -> str:
    c = h["context"]
    parts = [c["system"]] if c["system"] else []
    if c["facts"]:
        parts.append("Facts you can rely on:\n" + "\n".join(f"- {f}" for f in c["facts"]))
    if c["load"]:
        extra = _call(_resolve(c["load"], functions, "context function"), text)
        if extra:
            parts.append("Context:\n" + (extra if isinstance(extra, str) else json.dumps(extra, default=str)))
    asks = [t for t in _tool_names(h) if _permission(h, t) == "ask"]
    if asks:
        parts.append("These tools need a person's approval: " + ", ".join(asks) +
                     ". If a call is refused for approval, say what you would do and stop.")
    if plan:
        parts.append("Follow this plan:\n" + "\n".join(f"{i + 1}. {s}" for i, s in enumerate(plan)))
    system = "\n\n".join(parts)
    return system[-c["max_chars"]:] if len(system) > c["max_chars"] else system


def _run_harness(h: dict, text: str, functions, run: Run, plan: List[str], feedback: str) -> dict:
    """One attempt: guardrails in, the model (with fallbacks) and its tools, guardrails out."""
    from .agent_tools import run_agent

    _check_input(h, text, functions, run)
    gated = _gated_functions(h, functions, run)
    prompt = text + (f"\n\nYour previous answer was rejected: {feedback}\nFix that and answer again."
                     if feedback else "")

    if h.get("run"):                                     # a function stands in for the model
        started = time.time()
        out = _call(_resolve(h["run"], gated), prompt, {"plan": plan, "feedback": feedback})
        run.span("execute", str(h["run"]), started=started, output=_short(out))
        return {"output": _check_output(h, out, functions, run), "tool_calls": [], "model": "function"}

    offered = [t for t in h["tools"] if _permission(h, t["name"] if isinstance(t, dict) else t) != "deny"]
    models = [h["model"]["name"], *h["model"]["fallback"]]
    result: dict = {}
    for i, model in enumerate(models):
        started = time.time()
        opts = {"system": _system_prompt(h, text, functions, plan), "model": model, "tools": offered,
                "max_steps": h["model"]["max_steps"], "history": h["context"]["history"]}
        if h["model"]["effort"]:
            opts["effort"] = h["model"]["effort"]
        result = run_agent(prompt, opts, gated)
        reply = str(result.get("reply") or "")
        failed = reply.startswith(_PROVIDER_ERROR)
        run.span("model", model, ok=not failed, started=started, steps=result.get("steps"),
                 mock=result.get("mock"), fallback=i > 0 or None, reply=_short(reply))
        if not failed:
            break
    if run.pending:
        raise NeedsApproval(f"{run.pending[-1]['tool']} needs a person's approval first")
    output = _check_output(h, result.get("reply", ""), functions, run)
    return {"output": output, "tool_calls": result.get("tool_calls", []), "model": model,
            "mock": bool(result.get("mock"))}


# ── Validation ─────────────────────────────────────────────────────────────────


def _verdict(value: Any) -> Tuple[bool, str]:
    """A check's answer: true/false, {ok, reason}, or a string naming what's wrong."""
    if isinstance(value, dict) and "ok" in value:
        return bool(value["ok"]), str(value.get("reason") or ("" if value["ok"] else "check failed"))
    if isinstance(value, str):
        return (False, value) if value else (True, "")
    return (bool(value), "" if value else "check failed")


_TYPES = {"string": str, "number": (int, float), "bool": bool, "list": list, "object": dict, "map": dict}


def validate(spec: Any, output: Any, functions: Optional[Dict[str, Callable]] = None) -> Tuple[bool, str]:
    """Check an output against a validator: a function, a list of validators, or a map of rules."""
    functions = functions or {}
    if spec is None or spec is True:
        return True, ""
    if isinstance(spec, (list, tuple)):
        for item in spec:
            ok, reason = validate(item, output, functions)
            if not ok:
                return ok, reason
        return True, ""
    if callable(spec) or isinstance(spec, str):
        return _verdict(_call(_resolve(spec, functions, "validator function"), output))
    if not isinstance(spec, dict):
        raise ValueError("validate must be a function, a list, or a map of rules")

    text = output if isinstance(output, str) else json.dumps(output, default=str)
    value = output
    if spec.get("json"):
        if isinstance(output, str):
            try:
                value = json.loads(_strip_fences(output))
            except json.JSONDecodeError:
                return False, "the answer isn't valid JSON"
    for needle in _as_list(spec.get("contains")):
        if str(needle).lower() not in text.lower():
            return False, f"the answer doesn't mention '{needle}'"
    for needle in _as_list(spec.get("not_contains")):
        if str(needle).lower() in text.lower():
            return False, f"the answer mustn't mention '{needle}'"
    if spec.get("matches") and not re.search(str(spec["matches"]), text, re.S):
        return False, f"the answer doesn't match {spec['matches']}"
    if spec.get("min_length") and len(text) < int(spec["min_length"]):
        return False, f"the answer is shorter than {spec['min_length']} characters"
    if spec.get("max_length") and len(text) > int(spec["max_length"]):
        return False, f"the answer is longer than {spec['max_length']} characters"
    if "equals" in spec and value != spec["equals"]:
        return False, f"expected {_short(spec['equals'], 80)}, got {_short(value, 80)}"
    if spec.get("type"):
        t = _TYPES.get(str(spec["type"]))
        if t is None:
            raise ValueError(f"unknown type '{spec['type']}': use {', '.join(_TYPES)}")
        if not isinstance(value, t) or (spec["type"] == "number" and isinstance(value, bool)):
            return False, f"the answer isn't a {spec['type']}"
    missing = [f for f in _as_list(spec.get("fields")) if not (isinstance(value, dict) and f in value)]
    if missing:
        return False, f"the answer is missing {', '.join(map(str, missing))}"
    if spec.get("check"):
        return validate(spec["check"], value, functions)
    return True, ""


# ── Loop: plan, execute, retry, validate, stop ─────────────────────────────────

_LOOP_KEYS = {"plan", "max_attempts", "validate", "backoff", "max_seconds", "until", "stop", "name",
              "approve", "on_attempt"}


def _make_plan(target: Any, text: str, plan_opt: Any, functions, run: Run) -> List[str]:
    if not plan_opt:
        return []
    started = time.time()
    if isinstance(plan_opt, (list, tuple)):
        steps = [str(s) for s in plan_opt]
    elif callable(plan_opt) or (isinstance(plan_opt, str) and plan_opt in functions):
        out = _call(_resolve(plan_opt, functions), text)
        steps = [str(s) for s in _as_list(out)] if not isinstance(out, str) else _plan_lines(out)
    elif isinstance(target, dict) and target.get("_kind") == "harness" and not target.get("run") and _has_key():
        from .ai_builtins import mcn_ai
        tools = ", ".join(_tool_names(target)) or "none"
        raw = mcn_ai(f"Break this task into at most 6 short numbered steps. Tools available: {tools}.\n"
                     f"Reply with the steps only.\n\nTask: {text}", {"model": target["model"]["name"]})
        steps = _plan_lines(raw)
    else:
        tools = _tool_names(target) if isinstance(target, dict) and target.get("_kind") == "harness" else []
        steps = ["Understand the request", *[f"Use {t} if it helps" for t in tools], "Answer and check the result"]
    run.span("plan", "plan", started=started, steps=steps)
    return steps


def _plan_lines(text: str) -> List[str]:
    steps = [re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", line).strip() for line in str(text).splitlines()]
    return [s for s in steps if s][:12]


def loop(target: Any, input_value: Any, options: Any, functions: Dict[str, Callable],
         parent: Optional[Run] = None) -> dict:
    """Run a harness or function until its answer passes validation, or a stop condition hits."""
    opts = dict(options) if isinstance(options, dict) else {}
    opts.update(opts.pop("stop", None) or {})
    unknown = set(opts) - _LOOP_KEYS - {"max_steps"}
    if unknown:
        raise ValueError(f"loop() has no option named {', '.join(sorted(unknown))}. "
                         f"Use {', '.join(sorted(_LOOP_KEYS))}")
    is_harness = isinstance(target, dict) and target.get("_kind") == "harness"
    if not is_harness:
        fn = _resolve(target, functions)
    name = str(opts.get("name") or (target.get("name") if is_harness else
                                    target if isinstance(target, str) else _fn_name(fn)))
    run = Run("loop", name, parent)
    for tool, decision in (opts.get("approve") or {}).items():
        run.approvals[str(tool)] = bool(decision)

    max_attempts = max(1, min(int(opts.get("max_attempts") or 3), 20))
    backoff = float(opts.get("backoff") or 0)
    deadline = run.started + float(opts["max_seconds"]) if opts.get("max_seconds") else None
    text = input_value if isinstance(input_value, str) else json.dumps(input_value, default=str)

    def done(ok: bool, stopped_by: str, output: Any = None, **extra) -> dict:
        result = {"ok": ok, "output": output, "reply": output if isinstance(output, str) else None,
                  "stopped_by": stopped_by, "attempts": attempts, "plan": plan, "tool_calls": tool_calls,
                  "validation": {"ok": ok if stopped_by in ("validated", "until") else False, "reason": reason},
                  "needs_approval": list(run.pending), "errors": errors, "run_id": run.id, **extra}
        run.finish("ok" if ok else stopped_by, stopped_by=stopped_by, attempts=attempts, ok=ok,
                   output=_short(output), tool_calls=len(tool_calls), retries=max(0, attempts - 1))
        return result

    attempts, tool_calls, errors, reason, feedback = 0, [], [], "", ""
    try:
        plan = _make_plan(target, text, opts.get("plan"), functions, run)
    except Exception as exc:
        plan = []
        errors.append(f"plan: {exc}")
    output: Any = None
    while attempts < max_attempts:
        if deadline and time.time() > deadline:
            return done(False, "timeout", output)
        attempts += 1
        started = time.time()
        try:
            if is_harness:
                res = _run_harness(target, text, functions, run, plan, feedback)
                output, calls = res["output"], res["tool_calls"]
                tool_calls.extend(calls)
            else:
                output = _call(fn, input_value, {"attempt": attempts, "plan": plan, "feedback": feedback})
            run.span("execute", f"attempt {attempts}", started=started, output=_short(output))
        except GuardrailError as exc:
            errors.append(str(exc))
            reason = str(exc)
            return done(False, "guardrail", None)
        except NeedsApproval as exc:
            errors.append(str(exc))
            reason = str(exc)
            return done(False, "needs_approval", None)
        except Exception as exc:
            message = getattr(exc, "message", None) or str(exc)
            errors.append(message)
            reason = feedback = message
            run.span("execute", f"attempt {attempts}", ok=False, started=started, error=message)
            if opts.get("on_attempt"):
                _call(_resolve(opts["on_attempt"], functions), {"attempt": attempts, "error": message})
            if attempts < max_attempts and backoff:
                time.sleep(min(backoff * (2 ** (attempts - 1)), 30))
            continue

        if opts.get("until"):
            stop_now = _verdict(_call(_resolve(opts["until"], functions), output))[0]
            if stop_now:
                reason = ""
                run.span("stop", "until", started=time.time())
                return done(True, "until", output)
        vstart = time.time()
        ok, reason = validate(opts.get("validate"), output, functions)
        run.span("validate", f"attempt {attempts}", ok=ok, started=vstart, reason=reason or None)
        if opts.get("on_attempt"):
            _call(_resolve(opts["on_attempt"], functions), {"attempt": attempts, "ok": ok, "reason": reason})
        if ok:
            return done(True, "validated", output)
        feedback = reason
        if attempts < max_attempts and backoff:
            time.sleep(min(backoff * (2 ** (attempts - 1)), 30))
    return done(False, "max_attempts", output)


# ── Graph: routing, parallelism, human gates ───────────────────────────────────

_NODE_ACTIONS = ("run", "agent", "loop", "parallel", "human")
_NODE_KEYS = set(_NODE_ACTIONS) | {"next", "route", "prompt", "options", "on_reject", "on_error",
                                   "approver", "show", "join", "retries", "risky"}
_PAUSED: Dict[str, dict] = {}
_GRAPHS: Dict[str, dict] = {}          # graph name → the latest graph() of that name, to resume saved runs
_GRAPH_FUNCS: Dict[str, Dict[str, Callable]] = {}   # graph name → the functions of the program that defined it
END = "end"


# Waiting runs are also saved to disk, so a restart or a second worker can resume them. What's saved
# is data only (node, value, state, path, trace); the graph and its functions come from the program,
# which defines the graph again when it starts.

def _waiting_dir():
    from .paths import mcn_home
    return mcn_home("agentic", "waiting")


def _waiting_file(run_id: str):
    if not re.fullmatch(r"[0-9a-f]{6,32}", str(run_id)):
        raise ValueError(f"'{run_id}' isn't a run id")
    return _waiting_dir() / f"{run_id}.json"


def _deep_jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def _save_waiting(g: dict, run: "Run", node: str, value: Any, state: dict, path: List[str], gate: dict) -> None:
    data = {"version": 1, "id": run.id, "kind": run.kind, "name": run.name, "parent": run.parent,
            "graph": g["name"], "node": node, "value": value, "state": state, "path": path,
            "gate": gate, "approvals": run.approvals, "spans": run.spans, "started_at": run.started,
            "saved": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        target = _waiting_file(run.id)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(_deep_jsonable(data)), encoding="utf-8")
        os.replace(tmp, target)
    except OSError:
        pass                                       # the run still waits in memory


def _claim_waiting(run_id: str) -> Optional[dict]:
    """Take a saved waiting run off disk. Only one caller wins, so a gate is never answered twice."""
    target = _waiting_file(run_id)
    claimed = target.with_suffix(f".{uuid.uuid4().hex[:6]}.claimed")
    try:
        os.replace(target, claimed)
    except OSError:
        return None
    try:
        return json.loads(claimed.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    finally:
        try:
            claimed.unlink()
        except OSError:
            pass


def _saved_waiting() -> List[dict]:
    out = []
    for f in sorted(_waiting_dir().glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass
    return out


def graph(spec: Any, functions: Optional[Dict[str, Callable]] = None) -> dict:
    """Declare a graph of steps: functions, agents, loops, parallel branches and human gates."""
    if not isinstance(spec, dict) or not isinstance(spec.get("nodes"), dict) or not spec["nodes"]:
        raise ValueError("graph() takes a map with nodes: graph({start: \"first\", nodes: {first: {run: \"fn\"}}})")
    nodes = {}
    for name, node in spec["nodes"].items():
        if isinstance(node, str) or callable(node):
            node = {"run": node}
        if not isinstance(node, dict):
            raise ValueError(f"node '{name}' must be a map like {{run: \"function_name\"}}")
        unknown = set(node) - _NODE_KEYS
        if unknown:
            raise ValueError(f"node '{name}' has no setting named {', '.join(sorted(unknown))}")
        actions = [a for a in _NODE_ACTIONS if a in node]
        if not actions and node.get("route") and isinstance(node.get("next"), dict):
            actions = ["route"]                    # a pure router: picks the next node, passes its input on
        if len(actions) != 1:
            raise ValueError(f"node '{name}' needs exactly one of {', '.join(_NODE_ACTIONS)} "
                             f"(or route with a next map)")
        nodes[str(name)] = dict(node, _action=actions[0])
    start = str(spec.get("start") or next(iter(nodes)))
    if start not in nodes:
        raise ValueError(f"start node '{start}' isn't in nodes")
    for name, node in nodes.items():
        for target in _targets(node):
            if target != END and target not in nodes:
                raise ValueError(f"node '{name}' goes to '{target}', which isn't a node (or \"end\")")
        if node["_action"] == "parallel":
            for branch in _as_list(node["parallel"]):
                if isinstance(branch, str) and branch not in nodes and not branch.isidentifier():
                    raise ValueError(f"parallel branch '{branch}' in node '{name}' isn't a node or function")
    g = {"_kind": "graph", "name": str(spec.get("name") or "graph"), "start": start, "nodes": nodes,
         "max_steps": max(1, min(int(spec.get("max_steps") or 50), 500))}
    _GRAPHS[g["name"]] = g
    if functions is not None:
        _GRAPH_FUNCS[g["name"]] = functions
    return g


def _targets(node: dict) -> List[str]:
    out = []
    nxt = node.get("next")
    if isinstance(nxt, str):
        out.append(nxt)
    elif isinstance(nxt, dict):
        out.extend(str(v) for v in nxt.values())
    for key in ("on_reject", "on_error"):
        if isinstance(node.get(key), str):
            out.append(node[key])
    return out


def _format_prompt(template: Any, value: Any, state: dict) -> str:
    text = str(template) if template is not None else (value if isinstance(value, str) else json.dumps(value, default=str))

    def sub(m):
        key = m.group(1)
        if key == "input":
            v = value
        else:
            v = state
            for part in key.split("."):
                v = v.get(part) if isinstance(v, dict) else None
        return v if isinstance(v, str) else json.dumps(v, default=str)

    return re.sub(r"\{([a-zA-Z_][\w.]*)\}", sub, text)


def _node_action(g: dict, name: str, node: dict, value: Any, state: dict, functions, run: Run) -> Any:
    action = node["_action"]
    if action == "route":
        return value
    if action == "run":
        return _call(_resolve(node["run"], functions), value, state)
    if action == "agent":
        res = loop(node["agent"], _format_prompt(node.get("prompt"), value, state),
                   dict(node.get("options") or {}, max_attempts=(node.get("options") or {}).get("max_attempts", 1)),
                   functions, parent=run)
        if not res["ok"]:
            raise RuntimeError(f"agent step '{name}' stopped: {res['stopped_by']} {res['validation']['reason']}".strip())
        return res["output"]
    if action == "loop":
        target = node["loop"]
        prompt = _format_prompt(node["prompt"], value, state) if node.get("prompt") else value
        res = loop(target, prompt, node.get("options") or {}, functions, parent=run)
        if not res["ok"]:
            raise RuntimeError(f"loop step '{name}' stopped: {res['stopped_by']} {res['validation']['reason']}".strip())
        return res["output"]
    if action == "parallel":
        branches = _as_list(node["parallel"])

        labels: List[str] = []
        for i, branch in enumerate(branches):          # unique names: two unnamed functions don't collide
            label = branch if isinstance(branch, str) else _fn_name(branch)
            labels.append(label if label not in labels and label != "function" else f"{label}_{i + 1}")

        def one(item):
            branch, label = item
            started = time.time()
            try:
                if isinstance(branch, str) and branch in g["nodes"]:
                    out = _node_action(g, branch, g["nodes"][branch], value, state, functions, run)
                else:
                    out = _call(_resolve(branch, functions), value, state)
                run.span("branch", label, started=started, output=_short(out))
                return label, out, None
            except Exception as exc:
                run.span("branch", label, ok=False, started=started, error=str(exc))
                return label, None, str(exc)

        with ThreadPoolExecutor(max_workers=min(8, max(1, len(branches)))) as pool:
            results = list(pool.map(one, zip(branches, labels)))
        failed = [f"{label}: {err}" for label, _, err in results if err]
        if failed:
            raise RuntimeError("parallel branch failed — " + "; ".join(failed))
        merged = {label: out for label, out, _ in results}
        if node.get("join"):
            return _call(_resolve(node["join"], functions), merged, state)
        return merged
    raise ValueError(f"unknown node action {action}")


def _route(node: dict, output: Any, state: dict, functions) -> str:
    nxt = node.get("next")
    if nxt is None:
        return END
    if isinstance(nxt, str):
        return nxt
    if node.get("route"):
        label = _call(_resolve(node["route"], functions), output, state)
    elif isinstance(output, dict):
        label = output.get("route", output.get("label", output.get("status")))
    else:
        label = output
    label = str(label).strip() if label is not None else ""
    if label in nxt:
        return str(nxt[label])
    low = {str(k).lower(): v for k, v in nxt.items()}
    if label.lower() in low:
        return str(low[label.lower()])
    if "default" in nxt:
        return str(nxt["default"])
    raise RuntimeError(f"no route for '{label}' (routes: {', '.join(map(str, nxt))})")


def graph_run(g: Any, input_value: Any, options: Any, functions: Dict[str, Callable]) -> dict:
    """Run a graph from its start node. Pauses at a human gate and returns status "waiting"."""
    if not (isinstance(g, dict) and g.get("_kind") == "graph"):
        raise ValueError("graph_run() takes a graph made with graph({...})")
    opts = options if isinstance(options, dict) else {}
    run = Run("graph", g["name"])
    for node, decision in (opts.get("approve") or {}).items():
        run.approvals[str(node)] = decision
    state = {"input": input_value}
    return _advance(g, run, g["start"], input_value, state, [], functions)


def _advance(g: dict, run: Run, current: str, value: Any, state: dict, path: List[str], functions) -> dict:
    def result(status: str, output: Any = None, **extra) -> dict:
        res = {"status": status, "ok": status == "done", "output": output, "state": state,
               "path": list(path), "run_id": run.id, **extra}
        if status != "waiting":
            run.finish(status, path=path, output=_short(output), error=extra.get("error"))
        return res

    while current != END:
        if len(path) >= g["max_steps"]:
            return result("failed", value, error=f"stopped after {g['max_steps']} steps (a cycle?)")
        node = g["nodes"][current]
        path.append(current)
        started = time.time()

        if node["_action"] == "human":
            decision = run.approvals.pop(current, None)
            if decision is None and node.get("approver"):
                decision = _call(_resolve(node["approver"], functions), value, state)
            if decision is None:
                shown = _call(_resolve(node["show"], functions), value, state) if node.get("show") else value
                gate = {"node": current, "message": _format_prompt(node["human"], value, state), "data": shown}
                _PAUSED[run.id] = {"graph": g, "run": run, "node": current, "value": value,
                                   "state": state, "path": path, "functions": functions, "gate": gate}
                run.status = "waiting"
                run.span("gate", current, started=started, decision="waiting")
                _save_waiting(g, run, current, value, state, path, gate)
                return result("waiting", value, gate=gate)
            approved, new_value, by = _decision(decision, value)
            run.span("gate", current, ok=approved, started=started,
                     decision="approved" if approved else "rejected", by=by)
            if not approved:
                if node.get("on_reject"):
                    state[current] = {"approved": False, "by": by}
                    current = node["on_reject"]
                    continue
                return result("rejected", value)
            value = new_value
            state[current] = value
            current = _route(node, value, state, functions)
            continue

        error, output = None, None
        for _attempt in range(max(0, int(node.get("retries") or 0)) + 1):
            started = time.time()
            try:
                output = _node_action(g, current, node, value, state, functions, run)
                run.span("node", current, started=started, action=node["_action"], output=_short(output))
                error = None
                break
            except Exception as exc:
                error = getattr(exc, "message", None) or str(exc)
                run.span("node", current, ok=False, started=started, action=node["_action"], error=error)
        if error is not None:
            if not node.get("on_error"):
                return result("failed", None, error=f"{current}: {error}")
            state[current] = {"error": error}
            value = {"error": error, "input": value}
            current = node["on_error"]
            continue
        value = output
        state[current] = value
        try:
            current = _route(node, value, state, functions)
        except RuntimeError as exc:
            return result("failed", value, error=f"{current}: {exc}")
    return result("done", value)


def _decision(decision: Any, value: Any) -> Tuple[bool, Any, Optional[str]]:
    if isinstance(decision, dict):
        approved = bool(decision.get("approve", decision.get("approved", decision.get("ok", False))))
        return approved, decision.get("value", value), decision.get("by")
    return bool(decision), value, None


def graph_resume(run_id: Any, decision: Any, functions: Optional[Dict[str, Callable]] = None) -> dict:
    """Answer a waiting human gate: true / false, or {approve, value, by}.

    Works after a restart too: the run is read back from disk, and the graph of the same name
    that the program defined again is used to carry on."""
    run_id = str(run_id)
    paused = _PAUSED.pop(run_id, None)
    if paused is not None:
        _claim_waiting(run_id)                    # drop the saved copy
        run, g, fns = paused["run"], paused["graph"], paused["functions"]
        node, value, state, path = paused["node"], paused["value"], paused["state"], paused["path"]
    else:
        saved = _claim_waiting(run_id) if re.fullmatch(r"[0-9a-f]{6,32}", run_id) else None
        if saved is None:
            raise ValueError(f"there's no graph run waiting with id '{run_id}'")
        g = _GRAPHS.get(saved["graph"])
        if g is None or saved["node"] not in g["nodes"]:
            _save_back(saved)
            raise ValueError(f"run '{run_id}' waits in graph '{saved['graph']}', which this program "
                             f"hasn't defined. Define it with graph({{name: \"{saved['graph']}\", ...}}) first")
        functions = functions if functions is not None else _GRAPH_FUNCS.get(saved["graph"])
        if functions is None:
            _save_back(saved)
            raise ValueError("resuming a saved run needs the program's functions")
        run, fns = Run.restore(saved), functions
        node, value, state, path = saved["node"], saved["value"], saved["state"], list(saved["path"])
    run.approvals[node] = decision
    path.pop()                                    # the gate node runs again, now with a decision
    run.status = "running"
    return _advance(g, run, node, value, state, path, fns)


def _save_back(saved: dict) -> None:
    try:
        _waiting_file(saved["id"]).write_text(json.dumps(saved), encoding="utf-8")
    except OSError:
        pass


def waiting_gates() -> List[dict]:
    """Every gate waiting for a person, in this process or saved on disk."""
    out = {rid: {"run_id": rid, "graph": p["graph"]["name"], "node": p["node"],
                 "message": p["gate"]["message"], "data": _jsonable(p["gate"]["data"]),
                 "waiting_since": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(p["run"].started))}
           for rid, p in _PAUSED.items()}
    for saved in _saved_waiting():
        out.setdefault(saved["id"], {"run_id": saved["id"], "graph": saved["graph"], "node": saved["node"],
                                     "message": (saved.get("gate") or {}).get("message", ""),
                                     "data": (saved.get("gate") or {}).get("data"),
                                     "waiting_since": saved.get("saved")})
    return list(out.values())


# ── SDLC: evals, readiness, observability ──────────────────────────────────────


def agent_eval(target: Any, cases: Any, options: Any, functions: Dict[str, Callable]) -> dict:
    """Run a target over test cases; each case is {input, expect, name}. Use the result to gate delivery."""
    opts = options if isinstance(options, dict) else {}
    if not isinstance(cases, (list, tuple)) or not cases:
        raise ValueError("agent_eval() needs a list of cases like [{input: \"...\", expect: {contains: \"...\"}}]")
    run = Run("eval", str(opts.get("name") or (target.get("name") if isinstance(target, dict) else target)))
    results = []
    for i, case in enumerate(cases):
        case = case if isinstance(case, dict) else {"input": case}
        name = str(case.get("name") or f"case {i + 1}")
        started = time.time()
        try:
            if isinstance(target, dict) and target.get("_kind") == "graph":
                res = graph_run(target, case.get("input"), {"approve": case.get("approve")}, functions)
                output, finished = res["output"], res["ok"]
                why = res.get("error") or ("" if finished else res["status"])
            else:
                res = loop(target, case.get("input"), {"max_attempts": opts.get("max_attempts", 1),
                                                         "approve": case.get("approve")}, functions, parent=run)
                output, finished, why = res["output"], res["stopped_by"] in ("validated", "until"), \
                    res["validation"]["reason"] or res["stopped_by"]
            ok, reason = validate(case.get("expect"), output, functions) if finished else (False, why)
        except Exception as exc:
            output, ok, reason = None, False, str(exc)
        run.span("case", name, ok=ok, started=started, reason=reason or None)
        results.append({"name": name, "ok": ok, "reason": reason, "output": output,
                        "ms": int((time.time() - started) * 1000)})
    passed = sum(1 for r in results if r["ok"])
    rate = passed / len(results)
    min_pass = float(opts.get("min_pass", 1.0))
    run.finish("ok" if rate >= min_pass else "failed", passed=passed, total=len(results), pass_rate=round(rate, 3))
    return {"ok": rate >= min_pass, "passed": passed, "failed": len(results) - passed, "total": len(results),
            "pass_rate": round(rate, 3), "min_pass": min_pass, "results": results, "run_id": run.id}


def stack_check(target: Any) -> dict:
    """Score an agent system against the stack: is each layer in place? Returns checks with hints."""
    checks: List[dict] = []

    def add(layer, check, ok, hint):
        checks.append({"layer": layer, "check": check, "ok": bool(ok), "hint": "" if ok else hint})

    harnesses, graphs, loop_opts, evals = [], [], None, None
    if isinstance(target, dict) and target.get("_kind") == "harness":
        harnesses.append(target)
    elif isinstance(target, dict) and target.get("_kind") == "graph":
        graphs.append(target)
    elif isinstance(target, dict):
        harnesses += [h for h in _as_list(target.get("harness")) if isinstance(h, dict)]
        graphs += [g for g in _as_list(target.get("graph")) if isinstance(g, dict)]
        loop_opts, evals = target.get("loop"), target.get("evals")
    else:
        raise ValueError("stack_check() takes a harness, a graph, or {harness, graph, loop, evals}")
    for g in graphs:                               # agents inside the graph are checked too
        for node in g["nodes"].values():
            for key in ("agent", "loop"):
                if isinstance(node.get(key), dict) and node[key].get("_kind") == "harness":
                    harnesses.append(node[key])

    for h in harnesses:
        n = h["name"]
        add("model", f"{n}: fallback model", h["model"]["fallback"] or h.get("run"),
            "Add model.fallback so a provider outage doesn't stop the agent")
        add("context", f"{n}: system prompt", h["context"]["system"] or h.get("run"),
            "Give context.system: who the agent is, what it may do, what to refuse")
        tools = _tool_names(h)
        risky = [t for t in tools if is_risky(t, h.get("risk"))]
        ungated = [t for t in risky if _permission(h, t) == "allow" and t not in h["permissions"]["limits"]]
        add("tools", f"{n}: tools declared", tools or h.get("run"), "List the functions the agent may call in tools")
        add("permissions", f"{n}: risky tools gated", not ungated,
            f"Put {', '.join(ungated)} in permissions.ask (a person approves) or give them limits")
        g = h["guardrails"]
        add("guardrails", f"{n}: input guardrails", g["block_input"] or g["check_input"] or g["max_input_chars"],
            "Add guardrails.block_input (e.g. \"ignore previous instructions\") or check_input")
        add("guardrails", f"{n}: output guardrails", g["redact"] or g["block_output"] or g["check_output"] or g["json"],
            "Add guardrails.redact: [\"email\", \"card\"] or check_output")
    if loop_opts is not None:
        lo = loop_opts if isinstance(loop_opts, dict) else {}
        add("loop", "answers are validated", lo.get("validate"), "Give the loop validate: a function or rules")
        add("loop", "retries are bounded", int(lo.get("max_attempts") or 3) <= 5, "Keep max_attempts at 5 or fewer")
        add("loop", "time budget", lo.get("max_seconds") or (lo.get("stop") or {}).get("max_seconds"),
            "Set max_seconds so a slow model can't hang the request")
    for g in graphs:
        actions = [nd["_action"] for nd in g["nodes"].values()]
        add("graph", f"{g['name']}: human gate", "human" in actions or not any(
            nd["risky"] if "risky" in nd else is_risky(str(nd.get("run", ""))) for nd in g["nodes"].values()),
            "Add a {human: \"Approve?\"} node before steps that change money, data or the outside world")
        add("graph", f"{g['name']}: error routes",
            all(nd.get("on_error") or nd.get("retries") or nd["_action"] == "human" for nd in g["nodes"].values()),
            "Give nodes on_error or retries so one failure doesn't end the whole run")
    if evals is not None:
        ok = isinstance(evals, dict) and evals.get("ok")
        add("sdlc", "evals pass", ok, "Run agent_eval() on representative cases and fix failures before shipping")
    else:
        add("sdlc", "evals pass", False, "Pass evals: agent_eval(...) so delivery is gated on quality")

    score = round(100 * sum(c["ok"] for c in checks) / len(checks)) if checks else 0
    grade = "ready" if score >= 90 else "almost" if score >= 70 else "not ready"
    return {"score": score, "grade": grade, "checks": checks,
            "todo": [c["hint"] for c in checks if not c["ok"]]}


def agent_runs(limit: Any = 20) -> List[dict]:
    with _RUNS_LOCK:
        runs = list(_RUNS)[-max(1, int(limit or 20)):]
    return [r.to_dict(spans=False) for r in reversed(runs)]


def agent_trace(run_id: Any) -> dict:
    with _RUNS_LOCK:
        for r in _RUNS:
            if r.id == str(run_id):
                return r.to_dict()
    for entry in read_log():
        if entry.get("id") == str(run_id):
            return entry
    raise ValueError(f"there's no agent run with id '{run_id}'")


def metrics(runs: List[dict]) -> dict:
    finished = [r for r in runs if r.get("status") not in ("running", "waiting")]
    loops = [r for r in finished if r.get("kind") == "loop"]
    spans = [s for r in runs for s in r.get("spans", [])]
    tools = [s for s in spans if s["type"] == "tool"]
    by_status: Dict[str, int] = {}
    for r in finished:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    ok = sum(1 for r in finished if r["status"] in ("ok", "done"))
    return {
        "runs": len(runs),
        "success_rate": round(ok / len(finished), 3) if finished else None,
        "avg_attempts": round(sum(r.get("attempts", 1) for r in loops) / len(loops), 2) if loops else None,
        "avg_ms": int(sum(r.get("ms", 0) for r in finished) / len(finished)) if finished else None,
        "tool_calls": len(tools),
        "tool_errors": sum(1 for s in tools if not s["ok"]),
        "retries": sum(r.get("retries", 0) for r in loops),
        "guardrail_blocks": sum(1 for s in spans if s["type"] == "guardrail" and not s["ok"]),
        "approvals_waiting": len(waiting_gates()) + sum(1 for r in finished if r["status"] == "needs_approval"),
        "fallbacks": sum(1 for s in spans if s["type"] == "model" and s.get("fallback")),
        "by_status": by_status,
    }


def agent_metrics() -> dict:
    with _RUNS_LOCK:
        runs = [r.to_dict() for r in _RUNS]
    return metrics(runs)


def read_log(limit: int = 1000) -> List[dict]:
    try:
        lines = _log_path().read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def reset() -> None:
    """Forget in-memory runs and waiting gates (tests)."""
    with _RUNS_LOCK:
        _RUNS.clear()
    _PAUSED.clear()
    _GRAPHS.clear()
    _GRAPH_FUNCS.clear()
    for f in _waiting_dir().glob("*.json"):
        try:
            f.unlink()
        except OSError:
            pass
