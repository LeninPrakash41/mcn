"""
The default test process for web and mobile apps: one analysis of ui/app.mcn drives the
UI contract check (`mcn test .`), the generated Vitest, Playwright, Flutter widget and
integration tests, and the test plan (`mcn testplan`).
"""
import contextlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcn.core_engine import ui_testing  # noqa: E402
from mcn.core_engine.project_init import _BACKEND, _UI  # noqa: E402

TEMPLATES = ROOT / "mcn" / "web-playground" / "playground_server" / "templates"


def make_project(tmp_path: Path, ui: str = None, backend: str = None) -> Path:
    (tmp_path / "ui").mkdir()
    (tmp_path / "backend").mkdir()
    (tmp_path / "ui" / "app.mcn").write_text(ui or _UI.format(title="Tasks", app_name="Tasks"))
    (tmp_path / "backend" / "main.mcn").write_text(backend or _BACKEND.format(title="Tasks"))
    return tmp_path


def model_for(project: Path) -> dict:
    ev, eps = ui_testing.load_ui(project / "ui" / "app.mcn")
    return ui_testing.analyze(ev, eps)


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


def test_analysis_of_the_starter_app(tmp_path):
    model = model_for(make_project(tmp_path))
    assert model["issues"] == [] and model["backend_known"]
    screens = {s["name"]: s for s in model["screens"]}
    form = screens["AddTask"]["forms"][0]
    assert form["handler"] == "submit" and [c["name"] for c in form["calls"]] == ["add_task"]
    assert form["inputs"][0]["label"] == "What needs doing?" and form["button"]["text"] == "Add"
    assert [c["name"] for c in screens["TaskList"]["load"]] == ["list_tasks"]
    assert [n["label"] for n in model["nav"]] == ["Add", "Tasks"]


def test_cases_cover_both_platforms(tmp_path):
    items = ui_testing.cases(model_for(make_project(tmp_path)))
    areas = {c["area"] for c in items}
    assert {"smoke", "navigation", "forms", "errors", "data", "accessibility", "layout"} <= areas
    assert any(c["platforms"] == ["mobile"] for c in items)
    assert len({c["id"] for c in items}) == len(items)
    assert any(c["automated"] == "manual" for c in items) and any("vitest" in c["automated"] for c in items)


def test_contract_errors_are_found(tmp_path):
    ui = '''
component Broken
    state name = ""
    on save
        var r = add_tsk(name, 1, 2)
    render
        form on_submit=missing
            input bind=nme label="Name"
            input bind=name
        button "Save" on_click=save

app Broken
    layout
        tabs
            tab "Main" Broken
            tab "Gone" Ghost
'''
    project = make_project(tmp_path, ui=ui)
    messages = " | ".join(i["message"] for i in model_for(project)["issues"])
    assert "add_tsk(), which isn't an endpoint" in messages
    assert "on_submit=missing but there's no `on missing`" in messages
    assert "bind=nme but there's no `state nme`" in messages
    assert "has no label" in messages
    assert "Ghost, which isn't a component" in messages
    code, out = quiet(ui_testing.check_ui, str(project))
    assert code == 1 and "✗" in out


def test_check_ui_passes_and_skips_backend_files(tmp_path):
    project = make_project(tmp_path)
    code, out = quiet(ui_testing.check_ui, str(project))
    assert code == 0 and "every call is a real endpoint" in out
    assert quiet(ui_testing.check_ui, str(project / "backend" / "main.mcn"))[0] == 0


def test_generated_web_tests(tmp_path):
    model = model_for(make_project(tmp_path))
    flows = ui_testing.react_flow_tests(model)
    assert 'fireEvent.change(screen.getAllByLabelText("What needs doing?")[0]' in flows
    assert 'toHaveBeenCalledWith("/add_task", expect.anything())' in flows
    assert 'toHaveBeenCalledWith("/list_tasks", expect.anything())' in flows
    assert "mockRejectedValue(new Error(\"Backend down\"))" in flows
    spec = ui_testing.playwright_spec(model)
    assert 'toHaveTitle("Tasks")' in spec and 'test("goes to Tasks"' in spec
    assert '"Pixel 7"' in ui_testing.PLAYWRIGHT_CONFIG


def test_generated_mobile_tests(tmp_path):
    model = model_for(make_project(tmp_path))
    flows = ui_testing.flutter_flow_tests(model, "my_app")
    assert "import 'package:my_app/screens/add_task.dart';" in flows
    assert "find.widgetWithText(TextField, 'What needs doing?')" in flows
    assert "TextScaler.linear(1.3)" in flows and "ThemeData.dark()" in flows
    integration = ui_testing.flutter_integration_test(model, "my_app")
    assert "IntegrationTestWidgetsFlutterBinding.ensureInitialized()" in integration and "'Tasks'" in integration


def test_build_writes_the_test_process(tmp_path):
    from mcn.core_engine.mcn_cli import _cmd_build
    from mcn.fullstack.flutter_compiler import FlutterCompiler
    project = make_project(tmp_path)
    code, _ = quiet(_cmd_build, str(project / "ui" / "app.mcn"), str(project / "frontend"))
    assert code == 0
    fe = project / "frontend"
    for rel in ("src/test/flows.test.tsx", "e2e/app.spec.ts", "playwright.config.ts", "TEST_PLAN.md",
                "src/lib/utils.ts"):
        assert (fe / rel).exists(), rel
    pkg = json.loads((fe / "package.json").read_text())
    assert pkg["scripts"]["test:e2e"] == "playwright test" and "@playwright/test" in pkg["devDependencies"]
    assert '"e2e/**"' in (fe / "vite.config.ts").read_text()
    # A labelled field is tied to its label, so screen readers and getByLabelText find it
    add_task = (fe / "src" / "components" / "AddTask.tsx").read_text()
    assert 'htmlFor="addtask-title"' in add_task and 'id="addtask-title"' in add_task

    ev, eps = ui_testing.load_ui(project / "ui" / "app.mcn")
    FlutterCompiler(eps).compile(ev, project / "mobile", "tasks_app")
    mobile = project / "mobile"
    assert (mobile / "test" / "flows_test.dart").exists()
    assert (mobile / "integration_test" / "app_test.dart").exists()
    assert "integration_test:\n    sdk: flutter" in (mobile / "pubspec.yaml").read_text()


def test_testplan_command(tmp_path):
    project = make_project(tmp_path)
    code, out = quiet(ui_testing.write_plan, str(project))
    assert code == 0 and "automated" in out
    plan = (project / "tests" / "TEST_PLAN.md").read_text()
    assert "## Manual checks — mobile" in plan and "## Release gate" in plan and "| ADDTASK-02 |" in plan
    data = json.loads((project / "tests" / "test-cases.json").read_text())
    assert data["app"] == "Tasks" and data["cases"]


def test_every_template_analyses_cleanly():
    for ui in sorted(TEMPLATES.glob("*/ui/app.mcn")):
        ev, eps = ui_testing.load_ui(ui)
        model = ui_testing.analyze(ev, eps)
        errors = [i["message"] for i in model["issues"] if i["level"] == "error"]
        assert errors == [], f"{ui.parent.parent.name}: {errors}"
        ui_testing.react_flow_tests(model)
        ui_testing.flutter_flow_tests(model, "app")
        assert ui_testing.cases(model)
