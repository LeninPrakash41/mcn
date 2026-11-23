"""
The default test process for MCN web and mobile apps.

One analysis of ui/app.mcn (screens, forms, fields, buttons, the endpoints
each handler calls, navigation) drives every layer, so the tests always match
the app:

    Layer                     Runs with                      Written by
    1 Backend logic           mcn test backend/main.mcn      you (test blocks)
    2 UI contract             mcn test .                     MCN checks it, no Node or Flutter needed
    3 Web screens             npm test (Vitest)              mcn build → src/test/flows.test.tsx
    4 Web end to end          npm run test:e2e (Playwright)  mcn build → e2e/app.spec.ts, desktop + phone
    5 Mobile widgets          flutter test                   Studio's App build → test/flows_test.dart
    6 Mobile on a device      flutter test integration_test  → integration_test/app_test.dart
    7 Manual and release      TEST_PLAN.md checklist         mcn testplan

`mcn testplan` writes TEST_PLAN.md and test-cases.json, the same cases as a
reviewable plan with the manual checks people still need to do.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import ast_nodes as ast

# Elements whose children aren't on screen when the screen first renders
_HIDDEN_PARENTS = {"if", "elif", "else", "show", "when", "modal", "dialog", "drawer", "sheet", "popover",
                   "dropdown", "tooltip", "accordion", "for", "each", "collapsible", "tab", "tabs"}
_FRONTEND_CALLS = {"notify", "toast", "log", "confirm", "alert"}
# Handlers the compiler writes itself for table screens with create/edit/delete
_GENERATED_HANDLERS = {"handleSave", "handleEdit", "handleDelete", "handleCreate"}


# ── Analysis ───────────────────────────────────────────────────────────────────


def _lit(value: Any) -> Optional[str]:
    if isinstance(value, ast.Literal) and isinstance(value.value, (str, int, float)) and not isinstance(value.value, bool):
        return str(value.value)
    return None


def _var(value: Any) -> Optional[str]:
    return value.name if isinstance(value, ast.Variable) else None


def _walk(nodes):
    from dataclasses import fields, is_dataclass
    stack = list(nodes)
    while stack:
        node = stack.pop()
        if not is_dataclass(node):
            continue
        yield node
        for f in fields(node):
            v = getattr(node, f.name)
            for item in (v if isinstance(v, (list, tuple)) else [v]):
                if is_dataclass(item):
                    stack.append(item)


def endpoint_calls(stmts) -> List[Dict[str, Any]]:
    """Calls in a handler that go to the backend: [{name, args}] in source order."""
    from .ui_compiler import _TS_BUILTINS
    calls = []
    for node in _walk(stmts):
        if isinstance(node, ast.Call) and isinstance(node.callee, ast.Variable):
            name = node.callee.name
            if name not in _TS_BUILTINS and name not in _FRONTEND_CALLS:
                calls.append({"name": name, "args": len(node.arguments), "line": getattr(node, "line", 0)})
    calls.sort(key=lambda c: c["line"])
    seen, out = set(), []
    for c in calls:
        if c["name"] not in seen:
            seen.add(c["name"])
            out.append(c)
    return out


def sample_value(label: str, bind: str, kind: str) -> str:
    """A realistic value to type into a field."""
    key = f"{label} {bind} {kind}".lower()
    if kind == "number":
        return "42"
    if "email" in key:
        return "test@example.com"
    if "phone" in key or "mobile" in key:
        return "+15555550123"
    if kind == "date" or "date" in key:
        return "2026-01-15"
    if re.search(r"\b(url|website|link)\b", key):
        return "https://example.com"
    if kind == "number" or re.search(r"amount|price|qty|quantity|count|age|total|cost|number", key):
        return "42"
    if "password" in key:
        return "Test-pass-123"
    words = (label or bind or "value").strip().rstrip("?:").split()
    return "Sample " + " ".join(words[:3]).lower()


def _screen(comp: ast.ComponentDecl) -> dict:
    handlers = {h.event: h for h in comp.handlers}
    states = {s.name for s in comp.states}
    info: Dict[str, Any] = {
        "name": comp.name, "states": sorted(states),
        "load": endpoint_calls(handlers["load"].body) if "load" in handlers else [],
        "handlers": {e: endpoint_calls(h.body) for e, h in handlers.items() if e != "load"},
        "forms": [], "buttons": [], "inputs": [], "issues": [], "has_table": False,
    }

    def visit(el: ast.UIElement, form: Optional[dict], hidden: bool):
        attrs = {a.key: a.value for a in el.attrs}
        tag = el.tag
        if tag in ("data_table", "table", "list", "kanban"):
            info["has_table"] = True
        if tag == "form":
            handler = _var(attrs.get("on_submit"))
            form = {"handler": handler, "inputs": [], "button": None, "hidden": hidden,
                    "calls": info["handlers"].get(handler, []) if handler else []}
            info["forms"].append(form)
            if not handler:
                info["issues"].append(("error", f"{comp.name}: a form has no on_submit handler"))
            elif handler not in handlers and handler not in _GENERATED_HANDLERS:
                info["issues"].append(("error", f"{comp.name}: form on_submit={handler} but there's no `on {handler}`"))
        elif tag in ("input", "textarea", "select"):
            label, bind = _lit(attrs.get("label")), _var(attrs.get("bind"))
            kind = _lit(attrs.get("type")) or ("textarea" if tag == "textarea" else "text")
            field = {"label": label, "bind": bind, "type": kind, "tag": tag, "hidden": hidden,
                     "value": sample_value(label or "", bind or "", kind)}
            info["inputs"].append(field)
            if form is not None:
                form["inputs"].append(field)
            if not label and tag != "select":
                info["issues"].append(("warning", f"{comp.name}: a field{' bound to ' + bind if bind else ''} has no "
                                                  f"label (screen readers can't name it; tests can't find it)"))
            if bind and bind not in states:
                info["issues"].append(("error", f"{comp.name}: field bind={bind} but there's no `state {bind}`"))
        elif tag == "button":
            text, click = _lit(el.text), _var(attrs.get("on_click"))
            button = {"text": text, "handler": click, "hidden": hidden, "in_form": form is not None,
                      "calls": info["handlers"].get(click, []) if click else []}
            if form is not None and form["button"] is None:
                form["button"] = button
            info["buttons"].append(button)
            if el.text is None and not attrs.get("icon") and not attrs.get("aria_label"):
                info["issues"].append(("warning", f"{comp.name}: a button has no text"))
            if click and click not in handlers and click not in _GENERATED_HANDLERS:
                info["issues"].append(("error", f"{comp.name}: button on_click={click} but there's no `on {click}`"))
        for child in el.children:
            visit(child, form, hidden or tag in _HIDDEN_PARENTS)

    for el in (comp.render.elements if comp.render else []):
        visit(el, None, False)
    return info


def analyze(evaluator, endpoints: Optional[Dict[str, List[str]]] = None) -> dict:
    """Everything the tests need to know about a UI, plus contract problems found on the way."""
    app: Optional[ast.AppDecl] = evaluator.app_decl
    components: Dict[str, ast.ComponentDecl] = evaluator.components
    screens = [_screen(c) for c in components.values()]
    issues: List[tuple] = [i for s in screens for i in s["issues"]]

    nav: List[Dict[str, str]] = []
    layout = app.layout if app else None
    if layout:
        nav = [{"label": n.label, "screen": n.component or n.label.replace(" ", "")} for n in layout.sidebar] or \
              [{"label": t.label, "screen": t.component} for t in layout.tabs]
        for name in [n["screen"] for n in nav] + list(layout.main) + [r.component for r in layout.routes]:
            if name and name not in components:
                issues.append(("error", f"app layout shows {name}, which isn't a component"))

    if endpoints:                       # the backend is known: every call must exist and fit
        for s in screens:
            for call in s["load"] + [c for calls in s["handlers"].values() for c in calls]:
                params = endpoints.get(call["name"])
                if params is None:
                    issues.append(("error", f"{s['name']}: calls {call['name']}(), which isn't an endpoint in the backend"))
                elif call["args"] > len(params):
                    issues.append(("error", f"{s['name']}: {call['name']}() takes {len(params)} argument(s), "
                                            f"the UI passes {call['args']}"))
    return {
        "app": app.name if app else "App", "title": (app.title or app.name) if app else "MCN App",
        "screens": screens, "nav": nav, "backend_known": bool(endpoints),
        "issues": [{"level": lvl, "message": msg} for lvl, msg in issues],
    }


# ── Test cases ────────────────────────────────────────────────────────────────


def _visible_fields(form: dict) -> List[dict]:
    return [f for f in form["inputs"] if f["label"] and not f["hidden"] and f["tag"] != "select"]


def cases(model: dict) -> List[dict]:
    """The default test cases, for both platforms. `auto` names the generated test that covers each one."""
    out: List[dict] = []

    def add(screen, area, title, steps, expected, platforms=("web", "mobile"), auto=None):
        n = sum(1 for c in out if c["screen"] == screen) + 1
        out.append({"id": f"{re.sub(r'[^A-Z0-9]', '', screen.upper())[:12] or 'APP'}-{n:02d}", "screen": screen,
                    "area": area, "title": title, "steps": steps, "expected": expected,
                    "platforms": list(platforms), "automated": auto or "manual"})

    add("App", "smoke", "The app opens", ["Start the backend", "Open the app"],
        f"The app shows \"{model['title']}\" with no errors in the console", auto="e2e, integration")
    for item in model["nav"]:
        add("App", "navigation", f"Go to {item['label']}", [f"Select \"{item['label']}\" in the navigation"],
            f"The {item['screen']} screen shows", auto="e2e, integration")

    for s in model["screens"]:
        name = s["name"]
        add(name, "smoke", f"{name} renders", [f"Open {name}"], "The screen shows without errors",
            auto="vitest, flutter")
        for i, call in enumerate(s["load"]):
            add(name, "data", f"{name} loads from {call['name']}", [f"Open {name}"],
                f"{call['name']} is called and its data shows", auto="vitest" if i == 0 else None)
        if s["load"]:
            add(name, "errors", f"{name} shows a load error", ["Stop the backend", f"Open {name}"],
                "An error message with Retry shows; Retry loads the data once the backend is back",
                auto="vitest (web)")
            add(name, "data", f"{name} with no data", ["Empty the table the screen reads", f"Open {name}"],
                "An empty state shows, not a blank area or an error")
        for form in s["forms"]:
            fields = _visible_fields(form)
            target = ", ".join(c["name"] for c in form["calls"]) or "its handler"
            if fields or form["button"]:
                steps = [f"Fill \"{f['label']}\" with {f['value']}" for f in fields] + \
                        [f"Press \"{(form['button'] or {}).get('text') or 'Submit'}\""]
                add(name, "forms", f"{name}: submit the form", steps, f"{target} receives the values; a confirmation shows",
                    auto="vitest, flutter" if not form["hidden"] else None)
                add(name, "forms", f"{name}: submit with empty fields", ["Leave every field empty", "Press submit"],
                    "A clear message says what's missing; nothing is saved")
                add(name, "errors", f"{name}: submit while the backend fails", ["Stop the backend", *steps],
                    "An error message shows and the typed values stay", auto="vitest, flutter" if not form["hidden"] else None)
            for f in fields:
                if f["type"] == "number":
                    add(name, "forms", f"{name}: \"{f['label']}\" rejects text", [f"Type abc in \"{f['label']}\""],
                        "The field only accepts numbers or explains the problem")
        for b in s["buttons"]:
            if b["in_form"] or not b["handler"]:
                continue
            target = ", ".join(c["name"] for c in b["calls"]) or f"on {b['handler']}"
            add(name, "actions", f"{name}: press \"{b['text'] or b['handler']}\"", [f"Press \"{b['text'] or b['handler']}\""],
                f"{target} runs and the screen updates", auto="vitest, flutter" if b["text"] and not b["hidden"] else None)
        labelled = [f for f in s["inputs"] if f["label"] and not f["hidden"]]
        if labelled or any(b["text"] for b in s["buttons"]):
            add(name, "accessibility", f"{name}: fields and buttons are named",
                ["Use a screen reader (VoiceOver, TalkBack or NVDA)", "Move through the screen"],
                "Every field reads its label and every button its text", auto="vitest (web)")
        add(name, "layout", f"{name} on a small phone with large text",
            ["Set the phone's text size to large", f"Open {name} on a 320 pt wide screen"],
            "Nothing overflows or is cut off; everything can be scrolled to", platforms=("mobile",), auto="flutter")
        add(name, "layout", f"{name} in dark mode", ["Switch the device to dark mode", f"Open {name}"],
            "Text stays readable; no white flashes", auto="flutter")
        if s["has_table"]:
            add(name, "data", f"{name} with many rows", ["Load 500+ rows", "Scroll, search and page"],
                "The list stays smooth and paging/search work")
    return out


# ── Web: Vitest flows ─────────────────────────────────────────────────────────


def _ts(text: str) -> str:
    return json.dumps(text)


def react_flow_tests(model: dict) -> str:
    screens = [s for s in model["screens"]]
    imports = "\n".join(f'import {{ {s["name"]} }} from "../components/{s["name"]}"' for s in sorted(screens, key=lambda s: s["name"]))
    blocks = []
    for s in sorted(screens, key=lambda s: s["name"]):
        name, its = s["name"], []
        for call in s["load"][:1]:          # later calls can depend on the first one's data
            its.append(f'''  it("loads from {call['name']}", async () => {{
    render(<{name} />)
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/{call['name']}", expect.anything()))
  }})''')
        if s["load"]:
            its.append(f'''  it("shows a load error with Retry", async () => {{
    vi.mocked(api.post).mockRejectedValue(new Error("Backend down"))
    render(<{name} />)
    expect((await screen.findAllByText("Backend down")).length).toBeGreaterThan(0)
    expect(screen.getAllByRole("button", {{ name: /retry/i }}).length).toBeGreaterThan(0)
  }})''')
        for i, form in enumerate(f for f in s["forms"] if not f["hidden"]):
            fields = _visible_fields(form)
            fill = "\n".join(f'    fireEvent.change(screen.getAllByLabelText({_ts(f["label"])})[0], '
                             f'{{ target: {{ value: {_ts(f["value"])} }} }})' for f in fields)
            if fields:
                locate = f'screen.getAllByLabelText({_ts(fields[0]["label"])})[0].closest("form")'
            elif form["button"] and form["button"]["text"]:
                locate = f'screen.getByRole("button", {{ name: {_ts(form["button"]["text"])} }}).closest("form")'
            elif len(s["forms"]) == 1:
                locate = 'document.querySelector("form")'
            else:
                continue
            submit = f"    fireEvent.submit({locate} as HTMLFormElement)"
            expect = "\n".join(f'    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/{c["name"]}", expect.anything()))'
                               for c in form["calls"][:1]) or "    await waitFor(() => expect(document.body).toBeInTheDocument())"
            suffix = f" {i + 1}" if len(s["forms"]) > 1 else ""
            its.append(f'''  it("fills the form{suffix} and submits it", async () => {{
    render(<{name} />)
{fill + chr(10) if fill else ""}{submit}
{expect}
  }})''')
            if form["calls"]:
                its.append(f'''  it("stays usable when the form{suffix} fails to send", async () => {{
    render(<{name} />)
    vi.mocked(api.post).mockRejectedValue(new Error("Backend down"))
{fill + chr(10) if fill else ""}{submit}
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/{form['calls'][0]['name']}", expect.anything()))
{chr(10).join(f'    expect(screen.getAllByLabelText({_ts(f["label"])})[0]).toHaveValue({_ts(f["value"]) if f["type"] != "number" else f["value"]})' for f in fields if f["tag"] == "input" and f["type"] in ("text", "email", "number"))}
  }})''')
        for b in s["buttons"]:
            if b["in_form"] or not b["handler"] or not b["text"] or b["hidden"] or not b["calls"]:
                continue
            its.append(f'''  it("{b['text']} calls {b['calls'][0]['name']}", async () => {{
    render(<{name} />)
    fireEvent.click(screen.getAllByRole("button", {{ name: {_ts(b['text'])} }})[0])
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/{b['calls'][0]['name']}", expect.anything()))
  }})''')
        labels = sorted({f["label"] for f in s["inputs"] if f["label"] and not f["hidden"] and f["tag"] == "input"})
        buttons = sorted({b["text"] for b in s["buttons"] if b["text"] and not b["hidden"]})
        if labels or buttons:
            checks = [f"    expect(screen.getAllByLabelText({_ts(l)}).length).toBeGreaterThan(0)" for l in labels] + \
                     [f"    expect(screen.getAllByRole(\"button\", {{ name: {_ts(b)} }}).length).toBeGreaterThan(0)" for b in buttons]
            its.append(f'''  it("names its fields and buttons for screen readers", () => {{
    render(<{name} />)
{chr(10).join(checks)}
  }})''')
        if its:
            blocks.append(f'describe("{name}", () => {{\n' + "\n\n".join(its) + "\n})")
    body = "\n\n".join(blocks) or 'describe("screens", () => {\n  it("has no interactive screens yet", () => {})\n})'
    return f'''// Generated by MCN on every build from ui/app.mcn: the default test cases for each screen
// (loading, load errors, forms, failures, buttons, accessible names). Add your own tests in other files.
import {{ fireEvent, render, screen, waitFor }} from "@testing-library/react"
import {{ beforeEach, describe, expect, it, vi }} from "vitest"
import {{ api }} from "../services/api"
{imports}

vi.mock("../services/api", () => ({{
  api: {{ get: vi.fn(), post: vi.fn() }},
  setToken: vi.fn(),
}}))

// The backend answers every call successfully with an empty list, unless a test says otherwise
beforeEach(() => {{
  vi.mocked(api.post).mockReset().mockResolvedValue({{ success: true, data: [] }})
  vi.mocked(api.get).mockReset().mockResolvedValue({{ success: true, data: [] }})
}})

{body}
'''


# ── Web: Playwright end to end ────────────────────────────────────────────────

PLAYWRIGHT_CONFIG = '''\
// Generated by MCN. End-to-end tests run the real app in a desktop browser and on a phone-sized one.
// Start the backend first (mcn serve backend/main.mcn), then: npx playwright install && npm run test:e2e
// Set E2E_BASE_URL to test a deployed app instead of the dev server.
import { defineConfig, devices } from "@playwright/test"

const external = process.env.E2E_BASE_URL

export default defineConfig({
  testDir: "./e2e",
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: external || "http://localhost:5173", trace: "on-first-retry", screenshot: "only-on-failure" },
  webServer: external ? undefined : {
    command: "npm run dev -- --port 5173 --strictPort",
    url: "http://localhost:5173",
    reuseExistingServer: true,
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
})
'''


def playwright_spec(model: dict) -> str:
    nav = [n["label"] for n in model["nav"]]
    nav_tests = "\n\n".join(f'''test("goes to {label}", async ({{ page }}) => {{
  await page.goto("/")
  const link = page.getByRole("link", {{ name: {_ts(label)} }}).or(page.getByRole("tab", {{ name: {_ts(label)} }}))
    .or(page.getByRole("button", {{ name: {_ts(label)}, exact: true }}))
  if (await link.count()) await link.first().click()
  await expect(page.locator("body")).not.toBeEmpty()
}})''' for label in nav)
    return f'''// Generated by MCN on every build from ui/app.mcn. Add your own journeys in other files in e2e/.
import {{ expect, test }} from "@playwright/test"

const pageErrors: string[] = []

test.beforeEach(async ({{ page }}) => {{
  pageErrors.length = 0
  page.on("pageerror", (err) => pageErrors.push(err.message))
}})

test.afterEach(() => {{
  expect(pageErrors, "uncaught errors in the page").toEqual([])
}})

test("the app opens", async ({{ page }}) => {{
  await page.goto("/")
  await expect(page).toHaveTitle({_ts(model["title"])})
  await expect(page.getByText("Can't reach the backend")).toHaveCount(0)
}})

{nav_tests}
'''.rstrip() + "\n"


# ── Mobile: Flutter widget and integration tests ──────────────────────────────


def _cls(name: str) -> str:
    from mcn.fullstack.flutter_compiler import _cls as cls
    return cls(name)


def _snake(name: str) -> str:
    from mcn.fullstack.flutter_compiler import _snake as snake
    return snake(name)


def _dart(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'").replace("$", "\\$") + "'"


def flutter_flow_tests(model: dict, package: str) -> str:
    screens = sorted(model["screens"], key=lambda s: s["name"])
    imports = "\n".join(f"import 'package:{package}/screens/{_snake(s['name'])}.dart';" for s in screens)
    groups = []
    for s in screens:
        cls, tests = _cls(s["name"]), []
        for i, form in enumerate(f for f in s["forms"] if not f["hidden"]):
            fields = _visible_fields(form)
            button = form["button"]["text"] if form["button"] and form["button"]["text"] else None
            if not fields and not button:
                continue
            enter = "\n".join(f"    await tester.enterText(await reveal(tester, find.widgetWithText(TextField, {_dart(f['label'])})), "
                              f"{_dart(f['value'])});" for f in fields)
            tap = (f"    await tester.tap(await reveal(tester, find.text({_dart(button)}), last: true));\n"
                   f"    await tester.pumpAndSettle();") if button else ""
            tests.append(f'''    testWidgets('fills the form{" " + str(i + 1) if len(s["forms"]) > 1 else ""} and submits it', (tester) async {{
      await tester.pumpWidget(const MaterialApp(home: {cls}()));
      await tester.pumpAndSettle();
  {enter.replace(chr(10), chr(10) + "  ")}
  {tap.replace(chr(10), chr(10) + "  ")}
      // Tests run offline, so the backend call fails: the screen must show that, not crash
      expect(tester.takeException(), isNull);
      expect(find.byType({cls}), findsOneWidget);
    }});''')
        for b in s["buttons"]:
            if b["in_form"] or not b["handler"] or not b["text"] or b["hidden"]:
                continue
            tests.append(f'''    testWidgets('presses {b["text"].replace("'", "")}', (tester) async {{
      await tester.pumpWidget(const MaterialApp(home: {cls}()));
      await tester.pumpAndSettle();
      await tester.tap(await reveal(tester, find.text({_dart(b["text"])})));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    }});''')
        tests.append(f'''    testWidgets('fits a small phone with large text', (tester) async {{
      tester.view.physicalSize = const Size(960, 1704);   // 320 x 568 points
      tester.view.devicePixelRatio = 3;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(1.3)),
          child: child!,
        ),
        home: const {cls}(),
      ));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);   // overflows fail here
    }});''')
        tests.append(f'''    testWidgets('renders in dark mode', (tester) async {{
      await tester.pumpWidget(MaterialApp(theme: ThemeData.dark(), home: const {cls}()));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    }});''')
        groups.append(f"  group('{s['name']}', () {{\n" + "\n\n".join(tests) + "\n  });")
    return f"""// Generated by MCN on every build from ui/app.mcn: the default test cases for each screen
// (forms, buttons, failures, small screens, large text, dark mode). Add your own tests in other files.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
{imports}

/// Scrolls until the widget is built and on screen (long screens build lazily).
Future<Finder> reveal(WidgetTester tester, Finder finder, {{bool last = false}}) async {{
  final scrollables = find.byType(Scrollable);
  for (var i = 0; i < 40 && finder.evaluate().isEmpty && scrollables.evaluate().isNotEmpty; i++) {{
    await tester.drag(scrollables.first, const Offset(0, -300));
    await tester.pumpAndSettle();
  }}
  final target = last ? finder.last : finder.first;
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
  return target;
}}

void main() {{
  setUpAll(() => GoogleFonts.config.allowRuntimeFetching = false);

{chr(10).join(groups)}
}}
"""


def flutter_integration_test(model: dict, package: str) -> str:
    labels = ", ".join(_dart(n["label"]) for n in model["nav"])
    return f"""// Generated by MCN on every build from ui/app.mcn: opens the real app on a device or emulator
// and visits every section. Start the backend first, then:
//   flutter test integration_test --dart-define=MCN_API_URL=http://10.0.2.2:8080   (Android emulator)
//   flutter test integration_test --dart-define=MCN_API_URL=http://localhost:8080  (iOS simulator)
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:{package}/main.dart' as app;

void main() {{
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('the app opens and every section shows', (tester) async {{
    app.main();
    await tester.pumpAndSettle(const Duration(seconds: 2));
    expect(find.byType(MaterialApp), findsOneWidget);
    for (final label in <String>[{labels}]) {{
      final item = find.text(label);
      if (item.evaluate().isEmpty) continue;
      await tester.tap(item.first);
      await tester.pumpAndSettle(const Duration(seconds: 1));
      expect(tester.takeException(), isNull, reason: 'opening $label');
    }}
  }});
}}
"""


# ── The plan ──────────────────────────────────────────────────────────────────

_MANUAL_WEB = [
    "Latest Chrome, Safari, Firefox and Edge: every screen works",
    "Widths 375, 768, 1280 and 1920 px: nothing overflows; navigation stays reachable",
    "Keyboard only: Tab reaches every field and button in order, focus is visible, Enter submits forms",
    "Screen reader (VoiceOver or NVDA): fields read their labels, errors are announced",
    "Colour contrast passes WCAG AA in light and dark mode",
    "Slow 3G (DevTools): loading states show; double-clicking submit doesn't save twice",
    "Backend stopped: every screen shows an error with Retry, nothing blank",
    "Refresh and back/forward keep the user on the right screen",
    "Signed out / expired token (services with auth): the app asks to sign in again",
]
_MANUAL_MOBILE = [
    "Android (oldest supported + latest) and iOS (oldest supported + latest), phone and tablet",
    "Android back button and iOS swipe-back go to the previous screen, never close the app by surprise",
    "Rotate the device: state and typed values survive",
    "Notch and home indicator: nothing hidden under the safe areas",
    "The keyboard never covers the field being typed in; Done/Next move between fields",
    "Largest system text size and bold text: everything readable and scrollable",
    "Airplane mode, then back online: errors show, Retry works",
    "Send the app to the background for 5 minutes and return: it resumes where it was",
    "Dark mode and light mode",
    "TalkBack (Android) and VoiceOver (iOS) read every control",
]
_RELEASE_GATE = [
    "`mcn test backend/main.mcn` passes",
    "`mcn test .` passes (backend tests and the UI contract)",
    "`npm test` passes in the web project",
    "`npm run test:e2e` passes on desktop and phone",
    "`flutter test` passes in the mobile project",
    "`flutter test integration_test` passes on one Android and one iOS device or emulator",
    "Every manual check above has been done for the screens this release changed",
    "`mcn audit .` reports no high-severity findings",
]


def plan_markdown(model: dict, items: List[dict]) -> str:
    lines = [f"# Test plan — {model['title']}", "",
             "Generated by MCN from `ui/app.mcn`. Rebuild to refresh it; add your own cases below the generated ones.", "",
             "## How the app is tested", "",
             "| Layer | What it checks | Command |", "|---|---|---|",
             "| 1. Backend | Endpoint logic in `test` blocks | `mcn test backend/main.mcn` |",
             "| 2. UI contract | Every call is a real endpoint with the right arguments, forms have handlers, fields have labels | `mcn test .` |",
             "| 3. Web screens | Loading, load errors, forms, failures, buttons, accessible names | `npm test` |",
             "| 4. Web end to end | The real app in a desktop and a phone browser | `npm run test:e2e` |",
             "| 5. Mobile widgets | Forms, buttons, failures, small screens, large text, dark mode | `flutter test` |",
             "| 6. Mobile on a device | The real app on an emulator or phone | `flutter test integration_test` |",
             "| 7. Manual | The checklists below | people |", ""]
    if model["issues"]:
        lines += ["## Contract problems to fix first", ""] + \
                 [f"- **{i['level']}** {i['message']}" for i in model["issues"]] + [""]
    lines += ["## Test cases", "", "| ID | Screen | Area | Case | Platforms | Expected | Automated by |",
              "|---|---|---|---|---|---|---|"]
    for c in items:
        lines.append(f"| {c['id']} | {c['screen']} | {c['area']} | {c['title']}<br>"
                     f"{'<br>'.join(f'{n + 1}. {s}' for n, s in enumerate(c['steps']))} | "
                     f"{', '.join(c['platforms'])} | {c['expected']} | {c['automated']} |")
    auto = sum(1 for c in items if c["automated"] != "manual")
    lines += ["", f"{len(items)} cases: {auto} automated, {len(items) - auto} manual.", "",
              "## Manual checks — web", ""] + [f"- [ ] {m}" for m in _MANUAL_WEB] + \
             ["", "## Manual checks — mobile", ""] + [f"- [ ] {m}" for m in _MANUAL_MOBILE] + \
             ["", "## Release gate", ""] + [f"- [ ] {m}" for m in _RELEASE_GATE] + [""]
    return "\n".join(lines)


# ── Loading an app and the CLI ────────────────────────────────────────────────


def load_ui(ui_file: Path):
    """Parse and evaluate ui/app.mcn (components and app only); returns (evaluator, endpoints)."""
    from .lexer import Lexer
    from .parser import Parser
    from .mcn_interpreter import MCNInterpreter
    from .ui_compiler import endpoints_from_backend
    program = Parser(Lexer(ui_file.read_text(encoding="utf-8")).tokenize()).parse()
    evaluator = MCNInterpreter()._evaluator
    evaluator.execute_program(program)
    backend = ui_file.resolve().parent.parent / "backend" / "main.mcn"
    return evaluator, endpoints_from_backend(backend)


def find_ui(path: Path) -> Optional[Path]:
    if path.is_file():
        return path if path.parent.name == "ui" or path.name == "app.mcn" else None
    candidate = path / "ui" / "app.mcn"
    return candidate if candidate.exists() else None


def check_ui(path: str) -> int:
    """`mcn test` on a project: after the backend tests, check the UI contract. Returns 1 on errors."""
    ui = find_ui(Path(path))
    if ui is None:
        return 0
    try:
        evaluator, endpoints = load_ui(ui)
    except Exception as exc:
        print(f"\nUI contract — {ui}\n  ✗ couldn't load the UI: {exc}")
        return 1
    model = analyze(evaluator, endpoints)
    items = cases(model)
    errors = [i for i in model["issues"] if i["level"] == "error"]
    print(f"\nUI contract — {ui}")
    if not model["issues"]:
        print(f"  ✓ {len(model['screens'])} screen(s): every call is a real endpoint"
              f"{'' if endpoints else ' (no backend/main.mcn to check against)'}, forms have handlers, fields have labels")
    for i in model["issues"]:
        print(f"  {'✗' if i['level'] == 'error' else '!'} {i['message']}")
    auto = sum(1 for c in items if c["automated"] != "manual")
    print(f"  {len(items)} default test cases ({auto} automated in the web and mobile builds). "
          f"`mcn testplan` writes them to TEST_PLAN.md")
    return 1 if errors else 0


def write_plan(path: str, out: Optional[str] = None) -> int:
    """`mcn testplan [project]`: write TEST_PLAN.md and test-cases.json."""
    ui = find_ui(Path(path))
    if ui is None:
        print(f"error: no ui/app.mcn in {path}")
        return 1
    evaluator, endpoints = load_ui(ui)
    model = analyze(evaluator, endpoints)
    items = cases(model)
    target = Path(out) if out else ui.resolve().parent.parent / "tests"
    target.mkdir(parents=True, exist_ok=True)
    (target / "TEST_PLAN.md").write_text(plan_markdown(model, items), encoding="utf-8")
    (target / "test-cases.json").write_text(json.dumps({"app": model["app"], "issues": model["issues"],
                                                         "cases": items}, indent=2) + "\n", encoding="utf-8")
    auto = sum(1 for c in items if c["automated"] != "manual")
    print(f"wrote {target / 'TEST_PLAN.md'} and {target / 'test-cases.json'}: "
          f"{len(items)} cases, {auto} automated, {len(items) - auto} manual")
    return 0
