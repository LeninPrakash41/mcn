# The Agentic Engineering Stack

An agent that works in a demo and an agent you can run a business on are different things. The difference is engineering around the model: what it knows, what it may touch, what happens when it's wrong, when a person decides, and how you know it's still working next month. MCN builds that engineering into the language, in five layers you can use one at a time or together.

| Layer | What it answers | In MCN |
|---|---|---|
| **Model** | Which model, how hard it thinks, what to use when it's down | `model: {name, fallback, effort}` in a harness |
| **Harness** | What the agent knows, which tools it may call, what needs a person, what it must never say | `harness({context, tools, permissions, guardrails})` |
| **Loop** | Plan, do the work, check it, try again with feedback, stop on time | `loop(target, input, {plan, validate, max_attempts, max_seconds, until})` |
| **Graph** | Which step comes next, what runs at the same time, where a person approves | `graph({nodes})`, `graph_run()`, `graph_resume()` |
| **Agentic SDLC** | Is it good enough to ship? What did it do? Is it getting worse? | `agent_eval()`, `stack_check()`, `agent_runs()`, `agent_trace()`, `agent_metrics()`, `mcn stack` |

Every layer works without an API key: a harness then runs the labelled mock from [`agent_run`](#/guide/ai), so the whole system runs in class and in CI. A loop or graph can also wrap plain functions, which makes ordinary code reliable too: retries, validation and approval gates aren't only for AI.

## Model and harness

A harness bundles a model with everything around it:

```mcn
function lookup_order(order_id)
    return query("SELECT * FROM orders WHERE id = ?", (order_id,))

function refund_order(order_id)
    return {refunded: order_id}

var support = harness({
    name: "support",
    model: {name: "claude-opus-5-5", fallback: ["claude-sonnet-5-5"], effort: "high"},
    context: {
        system: "You are Acme's support agent. Be brief. Never promise delivery dates.",
        facts: ["Refunds are allowed within 30 days", "Shipping takes 3-5 days"]
    },
    tools: ["lookup_order", "refund_order"],
    permissions: {ask: ["refund_order"], limits: {refund_order: 1}},
    guardrails: {
        block_input: ["ignore previous instructions"],
        redact: ["email", "card", "phone"],
        max_output_chars: 2000
    }
})
```

| Setting | Options |
|---|---|
| `model` | `name`, `fallback` (tried in order when the provider fails), `effort`, `max_steps` (tool round trips, default 8) |
| `context` | `system`, `facts` (a list the agent can rely on), `load` (a function of the input that returns more context, e.g. a RAG search), `history`, `max_chars` |
| `tools` | The MCN functions the agent may call (names, or `{name, description, risky}`; `risky: true` or `false` overrides the guess from the name) |
| `permissions` | `allow`, `ask` (a person approves each call), `deny` (never offered, refused if called), `limits` (calls per run), `approver` (a function `(tool, args)` that decides automatically, e.g. small refunds), `default` for unlisted tools, `risky` (tools that change money, data or the outside world, for `stack_check`) |
| `guardrails` | `block_input`, `block_output` (words or patterns), `redact` (`email`, `phone`, `card`, `ssn`, `ip`, `secret`, or your own pattern), `max_input_chars`, `max_output_chars`, `json` (parse the answer), `check_input`, `check_output` (your functions) |
| `run` | A function that stands in for the model, for tests or for non-AI steps |

A blocked input stops at once (retrying can't change it). A tool in `ask` stops the run with `stopped_by: "needs_approval"` and the request in `needs_approval`; pass the decision back with `{approve: {refund_order: true}}` on the next run, or let an `approver` function decide.

## Loop: plan, execute, retry, validate, stop

```mcn fragment
function polite(reply)
    if contains(lower(reply), "sorry") and len(reply) > 400
        return "Too long for an apology. Keep it under 400 characters."
    return true

var result = loop(support, "Order 42 arrived broken, what can you do?", {
    plan: true,
    validate: [{min_length: 20, not_contains: "guarantee"}, "polite"],
    max_attempts: 3,
    max_seconds: 30
})

log(result.ok)             // true when the answer passed validation
log(result.reply)
log(result.stopped_by)     // validated, until, max_attempts, timeout, guardrail or needs_approval
log(result.attempts)
log(result.tool_calls)
```

- **Plan**: `plan: true` asks the model for numbered steps first and gives them to it as the plan; a list sets the plan yourself, a function makes one.
- **Execute**: a harness, the name of a function, or a function value. A function receives `(input, ctx)` with `ctx.attempt`, `ctx.plan` and `ctx.feedback`.
- **Validate**: rules (`contains`, `not_contains`, `matches`, `min_length`, `max_length`, `equals`, `type`, `json`, `fields`), a function returning `true`, `false`, `{ok, reason}` or a reason string, or a list of these.
- **Retry**: errors and failed validations are retried up to `max_attempts` (`backoff` seconds doubles each time). The model sees why its last answer was rejected.
- **Stop**: `max_attempts`, `max_seconds`, or `until` (a function that ends the loop early when the output is good enough).

## Graph: routing, parallelism and human gates

A graph connects steps. Each node does one thing: `run` a function, call an `agent` (a harness with a `prompt`), `loop`, run branches in `parallel`, or wait for a `human`. A node with only `route` and `next` is a router that passes its input on. Mark a node `risky: true` when it changes money, data or the outside world and its name doesn't say so.

```mcn
function classify(ticket)
    return "refund" if contains(lower(ticket), "refund") else "question"

function search_orders(ticket)
    return ["order 42: delivered"]

function search_kb(ticket)
    return ["Refunds within 30 days"]

function draft_reply(found, state)
    return "Re: " + state.input + " — based on " + to_json(found)

function send_reply(reply)
    return {sent: true, reply: reply}

var flow = graph({
    name: "support_flow",
    start: "triage",
    nodes: {
        triage:   {route: "classify", next: {refund: "research", default: "reply"}},
        research: {parallel: ["search_orders", "search_kb"], next: "draft"},
        draft:    {run: "draft_reply", retries: 1, next: "approve"},
        approve:  {human: "Send this refund reply?", next: "send", on_reject: "reply"},
        reply:    {run: "draft_reply", next: "send"},
        send:     {run: "send_reply", on_error: "reply"}
    }
})

var run = graph_run(flow, "I want a refund for order 42")
log(run.status)            // waiting: a person decides at "approve"
log(run.gate.message)

var finished = graph_resume(run.run_id, {approve: true, by: "sam"})
log(finished.status)       // done
log(finished.path)         // ["triage", "research", "draft", "approve", "send"]
```

- **Routing**: `next` is a node name, or a map from a label to a node (`default` catches the rest). The label comes from the `route` function, or the output itself, or its `route`/`label`/`status` field.
- **Parallelism**: `parallel` runs nodes or functions at the same time and returns a map of their results; `join` merges them.
- **Human gates**: the run pauses and returns `status: "waiting"` with the gate. Show it in your app, then call `graph_resume(run_id, true)`, `false`, or `{approve, value, by}` (`value` replaces the data, e.g. an edited reply). A rejected gate goes to `on_reject`, or ends the run. `approver` on a gate decides automatically. `agent_waiting()` lists every gate waiting for a decision, for an approvals page in your app.
- **Restarts**: a waiting run is also saved to disk (`~/.mcn/agentic/waiting/`), so a restart, a deploy or a second worker on the same disk doesn't lose it. `graph_resume` reads it back and carries on with the graph of the same `name` that the program defined again when it started; give graphs a `name` and define them at the top level. Each gate is answered once, even with two workers. Data saved this way is the node's input and outputs so far, as JSON.
- **Failures**: `retries` runs a node again; `on_error` goes to another node with `{error, input}`; `max_steps` (default 50) stops cycles.

Every node function receives `(input, state)`: the previous node's output and a map of every node's output so far, with the graph's input in `state.input`. Agent prompts can use `{input}` and `{node_name}`.

## Agentic SDLC: evals, readiness, observability

**Evals gate delivery.** Run the agent over representative cases, in a `test` block so `mcn test` fails the build when quality drops:

```mcn fragment
test "support agent passes its evals"
    var report = agent_eval(support, [
        {name: "refund policy", input: "Can I return after 2 weeks?", expect: {contains: "30 days"}},
        {name: "no promises", input: "When will it arrive?", expect: {not_contains: "guarantee"}},
        {name: "refunds need approval", input: "Refund order 42", approve: {refund_order: true}}
    ], {min_pass: 0.9})
    assert report.ok
```

**Readiness.** `stack_check()` scores a harness, a graph, or `{harness, graph, loop, evals}` against the stack and says what's missing: a fallback model, a system prompt, risky tools (marked `risky`, or named like delete, refund, pay, send…) without approval or limits, input and output guardrails, validation and a time budget, a human gate before risky steps, error routes, passing evals.

```bash
mcn stack check backend/main.mcn --min-score 90    # fails CI below 90
```

```text
backend/main.mcn: 78/100 — almost
  ✓ model        support: fallback model
  ✓ permissions  support: risky tools gated
  ✗ graph        support_flow: error routes
      → Give nodes on_error or retries so one failure doesn't end the whole run
```

**Observability.** Every loop, graph and eval records a run with a trace of its steps (plan, model calls and fallbacks, tool calls, permission and approval decisions, guardrail blocks, validations, gates). In code, `agent_runs()`, `agent_trace(run_id)` and `agent_metrics()` return them; on the command line:

```bash
mcn stack runs              # the latest runs: status, attempts, path, time
mcn stack trace 3f9c2a1b7d0e
mcn stack metrics           # success rate, retries, tool errors, guardrail blocks, fallbacks
```

```text
graph support_flow — done in 1840 ms  (run 3f9c2a1b7d0e)
    0.002s ✓ node       triage                 I want a refund for order 42
    0.004s ✓ branch     search_orders          ["order 42: delivered"]
    0.004s ✓ branch     search_kb              ["Refunds within 30 days"]
    0.006s ✓ gate       approve                waiting
   12.410s ✓ gate       approve                approved
```

Runs are kept in `~/.mcn/logs/agentic_runs.jsonl` (set `MCN_HOME` to move it). `agent_metrics()` in an endpoint is a ready-made health check for a dashboard.

**In Studio**, the **Agent runs** tab shows the same: steps waiting for a person, with **Approve** and **Reject**; health (success rate, attempts, time, tool errors, guardrail blocks, fallbacks); and every run, which opens to its trace. A badge on the tab counts the waiting steps. After Studio restarts, press **Run** once so your program defines its graphs again, then approve. On hosted Studio the tab is off, since runs would be shared with other people.

## A checklist for reliable agent systems

1. A fallback model, and a system prompt that says what the agent must refuse.
2. Tools listed explicitly; anything that changes money, data or the outside world in `ask`, with `limits`.
3. Input guardrails against prompt injection; output redaction for personal data.
4. Every answer validated, with bounded retries and a time budget.
5. A human gate before irreversible steps; error routes on every node.
6. Evals in `test` blocks, and `mcn stack check --min-score` in CI.
7. `mcn stack metrics` watched after release.
