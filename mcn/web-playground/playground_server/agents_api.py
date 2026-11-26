"""Agents panel: the runs every loop(), graph_run() and agent_eval() made, their traces, health
metrics, and the human gates waiting for a decision (approve or reject them here)."""
from flask import Blueprint
from .core import is_hosted, jsonify, request

bp = Blueprint("agents_api", __name__)

_HOSTED_NOTE = ("On hosted Studio, agent runs aren't shown or approved here (they'd be shared with other "
                "people). Use mcn stack runs and graph_resume() in your own deployment.")


def _all_runs(limit: int = 50):
    """Runs still in memory (running or waiting) first, then finished runs from the log."""
    from mcn.core_engine import agentic
    seen, out = set(), []
    with agentic._RUNS_LOCK:
        live = [r.to_dict() for r in reversed(agentic._RUNS)]
    for entry in live + list(reversed(agentic.read_log())):
        if entry.get("id") in seen:
            continue
        seen.add(entry.get("id"))
        out.append(entry)
        if len(out) >= limit:
            break
    return out


@bp.route("/api/agents", methods=["GET"])
def agents_overview():
    if is_hosted():
        return jsonify({"success": True, "hosted": True, "note": _HOSTED_NOTE, "runs": [], "waiting": [],
                        "metrics": None})
    from mcn.core_engine import agentic
    runs = _all_runs()
    return jsonify({"success": True, "hosted": False,
                    "runs": [{k: v for k, v in r.items() if k != "spans"} for r in runs],
                    "waiting": agentic.waiting_gates(), "metrics": agentic.metrics(runs)})


@bp.route("/api/agents/runs/<run_id>", methods=["GET"])
def agents_trace(run_id):
    if is_hosted():
        return jsonify({"success": False, "error": _HOSTED_NOTE}), 403
    from mcn.core_engine import agentic
    try:
        return jsonify({"success": True, "run": agentic.agent_trace(run_id)})
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 404


@bp.route("/api/agents/waiting/<run_id>", methods=["POST"])
def agents_decide(run_id):
    """Answer a human gate: {approve: true|false, value?: replacement data}."""
    if is_hosted():
        return jsonify({"success": False, "error": _HOSTED_NOTE}), 403
    from mcn.core_engine import agentic
    data = request.get_json(silent=True) or {}
    decision = {"approve": bool(data.get("approve")), "by": "Studio"}
    if "value" in data:
        decision["value"] = data["value"]
    try:
        result = agentic.graph_resume(run_id, decision)
    except ValueError as exc:
        hint = " Press Run so your program defines the graph again, then approve." \
            if "hasn't defined" in str(exc) else ""
        return jsonify({"success": False, "error": str(exc) + hint}), 409
    except Exception as exc:                       # the graph's own code failed after the gate
        return jsonify({"success": False, "error": f"The run failed after the gate: {exc}"}), 500
    return jsonify({"success": True, "status": result["status"], "path": result["path"],
                    "output": agentic._jsonable(result["output"]), "error": result.get("error"),
                    "gate": result.get("gate")})
