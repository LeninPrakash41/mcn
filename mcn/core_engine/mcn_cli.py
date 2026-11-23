#!/usr/bin/env python3
import sys
import os
import argparse
import json
from pathlib import Path

# Handle both direct execution and module import
try:
    from .mcn_interpreter import MCNInterpreter
    from .mcn_logger import log_step, log_error, mcn_logger
    from .mcn_project_manager import mcn_project_manager
    from .mcn_frontend import mcn_frontend
except ImportError:
    # Direct execution fallback
    import sys
    import os

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mcn_interpreter import MCNInterpreter
    from mcn_logger import log_step, log_error, mcn_logger
    from mcn_project_manager import mcn_project_manager
    from mcn_frontend import mcn_frontend


class MCNREPL:
    def __init__(self):
        self.interpreter = MCNInterpreter()
        self.history = []

    def run(self):
        print("MCN (Macincode Scripting Language) REPL v1.0")
        print("Type 'exit' to quit, 'help' for commands")
        print("-" * 40)

        while True:
            try:
                line = input("mcn> ").strip()

                if line == "exit":
                    break
                elif line == "help":
                    self._show_help()
                elif line == "vars":
                    self._show_variables()
                elif line == "clear":
                    os.system("cls" if os.name == "nt" else "clear")
                elif line == "history":
                    self._show_history()
                elif line:
                    self.history.append(line)
                    result = self.interpreter.execute(line)
                    if result is not None:
                        print(f"=> {result}")

            except KeyboardInterrupt:
                print("\nUse 'exit' to quit")
            except Exception as e:
                print(f"Error: {e}")

    def _show_help(self):
        help_text = """
MCN Commands:
  exit      - Exit REPL
  help      - Show this help
  vars      - Show all variables
  clear     - Clear screen
  history   - Show command history

MCN Syntax:
  var name = "value"           - Variable declaration
  if condition                 - Conditional statement
  log("message")              - Print to console
  trigger("url", {data})      - API call
  query("SELECT * FROM table") - Database query
  ai("prompt")                - AI text generation
        """
        print(help_text)

    def _show_variables(self):
        if self.interpreter.variables:
            print("Variables:")
            from .display import literal
            for name, value in self.interpreter.variables.items():
                print(f"  {name} = {literal(value)}")
        else:
            print("No variables defined")

    def _show_history(self):
        if self.history:
            print("Command History:")
            for i, cmd in enumerate(self.history, 1):
                print(f"  {i}: {cmd}")
        else:
            print("No command history")


def _mcn_version() -> str:
    try:
        from mcn.version import __version__
        return __version__
    except ImportError:
        return "dev"


def install_vscode_extension() -> int:
    """Install the .vsix bundled with this MCN version via `code --install-extension`."""
    import shutil, subprocess
    ext_dir = Path(__file__).resolve().parent.parent / "studio" / "vscode-mcn"
    vsix = sorted(ext_dir.glob("mcn-vscode-*.vsix"))
    if not vsix:
        print(f"error: no packaged extension in {ext_dir}")
        return 1
    code = shutil.which("code") or shutil.which("code-insiders") or shutil.which("cursor")
    if not code:
        print("The `code` command isn't on your PATH. In VS Code run 'Shell Command: Install code command in PATH',")
        print(f"or install manually: Extensions view → … → Install from VSIX → {vsix[-1]}")
        return 1
    return subprocess.call([code, "--install-extension", str(vsix[-1]), "--force"])


def check_file(filepath: str, strict: bool = False, as_json: bool = False) -> int:
    """
    Static-check a MCN script without executing it.

    Reports syntax errors and names that are never defined (the same problems
    `mcn run` would hit), then type errors and suspicious patterns.

    Exit codes:
      0  — no issues (or only warnings when --strict is NOT set)
      1  — at least one ERROR found (or any issue when --strict IS set)
    """
    try:
        from .diagnostics import check, render, Diagnostic
        from .type_checker import check_source, Severity
    except ImportError:
        from diagnostics import check, render, Diagnostic
        from type_checker import check_source, Severity

    if not os.path.exists(filepath):
        print(f"error: file not found: '{filepath}'")
        return 1

    with open(filepath, "r", encoding="utf-8") as f:
        code = f.read()

    diags = check(code)
    if not any(d.kind == "Syntax error" for d in diags):
        for issue in check_source(code, strict=strict):
            is_error = issue.severity == Severity.ERROR
            diags.append(Diagnostic(
                kind="Type error" if is_error else "Warning", message=issue.message,
                line=issue.line, col=issue.col, severity="error" if is_error else "warning",
            ))
    diags.sort(key=lambda d: (d.line, d.col))

    if as_json:
        print(json.dumps({"file": filepath, "diagnostics": [d.to_dict() for d in diags]}))
    elif not diags:
        print(f"ok  {filepath}")
    else:
        for d in diags:
            print(f"{filepath}:{d.line}:{d.col}")
            print(render(d, code) + "\n")

    errors   = sum(d.severity == "error" for d in diags)
    warnings = len(diags) - errors
    total = errors + (warnings if strict else 0)
    if diags and not as_json:
        summary = []
        if errors:   summary.append(f"{errors} error(s)")
        if warnings: summary.append(f"{warnings} warning(s)")
        print(f"{'FAIL' if total else 'PASS'}  {', '.join(summary)}")

    return 1 if total else 0


def run_file(filepath: str):
    """Execute MCN script from file"""
    if not os.path.exists(filepath):
        print(f"Error: File '{filepath}' not found")
        return 1

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            code = f.read()

        interpreter = MCNInterpreter()
        result = interpreter.execute(code, filepath, quiet=False)

        if result is not None:
            print(f"Script result: {result}")

        return 0
    except Exception as e:
        # The interpreter's message already shows the line, a caret and a hint
        print(str(e), file=sys.stderr)
        return 1


def init_project(name: str) -> int:
    """Create a new full-stack MCN project (see project_init.py)."""
    try:
        from .project_init import init_project as _init
    except ImportError:
        from project_init import init_project as _init
    return _init(name)


def validate_project(path: str = ".") -> int:
    """Check every .mcn file in a project."""
    try:
        from .project_init import validate_project as _validate
    except ImportError:
        from project_init import validate_project as _validate
    return _validate(path)


def add_frontend(framework: str, path: str = "."):
    """Add frontend integration to existing project"""
    try:
        project_path = Path(path)

        # Detect existing endpoints
        endpoints = []
        mcn_files = list(project_path.glob("**/*.mcn"))

        for mcn_file in mcn_files:
            name = mcn_file.stem
            endpoints.append({"name": name, "path": f"/{name}", "method": "POST"})

        if not endpoints:
            endpoints = [{"name": "main", "path": "/main", "method": "POST"}]

        # Setup frontend
        frontend_dir = project_path / "frontend"
        frontend_dir.mkdir(exist_ok=True)

        mcn_frontend.project_path = frontend_dir
        config = mcn_frontend.create_frontend_config(framework, endpoints)

        print(f"Added {framework} frontend integration")
        print(f"API client: {config['client_file']}")
        print(f"Environment: {config['env_file']}")

        return 0
    except Exception as e:
        log_error("FRONTEND_ADD_ERROR", f"Failed to add frontend: {e}")
        return 1


def show_logs(log_type: str = "all"):
    """Show MCN logs"""
    try:
        logs_dir = mcn_logger.log_dir
        if not logs_dir.exists():
            print("No logs directory found")
            return 1

        log_files = {
            "errors": logs_dir / "mcn_errors.log",
            "debug": logs_dir / "mcn_debug.log",
            "all": None,
        }

        if log_type == "all":
            for name, file_path in log_files.items():
                if name != "all" and file_path and file_path.exists():
                    print(f"\n=== {name.upper()} LOGS ===")
                    with open(file_path, "r") as f:
                        print(f.read()[-2000:])  # Last 2000 chars
        else:
            file_path = log_files.get(log_type)
            if file_path and file_path.exists():
                with open(file_path, "r") as f:
                    print(f.read())
            else:
                print(f"Log file not found: {log_type}")
                return 1

        return 0
    except Exception as e:
        log_error("LOGS_SHOW_ERROR", f"Failed to show logs: {e}")
        return 1


def _cmd_build(mcn_file: str, out_dir: str) -> int:
    """
    mcn build <file> [--out <dir>]

    Parses the MCN file, collects all component/app declarations via the
    evaluator, then runs the UICompiler to emit a React + shadcn/ui project.
    """
    from pathlib import Path
    src = Path(mcn_file)
    if not src.exists():
        print(f"Error: file not found: {mcn_file}")
        return 1

    out = Path(out_dir)

    try:
        from .lexer       import Lexer
        from .parser      import Parser
        from .evaluator   import Evaluator
        from .ui_compiler import UICompiler
        from .mcn_interpreter import MCNInterpreter
    except ImportError:
        from lexer       import Lexer
        from parser      import Parser
        from evaluator   import Evaluator
        from ui_compiler import UICompiler
        from mcn_interpreter import MCNInterpreter

    code = src.read_text(encoding="utf-8")

    # Parse
    tokens  = Lexer(code).tokenize()
    program = Parser(tokens).parse()

    # Run evaluator — registers components/app but doesn't serve
    interp    = MCNInterpreter()
    evaluator = interp._evaluator
    evaluator.execute_program(program)

    n_components = len(evaluator.components)
    has_app      = evaluator.app_decl is not None

    if n_components == 0 and not has_app:
        print(f"No component or app declarations found in {mcn_file}")
        return 1

    app_name = evaluator.app_decl.name if has_app else "App"
    print(f"\nBuilding: {app_name}")
    print(f"Components: {', '.join(evaluator.components) or 'none'}")
    print(f"Output:    {out}/\n")

    # A backend next to the UI (ui/app.mcn → backend/main.mcn) gives exact endpoint parameters
    try:
        from .ui_compiler import endpoints_from_backend
    except ImportError:
        from ui_compiler import endpoints_from_backend
    backend = Path(mcn_file).resolve().parent.parent / "backend" / "main.mcn"
    compiler = UICompiler(output_dir=out, endpoints=endpoints_from_backend(backend))
    compiler.compile(evaluator)

    print(f"\n✓ Frontend generated in {out}/")
    print(f"\nNext steps:")
    print(f"  cd {out}")
    print(f"  npm install")
    print(f"  npm run dev")
    return 0


_MCN_CONFIG_PATH = Path.home() / ".mcn" / "config.json"


def _load_config() -> dict:
    if _MCN_CONFIG_PATH.exists():
        import json as _json
        try:
            return _json.loads(_MCN_CONFIG_PATH.read_text())
        except Exception:
            pass
    return {}


def _save_config(data: dict) -> None:
    import json as _json
    _MCN_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _MCN_CONFIG_PATH.write_text(_json.dumps(data, indent=2))


def _cmd_config(args) -> int:
    """mcn config set <key> <value>  |  mcn config get <key>  |  mcn config show"""
    cfg = _load_config()

    if args.config_action == "set":
        cfg[args.key] = args.value
        _save_config(cfg)
        print(f"Saved: {args.key} = {'*' * len(args.value)}")
        return 0

    elif args.config_action == "get":
        val = cfg.get(args.key)
        if val is None:
            print(f"Not set: {args.key}")
            return 1
        # Mask secret-looking values
        if "key" in args.key.lower() or "secret" in args.key.lower():
            print(f"{args.key} = {val[:8]}{'*' * max(0, len(val) - 8)}")
        else:
            print(f"{args.key} = {val}")
        return 0

    elif args.config_action == "show":
        if not cfg:
            print("No configuration saved. Use `mcn config set <key> <value>`.")
            return 0
        for k, v in cfg.items():
            is_secret = "key" in k.lower() or "secret" in k.lower()
            masked = v[:4] + "*" * max(4, len(v) - 4) if is_secret else v
            print(f"  {k} = {masked}")
        return 0

    print(f"Unknown config action: {args.config_action}")
    return 1


def _agent_model(args):
    """The model for MCN's agents from --provider/--model/--api-key/--base-url, config or env; None after printing why."""
    from mcn.ai.llm import ModelError, describe, get_provider
    try:
        model = get_provider(getattr(args, "provider", None), getattr(args, "model", None),
                             getattr(args, "api_key", None), getattr(args, "base_url", None))
    except ModelError as exc:
        print(f"Error: {exc}")
        return None
    print(f"Using {describe(model)}")
    return model


def _cmd_generate_team(args, model) -> int:
    """mcn generate --team: plan, design, build and check the app with the agent team."""
    from mcn.ai.agent_team import AgentTeam
    names = {"researcher": "Researcher", "architect": "Architect", "designer": "Designer",
             "builder": "Builder", "qa": "QA lead"}

    def emit(ev):
        if ev.get("type") == "agent":
            mark = {"working": "…", "done": "✓", "failed": "✗"}.get(ev["status"], "·")
            line = f"{mark} {names.get(ev['role'], ev['role'])}"
            if ev.get("summary"):
                line += f": {ev['summary']}"
            print(line)
            for fix in ev.get("fixes") or []:
                print(f"    - {fix}")
        elif ev.get("type") == "module":
            mark = {"working": "…", "done": "✓", "failed": "✗"}.get(ev["status"], "·")
            print(f"    {mark} module {ev['name']}" + (f": {ev['summary']}" if ev.get("summary") else ""))
        elif ev.get("type") == "token" and not args.quiet:
            pass                                # the builder's code is long; the files are the result

    if args.research and not model.supports_web_search:
        print(f"(The researcher works without web search: {model.name} doesn't offer it to agents)")
    team = AgentTeam(provider=model, emit=emit, web_research=args.research)
    try:
        result = team.run(args.description, args.out)
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
    out = Path(args.out)
    print(f"\nWrote {out / 'backend' / 'main.mcn'} and {out / 'ui' / 'app.mcn'}")
    if result.get("modules"):
        print(f"Built as {len(result['modules'])} modules in parallel: {', '.join(result['modules'])}")
    if result["verdict"] != "pass":
        print("QA still had notes after two rounds of fixes; review them above.")
    if getattr(args, "build", False):
        return _cmd_build(str(out / "ui" / "app.mcn"), str(out / "frontend"))
    return 0


def _print_patch(result: dict) -> None:
    print(f"Patch {result['patch']} ({result['status']})")
    if result.get("diff"):
        print(result["diff"].rstrip())
    for problem in result.get("parse_errors") or []:
        print(f"  doesn't parse: {problem}")


def _print_validation(v: dict) -> None:
    print(("✓ Valid" if v["ok"] else "✗ Not valid") + f": changes {', '.join(v['changed']) or 'nothing'}")
    for key, label in (("parse_errors", "Parse error"), ("type_errors", "Type error"), ("map_errors", "Error"),
                       ("new_issues", "New problem"), ("outside_module", "Outside the module"),
                       ("warnings", "Warning")):
        for item in v.get(key) or []:
            print(f"  {label}: {item}")
    for kind, ids in (v.get("affects") or {}).items():
        print(f"  Affects {kind}: {', '.join(ids)}")
    for item in v.get("fixed_issues") or []:
        print(f"  Fixes: {item}")
    if v.get("untested"):
        print(f"  No test covers: {', '.join(v['untested'])}")


def _print_tests(t: dict) -> None:
    print(("✓" if t["ok"] else "✗") + f" {t['passed']} of {t['total']} test(s) passed")
    for f in t["failed"]:
        print(f"  ✗ {f['test']} ({f['file']}): {f['error']}")


def _cmd_msg(args) -> int:
    """mcn msg apply | build: from an MCN Semantic Graph back to source, or to a built app."""
    from . import msg as msg_mod
    if args.msg_action not in ("apply", "build"):
        print("Usage: mcn msg {apply|build} <file.json>   (make one with: mcn describe --msg > app.msg.json)")
        return 1
    try:
        raw = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        graph = json.loads(raw)
    except (OSError, ValueError) as exc:
        print(f"error: can't read the MSG: {exc}")
        return 1
    try:
        if args.msg_action == "apply":
            result = msg_mod.write_back(graph, args.dir, force=args.force, dry_run=args.dry_run)
            if result["conflicts"]:
                print("Not written: these files changed after the MSG was made: " + ", ".join(result["conflicts"]))
                print("Make a new MSG (mcn describe --msg), or use --force to overwrite them.")
                return 1
            verb = "Would write" if args.dry_run else "Wrote"
            print(f"{verb}: {', '.join(result['written'])}" if result["written"] else "Nothing changed.")
            return 0
        import tempfile
        with tempfile.TemporaryDirectory(prefix="mcn_msg_") as folder:
            files = msg_mod.materialise(graph, folder)
            ui = next((f for f in files if f.endswith("ui/app.mcn")), None) or next(
                (f for f in files if f.startswith("ui/")), None)
            if not ui:
                print("error: the MSG has no UI file (ui/app.mcn) to build")
                return 1
            return _cmd_build(str(Path(folder) / ui), args.out)
    except (ValueError, SyntaxError) as exc:
        print(f"error: {exc}")
        return 1


def _cmd_op(args) -> int:
    """mcn op <operation>: the agent interface from the command line."""
    from .agent_interface import InterfaceError, Workspace
    try:
        ws = Workspace(args.dir)
        a = list(args.args)
        need = lambda what: a[0] if a else (_ for _ in ()).throw(InterfaceError(f"Give {what}"))

        def source() -> str:
            if not args.source:
                raise InterfaceError("Give the new code with --source FILE (or --source - to read it from input)")
            return sys.stdin.read() if args.source == "-" else Path(args.source).read_text(encoding="utf-8")

        op = args.operation
        if op == "inspect":
            result = ws.inspect()
        elif op == "find":
            result = ws.find(" ".join(a) or need("something to find"), args.kind)
        elif op == "explain":
            result = ws.explain(need("a name or id"))
        elif op == "create":
            result = ws.create(need("a kind (endpoint, function, component, table...)"), source(), module=args.module,
                               service=args.service, nav=args.nav, patch=args.patch, reason=args.reason)
        elif op == "modify":
            result = ws.modify(need("a name or id"), source(), patch=args.patch, reason=args.reason)
        elif op == "remove":
            result = ws.remove(need("a name or id"), patch=args.patch, reason=args.reason)
        elif op == "validate":
            result = ws.validate(need("a patch id"), strict=args.strict)
        elif op == "test":
            result = ws.test(a[0] if a else None)
        elif op == "execute":
            result = ws.execute(need("a patch id"), approved=args.yes, require_tests=not args.skip_tests)
        elif op == "show":
            result = ws.show(need("a patch id"))
        else:
            result = ws.patches()
    except InterfaceError as exc:
        print(json.dumps({"error": str(exc)}) if args.json else f"error: {exc}")
        return 1
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    elif op == "inspect":
        from .app_map import build_map, render_map
        print(render_map(build_map(ws.root)))
    elif op == "find":
        for hit in result:
            print(f"{hit['id']}  {hit['file']}:{hit['line']}" + (f"  (module {hit['module']})" if hit["module"] else ""))
        if not result:
            print("Nothing found.")
    elif op == "explain":
        print(result["text"])
    elif op in ("create", "modify", "remove"):
        _print_patch(result)
    elif op == "validate":
        _print_validation(result)
    elif op == "test":
        _print_tests(result)
    elif op == "execute":
        print(f"Applied patch {result['patch']} to {', '.join(result['files'])}")
    elif op == "show":
        print(f"Patch {result['patch']} ({result['status']}): {result['reason']}")
        print(result["diff"].rstrip())
    else:
        for p in result:
            print(f"{p['patch']}  {p['status']:<9}  {p['reason'] or '; '.join(p['operations'])}")
        if not result:
            print("No patches yet.")
    if op == "validate":
        return 0 if result["ok"] else 1
    if op == "test":
        return 0 if result["ok"] else 1
    return 0


def _cmd_change(args) -> int:
    """mcn change "<request>": an AI agent changes the app through the agent interface; you approve the patch."""
    from .agent_interface import InterfaceError, Workspace
    model = _agent_model(args)
    if model is None:
        return 1
    from mcn.ai.change_agent import ChangeAgent

    def emit(ev):
        if ev["type"] == "operation":
            detail = ev["input"].get("target") or ev["input"].get("query") or ev["input"].get("kind") or ""
            print(f"… {ev['name']} {detail}".rstrip())
        elif ev["type"] == "result" and ev.get("error"):
            print(f"    {ev['error']}")

    agent = ChangeAgent(provider=model, emit=emit)
    try:
        result = agent.run(args.request, args.dir)
    except Exception as exc:
        print(f"Error: {exc}")
        return 1
    print()
    if result["summary"]:
        print(result["summary"])
    if not result["patch"]:
        print("\nNo change was made.")
        return 1
    ws = Workspace(args.dir)
    try:
        patch = ws.show(result["patch"])
    except InterfaceError as exc:
        print(f"error: {exc}")
        return 1
    print(f"\nPatch {patch['patch']}:")
    print(patch["diff"].rstrip())
    print()
    validation = ws.validate(patch["patch"])
    _print_validation(validation)
    tests = ws.test(patch["patch"])
    _print_tests(tests)
    if not validation["ok"] or not tests["ok"]:
        print(f"\nNot applied. Look at it with: mcn op show {patch['patch']}")
        return 1
    if not args.yes:
        try:
            answer = input("\nApply this change? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print(f"Not applied. Apply it later with: mcn op execute {patch['patch']} --yes")
            return 0
    applied = ws.execute(patch["patch"], approved=True)
    print(f"Applied to {', '.join(applied['files'])}.")
    return 0


def _cmd_generate(args) -> int:
    """
    mcn generate "<description>" [--out <dir>] [--port N] [--build] [--model M] [--api-key K] [--quiet]

    Uses the MCNAgent to turn a natural-language description into a full
    MCN application (backend/main.mcn + ui/app.mcn), validates both files,
    and optionally compiles the React frontend.

    The model: --provider/--model/--api-key/--base-url, then ~/.mcn/config.json
    (ai_provider, ai_model, api_key...), then environment variables (see mcn.ai.llm).
    """
    model = _agent_model(args)
    if model is None:
        return 1

    try:
        # Import from sibling package — works whether run as module or installed
        try:
            from mcn.ai.mcn_agent import MCNAgent
        except ImportError:
            # Fallback when running from within core_engine directory directly
            sys.path.insert(0, str(Path(__file__).parent.parent))
            from ai.mcn_agent import MCNAgent
    except ImportError as exc:
        print(f"Error: app generation isn't available in this installation ({exc}).")
        print("       Run: mcn upgrade")
        return 1

    if getattr(args, "team", False):
        return _cmd_generate_team(args, model)

    agent = MCNAgent(provider=model)
    verbose = not args.quiet

    if getattr(args, "build", False):
        result = agent.generate_and_build(
            description=args.description,
            output_dir=args.out,
            port=args.port,
            verbose=verbose,
        )
        build_rc = result.get("build_result", {}).get("returncode", 0)
        return 0 if build_rc == 0 else 1
    else:
        result = agent.generate(
            description=args.description,
            output_dir=args.out,
            port=args.port,
            verbose=verbose,
        )
        return 0


def _cmd_install(args) -> int:
    """mcn install [package] [--path dir] [--name name]"""
    try:
        from .mcn_packages import get_registry, _BUNDLED, PackageNotFoundError
    except ImportError:
        from mcn_packages import get_registry, _BUNDLED, PackageNotFoundError

    registry = get_registry()

    if args.path:
        # Install from local path
        pkg_name = registry.install_from_path(args.path, package_name=getattr(args, "name", None))
        print(f"✓ Installed '{pkg_name}' from {args.path}")
        print(f"  Use it in MCN:  use \"{pkg_name}\"")
        return 0

    if not args.package:
        print("Usage: mcn install <package>  OR  mcn install --path ./my_package")
        print(f"\nBuilt-in packages (no install needed):")
        for name in sorted(_BUNDLED.keys()):
            print(f"  {name}")
        return 1

    # Try loading it to validate it exists
    try:
        fns = registry.load(args.package)
        print(f"✓ Package '{args.package}' is available ({len(fns)} exports: {', '.join(sorted(fns.keys()))})")
        print(f"  Use it in MCN:  use \"{args.package}\"")
        return 0
    except PackageNotFoundError as e:
        print(f"✗ {e}")
        return 1


def _cmd_packages(args) -> int:
    """mcn packages {list|info|remove}"""
    try:
        from .mcn_packages import get_registry, _REGISTRY_DIR
    except ImportError:
        from mcn_packages import get_registry, _REGISTRY_DIR

    action = getattr(args, "pkg_action", None) or "list"
    registry = get_registry()

    if action == "list":
        pkgs = registry.installed_packages()
        print(f"{'NAME':<30}  {'VERSION':<10}  {'SOURCE'}")
        print("-" * 70)
        for p in pkgs:
            print(f"{p['name']:<30}  {p['version']:<10}  {p.get('source','bundled')}")
        print(f"\n{len(pkgs)} packages. Registry: {_REGISTRY_DIR}")
        return 0

    if action == "info":
        try:
            fns = registry.load(args.package)
            print(f"Package: {args.package}")
            print(f"Exports ({len(fns)}):")
            for name, fn in sorted(fns.items()):
                doc = (fn.__doc__ or "").strip().split("\n")[0]
                print(f"  {name:<28} {doc}")
            return 0
        except Exception as e:
            print(f"✗ {e}")
            return 1

    if action == "remove":
        import shutil as _shutil
        pkg_dir = _REGISTRY_DIR / args.package
        if pkg_dir.exists():
            _shutil.rmtree(pkg_dir)
            print(f"✓ Removed '{args.package}'")
            return 0
        print(f"✗ Package '{args.package}' not found in registry")
        return 1

    print(f"Unknown action '{action}'. Use: list, info, remove")
    return 1


def _cmd_deploy(args) -> int:
    """mcn deploy [workspace] [--target zip|docker|cloud] [--name app-name] [--out dir]"""
    try:
        from .mcn_deployer import deploy_workspace
    except ImportError:
        from mcn_deployer import deploy_workspace  # type: ignore

    workspace = Path(args.workspace).resolve()
    if not workspace.exists():
        print(f"Error: workspace not found: {workspace}")
        return 1

    if args.target == "vercel":
        from .vercel_deploy import DeployError, deploy, stage
        try:
            if args.stage_only:
                out = stage(workspace, args.name)
                print(f"✓ Vercel project written to {out}\n  Deploy it with `vercel deploy` there, or push it to a Git repo connected to Vercel.")
                return 0
            result = deploy(workspace, args.name, prod=args.prod)
        except DeployError as exc:
            print(f"Deploy failed: {exc}")
            return 1
        print(f"\n✓ Live at {result['url']}\n  Web app: {result['url']}\n  API:     {result['url']}/api/<endpoint>")
        return 0

    if args.target in ("aws", "cloudflare"):
        from . import container_deploy
        from .vercel_deploy import DeployError
        try:
            if args.stage_only:
                out = container_deploy.stage(workspace, args.name, args.target)
                print(f"✓ Project written to {out}")
                return 0
            if args.target == "aws":
                result = container_deploy.deploy_aws(workspace, args.name, region=args.region)
            else:
                result = container_deploy.deploy_cloudflare(workspace, args.name)
        except DeployError as exc:
            print(f"Deploy failed: {exc}")
            return 1
        where = f" in {result['region']}" if result.get("region") else ""
        if result.get("url"):
            print(f"\n✓ Deployed{where}: {result['url']}\n  Web app: {result['url']}\n  API:     {result['url']}/api/<endpoint>")
        else:
            print(f"\n✓ Deployed{where}. Wrangler printed the address above.")
        if args.target == "aws":
            print("  App Runner takes a few minutes to start the first version.")
        return 0

    print(f"Packaging '{args.name}' from {workspace} (target: {args.target})...")

    try:
        result = deploy_workspace(workspace, app_name=args.name, target=args.target)
    except Exception as exc:
        print(f"Deploy failed: {exc}")
        return 1

    # Write zip to --out directory
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{args.name}.zip"
    zip_path.write_bytes(result["zip_bytes"])

    print(f"\nPackage:  {zip_path}  ({len(result['zip_bytes']) // 1024} KB)")
    print(f"Files:    {len(result['files_included'])} included")
    print(f"\nTo deploy with Docker:")
    print(f"  {result['docker_cmd']}")
    if result.get("cloud_url"):
        print(f"\nCloud URL: {result['cloud_url']}")
    else:
        print(f"\nTip: set MCN_DEPLOY_URL to push directly to your cloud.")
    return 0


def _cmd_new_package(args) -> int:
    """mcn new-package <name> [--path dir] [--author x] [--description y]"""
    try:
        from .mcn_packages import get_registry
    except ImportError:
        from mcn_packages import get_registry

    dest = Path(args.path) / args.name.replace("/", "_")
    registry = get_registry()
    pkg_dir  = registry.scaffold_package(
        str(dest), args.name,
        author=getattr(args, "author", ""),
        description=getattr(args, "description", ""),
    )
    print(f"✓ Package scaffold created: {pkg_dir}")
    print(f"\nFiles created:")
    for f in sorted(Path(pkg_dir).iterdir()):
        print(f"  {f.name}")
    print(f"\nNext steps:")
    print(f"  1. Edit {pkg_dir}/index.py  (or index.mcn)")
    print(f"  2. mcn install --path {pkg_dir}")
    print(f"  3. Use in MCN:  use \"{args.name}\"")
    return 0


def _cmd_agent(args) -> int:
    """Agent toolkit CLI commands for LLMs and autonomous coding agents."""
    try:
        from .agent_toolkit import (
            verify_agent_code,
            generate_repair_prompt,
            get_agent_scaffold,
            explain_syntax,
        )
    except ImportError:
        from agent_toolkit import (
            verify_agent_code,
            generate_repair_prompt,
            get_agent_scaffold,
            explain_syntax,
        )

    sub = getattr(args, "agent_subcommand", None)
    if sub == "verify":
        target = getattr(args, "file", None)
        if not target:
            print("Error: Specify a file path or code string to verify.")
            return 1

        if os.path.exists(target):
            with open(target, "r", encoding="utf-8") as f:
                code = f.read()
        else:
            code = target

        result = verify_agent_code(code)
        if getattr(args, "json", False):
            print(json.dumps(result, indent=2))
        else:
            status = "PASS" if result["valid"] else "FAIL"
            print(f"Agent Verification: {status} ({result['issues_count']} issue(s))")
            for iss in result.get("issues", []):
                print(f"  [{iss['stage'].upper()}] Line {iss['line']}:{iss['col']} ({iss['severity']}): {iss['message']}")
                if iss.get("code_context"):
                    print(f"    Code: {iss['code_context'].strip()}")
                if iss.get("fix_suggestion"):
                    print(f"    Fix:  {iss['fix_suggestion']}")
        return 0 if result["valid"] else 1

    elif sub == "repair":
        target = getattr(args, "file", None)
        if not target:
            print("Error: Specify a file path or code string to repair.")
            return 1

        if os.path.exists(target):
            with open(target, "r", encoding="utf-8") as f:
                code = f.read()
        else:
            code = target

        prompt = generate_repair_prompt(code)
        print(prompt)
        return 0

    elif sub == "scaffold":
        template = getattr(args, "template", "sales_calendar") or "sales_calendar"
        print(get_agent_scaffold(template))
        return 0

    elif sub == "explain":
        query = getattr(args, "query", "")
        info = explain_syntax(query)
        print(json.dumps(info, indent=2))
        return 0
    else:
        print("Usage: mcn agent {verify|repair|scaffold|explain} [options]")
        return 1


def _model_options(parser) -> None:
    """--provider/--model/--api-key/--base-url: which model MCN's agents use (any model with tool calling)."""
    parser.add_argument("--provider", default=None,
                        help="anthropic, openai, gemini, openrouter, ollama or compatible (default: config, env, "
                             "or whichever API key is set)")
    parser.add_argument("--model", default=None, help="Model name (default: the provider's, or ai_model in config)")
    parser.add_argument("--api-key", dest="api_key", default=None, help="API key for the provider")
    parser.add_argument("--base-url", dest="base_url", default=None,
                        help="For an OpenAI-compatible server: its address, e.g. http://localhost:8000/v1")


def main():
    parser = argparse.ArgumentParser(
        description="MCN (Macincode Scripting Language) CLI v2.0"
    )

    # Subcommands
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Agent command
    agent_parser = subparsers.add_parser("agent", help="LLM and coding agent validation and repair tools")
    agent_sub = agent_parser.add_subparsers(dest="agent_subcommand", help="Agent action")

    verify_p = agent_sub.add_parser("verify", help="Verify MCN code through Lexer, Parser, Type Checker, and Linter")
    verify_p.add_argument("file", help="File to verify (or raw code string)")
    verify_p.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    repair_p = agent_sub.add_parser("repair", help="Generate an LLM self-healing repair prompt for broken MCN code")
    repair_p.add_argument("file", help="File containing broken MCN code")

    scaffold_p = agent_sub.add_parser("scaffold", help="Get verified MCN scaffold template")
    scaffold_p.add_argument("template", nargs="?", default="sales_calendar", help="Template name (sales_calendar, crm, ai_triage, rest_service)")

    explain_p = agent_sub.add_parser("explain", help="Get exact syntax rules and grammar for MCN features")
    explain_p.add_argument("query", help="Feature or keyword to explain (e.g. var, function, db, ai, ui, service)")

    # Run command (default)
    run_parser = subparsers.add_parser("run", help="Run MCN script")
    run_parser.add_argument("file", help="MCN script file to execute")
    run_parser.add_argument(
        "--serve", action="store_true", help="Serve script as API endpoint"
    )
    run_parser.add_argument("--host", default="127.0.0.1", help="Server host")
    run_parser.add_argument("--port", type=int, default=8000, help="Server port")

    # Init command
    init_parser = subparsers.add_parser("init", help="Create a new full-stack MCN project")
    init_parser.add_argument("name", help="Project directory to create")

    # Validate command
    validate_parser = subparsers.add_parser(
        "validate", help="Check every .mcn file in a project for errors"
    )
    validate_parser.add_argument("--path", default=".", help="Project path to validate")

    # Add-frontend command
    frontend_parser = subparsers.add_parser(
        "add-frontend", help="Add frontend integration"
    )
    frontend_parser.add_argument(
        "framework",
        choices=["react", "vue", "angular", "vanilla"],
        help="Frontend framework",
    )
    frontend_parser.add_argument("--path", default=".", help="Project path")

    # Logs command
    logs_parser = subparsers.add_parser("logs", help="Show MCN logs")
    logs_parser.add_argument(
        "--type",
        choices=["errors", "debug", "all"],
        default="all",
        help="Log type to show",
    )

    # Check command
    check_parser = subparsers.add_parser(
        "check", help="Static type-check a MCN script without running it"
    )
    check_parser.add_argument("file", help="MCN script file to check")
    check_parser.add_argument(
        "--strict", action="store_true",
        help="Treat warnings as errors and require a type on every endpoint parameter"
    )
    check_parser.add_argument(
        "--json", action="store_true",
        help="Print diagnostics as JSON (for editors and CI)"
    )

    # IoT hardware tools
    from .iot_cli import add_parser as _add_iot_parser
    _add_iot_parser(subparsers)
    from .stack_cli import add_parser as _add_stack_parser
    _add_stack_parser(subparsers)

    # Audit command
    audit_parser = subparsers.add_parser(
        "audit", help="Scan MCN code for security problems (SQL injection, secrets, open services)"
    )
    audit_parser.add_argument("path", nargs="?", default=".", help="MCN file or folder (default: this folder)")
    audit_parser.add_argument("--json", action="store_true", help="Print findings as JSON (for CI)")
    audit_parser.add_argument("--fail-on", choices=["high", "medium", "low"], default="medium",
                              help="Lowest severity that makes the command fail (default: medium)")

    # Test command
    test_parser = subparsers.add_parser(
        "test", help="Run test blocks in MCN scripts"
    )
    test_parser.add_argument(
        "path", help="MCN script file or directory to test"
    )
    test_parser.add_argument(
        "--verbose", "-v", action="store_true", help="Verbose output"
    )

    testplan_parser = subparsers.add_parser(
        "testplan", help="Write the default web and mobile test cases to tests/TEST_PLAN.md and tests/test-cases.json"
    )
    testplan_parser.add_argument("path", nargs="?", default=".", help="Project folder or ui/app.mcn (default: here)")
    testplan_parser.add_argument("--out", help="Folder to write into (default: the project's tests/)")

    # Fmt command
    fmt_parser = subparsers.add_parser(
        "fmt", help="Format MCN source code"
    )
    fmt_parser.add_argument(
        "path", help="MCN script file or directory to format"
    )
    fmt_parser.add_argument(
        "--write", "-w", action="store_true",
        help="Rewrite file(s) in place (default: print to stdout)"
    )
    fmt_parser.add_argument(
        "--check", action="store_true",
        help="Exit 1 if any file needs formatting (CI mode)"
    )

    # REPL command
    repl_parser = subparsers.add_parser("repl", help="Start interactive REPL")

    # Build command — compile MCN component/app blocks → React + shadcn frontend
    build_parser = subparsers.add_parser(
        "build", help="Compile MCN UI components to React + shadcn/ui"
    )
    build_parser.add_argument(
        "file", help="MCN source file containing component/app declarations"
    )
    build_parser.add_argument(
        "--out", default="frontend",
        help="Output directory for generated React project (default: frontend/)"
    )

    # Generate command — AI agent: natural language → MCN → React app
    gen_parser = subparsers.add_parser(
        "generate", aliases=["gen"],
        help="Generate a full MCN app from a natural-language description (requires ANTHROPIC_API_KEY)"
    )
    gen_parser.add_argument(
        "description",
        help="Natural-language description of the app to build"
    )
    gen_parser.add_argument(
        "--out", default=".",
        help="Output directory (default: current directory)"
    )
    gen_parser.add_argument(
        "--port", type=int, default=8080,
        help="Backend server port (default: 8080)"
    )
    gen_parser.add_argument(
        "--build", action="store_true",
        help="Also run `mcn build` on the generated UI after writing files"
    )
    _model_options(gen_parser)
    gen_parser.add_argument(
        "--quiet", "-q", action="store_true",
        help="Suppress streaming output"
    )
    gen_parser.add_argument(
        "--team", action="store_true",
        help="Use the agent team: a researcher, architect, designer, builder and QA lead plan, build and test the app"
    )
    gen_parser.add_argument(
        "--no-research", dest="research", action="store_false",
        help="With --team: skip the researcher's web search"
    )

    # Config command — store Claude API key and other settings
    config_parser = subparsers.add_parser(
        "config", help="Get or set MCN configuration (e.g. Claude API key)"
    )
    config_sub = config_parser.add_subparsers(dest="config_action")

    cfg_set = config_sub.add_parser("set", help="Set a config value")
    cfg_set.add_argument("key",   help="Config key   (e.g. api_key)")
    cfg_set.add_argument("value", help="Config value (e.g. sk-ant-...)")

    cfg_get = config_sub.add_parser("get", help="Get a config value")
    cfg_get.add_argument("key", help="Config key to retrieve")

    config_sub.add_parser("show", help="Show all saved config values")

    # ── Package commands ────────────────────────────────────────────────────────
    install_parser = subparsers.add_parser("install", help="Install a MCN package")
    install_parser.add_argument("package", nargs="?", help="Package name (e.g. stripe, accenture/healthcare)")
    install_parser.add_argument("--path", help="Install from a local directory path")
    install_parser.add_argument("--name", help="Override package name when installing from path")

    pkg_parser = subparsers.add_parser("packages", help="Manage installed packages")
    pkg_sub = pkg_parser.add_subparsers(dest="pkg_action")
    pkg_sub.add_parser("list", help="List installed packages")
    pkg_info = pkg_sub.add_parser("info", help="Show package details")
    pkg_info.add_argument("package", help="Package name")
    pkg_rm = pkg_sub.add_parser("remove", help="Remove an installed package")
    pkg_rm.add_argument("package", help="Package name")

    newpkg_parser = subparsers.add_parser("new-package", help="Scaffold a new MCN package")
    newpkg_parser.add_argument("name", help="Package name (e.g. myorg/crm)")
    newpkg_parser.add_argument("--path", default=".", help="Directory to create package in")
    newpkg_parser.add_argument("--author", default="", help="Package author")
    newpkg_parser.add_argument("--description", default="", help="Package description")

    # Deploy command
    deploy_parser = subparsers.add_parser("deploy", help="Package and deploy an MCN workspace")
    deploy_parser.add_argument(
        "workspace", nargs="?", default=".",
        help="Workspace path (default: current directory)"
    )
    deploy_parser.add_argument(
        "--target", choices=["zip", "docker", "vercel", "aws", "cloudflare", "cloud"], default="zip",
        help="zip (default), docker, vercel, aws (App Runner), cloudflare (Containers), or cloud (needs MCN_DEPLOY_URL)"
    )
    deploy_parser.add_argument("--region", help="aws: the region to run in, e.g. eu-west-1 (default: AWS_REGION, else us-east-1)")
    deploy_parser.add_argument("--prod", action="store_true", help="vercel: deploy to production, not a preview URL")
    deploy_parser.add_argument("--stage-only", action="store_true",
                               help="vercel, aws, cloudflare: write the project to .mcn/deploy/ without uploading")
    deploy_parser.add_argument(
        "--name", default="mcn-app",
        help="Application name used for the package and Docker image (default: mcn-app)"
    )
    deploy_parser.add_argument(
        "--out", default=".",
        help="Output directory for the generated zip (default: current directory)"
    )

    # Serve command
    serve_parser = subparsers.add_parser("serve", help="Serve an MCN service as an HTTP API")
    serve_parser.add_argument("target", nargs="?", help="MCN file (or folder of files) to serve")
    serve_parser.add_argument("--dir", help="Directory containing MCN scripts")
    serve_parser.add_argument("--file", help="Single MCN script to serve")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Server host (default: 127.0.0.1)")
    serve_parser.add_argument("--port", type=int, default=None, help="Server port (default: the service's `port`, else 8080)")
    serve_parser.add_argument("--postman", action="store_true", help="Also write a Postman collection to postman_exports/")

    # Playground / Studio / Web IDE command
    playground_parser = subparsers.add_parser("studio", aliases=["playground", "ide"], help="Open MCN Studio, the browser IDE")
    playground_parser.add_argument("dir", nargs="?", help="Project folder to open (default: Studio's own workspace in ~/.mcn/playground)")
    playground_parser.add_argument("--port", type=int, default=5003, help="Port to listen on (default: 5003)")
    playground_parser.add_argument("--host", default="127.0.0.1", help="Host to bind to (default: 127.0.0.1, this machine only)")
    playground_parser.add_argument("--hosted", action="store_true",
                                   help="Run as a shared, multi-user Studio: everyone signs in, admins manage users")

    # Account (sign in to an MCN account server from this computer)
    login_parser = subparsers.add_parser("login", help="Sign in to your MCN account from this computer")
    login_parser.add_argument("--url", help="Account server (default: account_url from `mcn config`, or MCN_ACCOUNT_URL)")
    login_parser.add_argument("--no-browser", action="store_true", help="Print the link instead of opening the browser")
    subparsers.add_parser("logout", help="Sign this computer out of your MCN account")
    subparsers.add_parser("whoami", help="Show which MCN account this computer is signed in to")

    describe_parser = subparsers.add_parser("describe", help="Map the app: tables, endpoints, screens and how they connect")
    describe_parser.add_argument("path", nargs="?", default=".", help="Project folder or .mcn file (default: .)")
    describe_parser.add_argument("--json", action="store_true", help="The full map as JSON, for AI agents and tools")
    describe_parser.add_argument("--strict", action="store_true", help="Exit with code 1 when the map finds issues")
    describe_parser.add_argument("--msg", action="store_true",
                                 help="The MCN Semantic Graph: the map plus every file's syntax tree and source, as JSON")
    describe_parser.add_argument("--no-ast", action="store_true", help="With --msg: leave out syntax trees and source")
    describe_parser.add_argument("--msg-schema", action="store_true", help="Print the MSG's JSON Schema")

    impact_parser = subparsers.add_parser("impact", help="What a change would affect, and which tests cover it")
    impact_parser.add_argument("targets", nargs="*", help="Tables, endpoints, functions, contracts or screens by name "
                                                          "(or table:orders, file.mcn:LINE)")
    impact_parser.add_argument("--changed", action="store_true", help="Check the declarations changed in git")
    impact_parser.add_argument("--base", default="HEAD", help="With --changed: compare against this commit (default: HEAD)")
    impact_parser.add_argument("--dir", default=".", help="Project folder (default: .)")
    impact_parser.add_argument("--json", action="store_true", help="Output JSON")
    impact_parser.add_argument("--module", help="Exit with code 1 if anything outside this module changed "
                                                "(for an agent or person assigned one module)")

    msg_parser = subparsers.add_parser(
        "msg", help="Work from an MCN Semantic Graph (MSG): write an edited one back to the app, or build from one")
    msg_sub = msg_parser.add_subparsers(dest="msg_action")
    msg_apply = msg_sub.add_parser("apply", help="Write an edited MSG back to the app's .mcn files")
    msg_apply.add_argument("file", help="The MSG JSON file (- to read it from input)")
    msg_apply.add_argument("--dir", default=".", help="App folder (default: .)")
    msg_apply.add_argument("--dry-run", action="store_true", help="Say what would change, without writing")
    msg_apply.add_argument("--force", action="store_true", help="Write even if the files changed after the MSG was made")
    msg_build = msg_sub.add_parser("build", help="Build the web app from an MSG, without touching any .mcn files")
    msg_build.add_argument("file", help="The MSG JSON file (- to read it from input)")
    msg_build.add_argument("--out", default="frontend", help="Where to write the web project (default: frontend)")

    op_parser = subparsers.add_parser(
        "op", help="The agent interface: inspect, find, explain, then change the app through checked patches")
    op_parser.add_argument("operation", choices=["inspect", "find", "explain", "create", "modify", "remove", "validate",
                                                 "test", "execute", "show", "patches"])
    op_parser.add_argument("args", nargs="*", help="find: text; explain/modify/remove: a name or id; create: a kind; "
                                                    "validate/test/execute/show: a patch id")
    op_parser.add_argument("--dir", default=".", help="Project folder (default: .)")
    op_parser.add_argument("--source", help="create/modify: file with the new declaration, or - to read it from input")
    op_parser.add_argument("--kind", help="find: only this kind (endpoint, component, table...)")
    op_parser.add_argument("--module", help="create: put it inside this module (validate then keeps the patch inside it)")
    op_parser.add_argument("--service", help="create: the service an endpoint goes in")
    op_parser.add_argument("--nav", help="create: the navigation label for a new component")
    op_parser.add_argument("--patch", help="create/modify/remove: add to this patch instead of starting a new one")
    op_parser.add_argument("--reason", default="", help="Why the change is made")
    op_parser.add_argument("--strict", action="store_true", help="validate: also require types (like mcn check --strict)")
    op_parser.add_argument("--yes", action="store_true", help="execute: you have reviewed the patch and approve it")
    op_parser.add_argument("--skip-tests", action="store_true", help="execute: allow a patch whose tests weren't run")
    op_parser.add_argument("--json", action="store_true", help="Output JSON")

    mcp_parser = subparsers.add_parser(
        "mcp", help="Serve the agent interface over MCP, for Claude Code, Claude Desktop, Cursor and other agents")
    mcp_parser.add_argument("--dir", default=".", help="Project folder (default: .)")
    mcp_parser.add_argument("--allow-execute", action="store_true",
                            help="Also offer `execute`, so the agent can apply a validated, tested patch "
                                 "(your MCP client still asks before each call)")
    mcp_parser.add_argument("--print-config", action="store_true",
                            help="Print the JSON to add this server to an MCP client, instead of serving")

    change_parser = subparsers.add_parser(
        "change", help="Change the app from a request: an AI agent builds a checked patch, you approve it")
    change_parser.add_argument("request", help='What to change, e.g. "Add a customer check before creating an order"')
    change_parser.add_argument("--dir", default=".", help="Project folder (default: .)")
    change_parser.add_argument("--yes", action="store_true", help="Apply without asking when validation and tests pass")
    _model_options(change_parser)

    audit_log_parser = subparsers.add_parser("audit-log", help="Check or export the audit log of `audit` services")
    audit_log_sub = audit_log_parser.add_subparsers(dest="audit_action")
    audit_log_sub.add_parser("verify", help="Check that no entry was changed, removed or reordered")
    export_p = audit_log_sub.add_parser("export", help="Write the log for a SIEM or spreadsheet")
    export_p.add_argument("--format", choices=["ocsf", "jsonl", "csv"], default="ocsf", help="ocsf (default), jsonl or csv")
    export_p.add_argument("--out", help="File to write (default: print)")
    audit_log_parser.add_argument("--file", help="The log file (default: MCN_APP_AUDIT_LOG or ~/.mcn/audit/app_audit.jsonl)")

    subparsers.add_parser("vscode", help="Install the MCN extension into VS Code")
    add_parser = subparsers.add_parser("add", help="Add an optional feature (run `mcn add` to list them)")
    add_parser.add_argument("features", nargs="*", help="Features to add, e.g. ml postgres")
    subparsers.add_parser("upgrade", help="Upgrade MCN to the latest version")
    uninstall_parser = subparsers.add_parser("uninstall", help="Remove MCN from this computer")
    uninstall_parser.add_argument("--all", action="store_true", help="Also remove settings, logs and Studio's workspace")

    # Legacy support - direct file execution
    parser.add_argument("--repl", action="store_true", help="Start REPL mode (legacy)")
    parser.add_argument(
        "--serve", action="store_true", help="Serve script as API (legacy)"
    )
    parser.add_argument("--serve-dir", help="Serve directory as APIs (legacy)")
    parser.add_argument("--host", default="127.0.0.1", help="Server host (legacy)")
    parser.add_argument("--port", type=int, default=8000, help="Server port (legacy)")
    parser.add_argument("--version", action="version", version=f"MCN {_mcn_version()}")

    args = parser.parse_args()

    # Handle new subcommands
    if args.command == "install":
        return _cmd_install(args)

    elif args.command == "packages":
        return _cmd_packages(args)

    elif args.command == "deploy":
        return _cmd_deploy(args)

    elif args.command == "new-package":
        return _cmd_new_package(args)

    elif args.command in ("generate", "gen"):
        return _cmd_generate(args)

    elif args.command == "config":
        if not getattr(args, "config_action", None):
            print("Usage: mcn config {set|get|show}")
            return 1
        return _cmd_config(args)

    elif args.command == "build":
        return _cmd_build(args.file, args.out)

    elif args.command == "test":
        try:
            from .test_runner import run_tests
        except ImportError:
            from test_runner import run_tests
        code = run_tests(args.path, verbose=getattr(args, "verbose", False))
        # A project (or its ui/app.mcn): also check the UI against the backend
        from .ui_testing import check_ui
        return check_ui(args.path) or code

    elif args.command == "testplan":
        from .ui_testing import write_plan
        return write_plan(args.path, getattr(args, "out", None))

    elif args.command == "fmt":
        try:
            from .formatter import run_fmt
        except ImportError:
            from formatter import run_fmt
        return run_fmt(args.path,
                       write=getattr(args, "write", False),
                       check=getattr(args, "check", False))

    elif args.command == "agent":
        return _cmd_agent(args)

    elif args.command == "iot":
        from .iot_cli import main as iot_main
        return iot_main(args)

    elif args.command == "stack":
        from .stack_cli import main as stack_main
        return stack_main(args)

    elif args.command == "audit":
        from .security_audit import audit_path
        return audit_path(args.path, as_json=args.json, fail_on=args.fail_on)

    elif args.command == "check":
        return check_file(args.file, strict=getattr(args, "strict", False),
                          as_json=getattr(args, "json", False))
    elif args.command == "init":
        return init_project(args.name)
    elif args.command == "validate":
        return validate_project(args.path)
    elif args.command == "add-frontend":
        return add_frontend(args.framework, args.path)
    elif args.command == "logs":
        return show_logs(args.type)
    elif args.command == "repl":
        repl = MCNREPL()
        repl.run()
        return 0
    elif args.command == "run":
        if hasattr(args, "serve") and args.serve:
            try:
                from .mcn_server import serve_script
            except ImportError:
                from mcn_server import serve_script
            serve_script(args.file, args.host, args.port)
            return 0
        else:
            return run_file(args.file)
    elif args.command in ("playground", "studio", "ide"):
        playground_server = Path(__file__).resolve().parent.parent / "web-playground" / "server.py"
        import subprocess
        env = os.environ.copy()
        env["MCN_PLAYGROUND_PORT"] = str(args.port)
        env["MCN_PLAYGROUND_HOST"] = args.host
        if args.hosted:
            env["MCN_STUDIO_MODE"] = "hosted"
        if args.dir:
            project = Path(args.dir).resolve()
            if not project.is_dir():
                print(f"error: '{args.dir}' is not a folder")
                return 1
            env["MCN_WORKSPACE"] = str(project)
        try:
            return subprocess.call([sys.executable, str(playground_server)], env=env)
        except KeyboardInterrupt:
            return 0

    elif args.command in ("describe", "impact"):
        from . import app_map
        if args.command == "describe":
            target = Path(args.path)
            if not target.exists():
                print(f"error: {target} not found")
                return 1
            if args.msg_schema:
                from . import msg
                print(json.dumps(msg.schema(), indent=2))
                return 0
            if args.msg:
                from . import msg
                graph = msg.build_msg(target, include_ast=not args.no_ast)
                print(json.dumps(graph, indent=None if not args.no_ast else 2))
                serious = [i for i in graph["issues"] if i.get("severity") != "note"] + graph["errors"]
                return 1 if args.strict and serious else 0
            result = app_map.build_map(target)
            print(json.dumps(result, indent=2) if args.json else app_map.render_map(result))
            serious = [i for i in result["issues"] if i.get("severity") != "note"] + result["errors"]
            return 1 if args.strict and serious else 0
        try:
            targets = list(args.targets)
            if args.changed:
                targets += app_map.changed_targets(args.dir, args.base)
        except RuntimeError as exc:
            print(f"error: {exc}")
            return 1
        if not targets:
            print("Nothing changed." if args.changed else "Name what you're changing, e.g. `mcn impact orders`, or use --changed")
            return 0
        the_map = app_map.build_map(args.dir)
        result = app_map.impact(the_map, targets)
        outside: list = []
        if args.module:
            try:
                outside = app_map.outside_module(the_map, result["targets"], args.module)
            except ValueError as exc:
                print(f"error: {exc}")
                return 1
            result["outside_module"] = outside
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(app_map.render_impact(result))
            if args.module:
                print(f"Outside module {args.module}: {', '.join(outside)}" if outside
                      else f"Every change is inside module {args.module}.")
        if outside:
            return 1
        return 1 if result["unknown"] and not result["targets"] else 0

    elif args.command == "op":
        return _cmd_op(args)

    elif args.command == "msg":
        return _cmd_msg(args)

    elif args.command == "change":
        return _cmd_change(args)

    elif args.command == "mcp":
        from . import mcp_server
        if args.print_config:
            print(json.dumps(mcp_server.client_config(args.dir, args.allow_execute), indent=2))
            print(f"\nClaude Code: claude mcp add mcn -- mcn mcp --dir {Path(args.dir).resolve()}"
                  + (" --allow-execute" if args.allow_execute else ""), file=sys.stderr)
            return 0
        return mcp_server.run(args.dir, allow_execute=args.allow_execute)

    elif args.command == "audit-log":
        from . import security
        if args.file:
            os.environ["MCN_APP_AUDIT_LOG"] = args.file
        path = security._audit_path()
        if args.audit_action == "export":
            entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] \
                if path.exists() else []
            if args.format == "ocsf":
                text = "\n".join(json.dumps(security.to_ocsf(e), default=str) for e in entries)
            elif args.format == "jsonl":
                text = "\n".join(json.dumps(e, default=str) for e in entries)
            else:
                import csv
                import io as _io
                buf = _io.StringIO()
                w = csv.writer(buf)
                w.writerow(["time", "action", "actor", "endpoint", "status", "ms", "ip", "error", "hash"])
                for e in entries:
                    d = e.get("details") if isinstance(e.get("details"), dict) else {}
                    w.writerow([e.get("time"), e.get("action"), e.get("actor"), d.get("endpoint"), d.get("status"),
                                d.get("ms"), d.get("ip"), d.get("error"), e.get("hash")])
                text = buf.getvalue().rstrip("\n")
            if args.out:
                Path(args.out).write_text(text + ("\n" if text else ""), encoding="utf-8")
                print(f"Wrote {len(entries)} entries to {args.out}")
            else:
                print(text)
            return 0
        result = security.verify_audit_log()
        if result["valid"]:
            print(f"Audit log is intact: {result['entries']} entries ({path})")
            return 0
        print(f"Audit log was changed: entry {result['broken_at']} of {result['entries']} doesn't match ({path})")
        return 1

    elif args.command in ("login", "logout", "whoami"):
        from . import account
        try:
            if args.command == "login":
                result = account.login_interactive(args.url, open_browser=not args.no_browser)
                print(f"Signed in as {result['user'].get('email', '')} on {result['account_url']}")
            elif args.command == "logout":
                result = account.logout()
                print("Signed out." if "revoked_on_server" in result else "This computer wasn't signed in.")
            else:
                info = account.status(refresh=True)
                if not info["signed_in"]:
                    print("Not signed in. Run `mcn login`.")
                    return 1
                note = " (offline: last known account)" if info.get("offline") else ""
                print(f"{info['user'].get('email', '')} on {info['account_url']}{note}")
        except account.AccountError as e:
            print(f"error: {e}")
            return 1
        except KeyboardInterrupt:
            print("\nCancelled.")
            return 1
        return 0

    elif args.command == "vscode":
        return install_vscode_extension()

    elif args.command in ("add", "upgrade", "uninstall"):
        try:
            from . import runtime_manager
        except ImportError:
            import runtime_manager
        if args.command == "add":
            return runtime_manager.add_features(args.features)
        if args.command == "upgrade":
            return runtime_manager.upgrade()
        return runtime_manager.uninstall(everything=args.all)

    elif args.command == "serve":
        try:
            from .mcn_server import serve_script, serve_directory
        except ImportError:
            from mcn_server import serve_script, serve_directory
        target_file = args.file or (args.target if args.target and os.path.isfile(args.target) else None)
        target_dir  = args.dir or (args.target if args.target and os.path.isdir(args.target) else None)
        if target_file:
            serve_script(target_file, args.host, args.port, postman=args.postman)
        elif target_dir:
            serve_directory(target_dir, args.host, args.port or 8080, postman=args.postman)
        else:
            print("Usage: mcn serve backend/main.mcn   (or a folder of .mcn files)")
            return 1
        return 0

    # Legacy support
    elif args.serve and args.file:
        from mcn_server import serve_script

        serve_script(args.file, args.host, args.port)
        return 0
    elif args.serve_dir:
        from mcn_server import serve_directory

        serve_directory(args.serve_dir, args.host, args.port)
        return 0
    elif hasattr(args, "file") and args.file:
        return run_file(args.file)
    elif args.repl or len(sys.argv) == 1:
        repl = MCNREPL()
        repl.run()
        return 0
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
