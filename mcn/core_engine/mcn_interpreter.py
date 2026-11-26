"""
MCN Interpreter — public orchestration layer.

All language implementation lives in dedicated modules:
  lexer.py      — tokenisation with column tracking + INDENT/DEDENT
  parser.py     — token stream → typed AST (ast_nodes.py)
  evaluator.py  — tree-walking execution with lexical scoping

This file wires those three modules together and registers all built-in
functions.  The public API is unchanged: MCNInterpreter.execute(code).

Backward-compat exports:
  MCNLexer  = Lexer    (used by test/debug scripts)
  MCNParser = Parser   (used by test/debug scripts)
  TokenType = TT       (alias for token-type enum)
"""
import os
import traceback
import time
from typing import Any, Callable, Dict, Optional, List

from .mcn_logger import log_error, log_step, log_performance
from .lexer     import Lexer, TT, Token
from .parser    import Parser
from .evaluator import Evaluator, MCNError


class CallableDict(dict):
    """A dictionary that is also callable. Used to prevent namespace/function shadowing."""
    def __init__(self, *args, **kwargs):
        self._callable = None
        super().__init__(*args, **kwargs)
        
    def __call__(self, *args, **kwargs):
        if self._callable:
            return self._callable(*args, **kwargs)
        raise TypeError("'CallableDict' object is not callable")

# ── Backward-compat aliases ────────────────────────────────────────────────────
MCNLexer  = Lexer
MCNParser = Parser
TokenType = TT

# ── Core protection metadata ───────────────────────────────────────────────────
MCN_CORE_VERSION     = "2.0.0"
MCN_CORE_SIGNATURE   = "MCN-OFFICIAL-INTERPRETER"
MCN_TRADEMARK_NOTICE = "MCN is a trademark of MCN Foundation"
MCN_COPYRIGHT        = "Copyright (c) 2025 MCN Foundation"


def verify_mcn_authenticity() -> bool:
    """Verify this is an official MCN distribution."""
    sig = os.path.join(os.path.dirname(__file__), ".mcn_official")
    return os.path.exists(sig)


class ReturnValue(Exception):
    """Kept for any external code that may catch it."""
    def __init__(self, value: Any):
        self.value = value
        super().__init__()


# ── Main interpreter ───────────────────────────────────────────────────────────

class MCNInterpreter:
    """
    High-level MCN interpreter.

    Lifecycle:
      1. Instantiate once (registers built-ins, initialises v2 features).
      2. Call .execute(code) one or more times.
      3. Optionally call .register_function(name, fn) to add external callables.

    The underlying Evaluator maintains a persistent global environment across
    multiple .execute() calls in the same session (REPL mode), which matches
    the previous behaviour.
    """

    def __init__(self, sandbox_dir: Optional[str] = None, db_path: Optional[str] = None, db_connection: Any = None):
        self.sandbox_dir = sandbox_dir
        # Built-in function registry — shared with the Evaluator so that
        # user-defined functions declared during execution are also visible.
        self._functions: Dict[str, Callable] = {}
        self._register_builtin_functions()
        self._init_v2_features()

        # Create the evaluator with the shared functions dict
        self._evaluator = Evaluator(self._functions)

        if db_path:
            self.runtime.connect_database(db_path)
        if db_connection:
            self.runtime.db_connection = db_connection
            import sqlite3
            if isinstance(db_connection, sqlite3.Connection):
                self.runtime.db_type = "sqlite"
            else:
                try:
                    import psycopg2
                    if isinstance(db_connection, psycopg2.extensions.connection):
                        self.runtime.db_type = "postgresql"
                except ImportError:
                    pass

    # ── Backward-compat properties (used by tests / server) ───────────────────

    @property
    def variables(self) -> Dict[str, Any]:
        """Flat view of the global scope (backward-compat)."""
        return self._evaluator.variables

    @property
    def functions(self) -> Dict[str, Callable]:
        return self._functions

    @property
    def user_functions(self) -> Dict[str, Callable]:
        return self._functions

    # ── Public API ─────────────────────────────────────────────────────────────

    def register_function(self, name: str, func: Callable) -> None:
        """Expose a Python callable to MCN scripts."""
        self._functions[name] = func

    def execute(self, code: str, file_path: str = None,
                quiet: bool = False, max_steps: Optional[int] = None,
                db_connection: Any = None) -> Any:
        """
        Lex, parse, and evaluate a MCN source string.

        Parameters
        ----------
        code      : MCN source text
        file_path : used in error / log messages only
        quiet     : suppress step-level logging (used in production/server mode)
        max_steps : instruction step count limit
        db_connection : dynamically bind tenant database connection
        """
        import textwrap
        code = textwrap.dedent(code)
        start = time.time()

        # Dynamically set max steps
        original_max_steps = self._evaluator.max_steps
        if max_steps is not None:
            self._evaluator.max_steps = max_steps
        self._evaluator.step_count = 0
        outer_depth = self._evaluator.run_depth
        self._evaluator.run_depth = outer_depth + 1     # calls made by this run share its step budget

        # Dynamically swap database connection
        original_db_connection = self.runtime.db_connection
        original_db_type = self.runtime.db_type
        if db_connection is not None:
            self.runtime.db_connection = db_connection
            import sqlite3
            if isinstance(db_connection, sqlite3.Connection):
                self.runtime.db_type = "sqlite"
            else:
                try:
                    import psycopg2
                    if isinstance(db_connection, psycopg2.extensions.connection):
                        self.runtime.db_type = "postgresql"
                except ImportError:
                    pass

        try:
            try:
                if not quiet:
                    log_step("Starting MCN execution", file_path=file_path)

                # ── Lexical analysis ──────────────────────────────────────────────
                tokens = Lexer(code).tokenize()
                if not quiet:
                    log_step("Tokenisation complete", token_count=len(tokens))

                # ── Parsing ───────────────────────────────────────────────────────
                parser  = Parser(tokens)
                program = parser.parse()
                if parser.errors:
                    # Never run a half-parsed program: report the first syntax error
                    raise Exception(parser.errors[0])
                if not quiet:
                    log_step("Parsing complete", statements=len(program.body))

                # ── Evaluation ────────────────────────────────────────────────────
                result = self._evaluator.execute_program(program)
                elapsed = time.time() - start
                if not quiet:
                    log_performance(
                        "MCN execution", elapsed,
                        statements=len(program.body),
                        variables=len(self.variables),
                        functions=len(self._functions),
                    )
                return result

            except Exception as exc:
                elapsed = time.time() - start
                msg     = str(exc)

                if "LexError" in msg or "ParseError" in msg:
                    error_type = "SYNTAX_ERROR"
                elif "Undefined variable" in msg or "Undefined function" in msg:
                    error_type = "REFERENCE_ERROR"
                elif "RuntimeError" in msg:
                    error_type = "RUNTIME_ERROR"
                else:
                    error_type = "RUNTIME_ERROR"

                log_error(
                    error_type, msg,
                    context={
                        "code_snippet": code[:200] + ("..." if len(code) > 200 else ""),
                        "execution_time": elapsed,
                        "traceback": traceback.format_exc(),
                    },
                    file_path=file_path,
                )
                from .diagnostics import MCNDiagnosticError, diagnose
                raise MCNDiagnosticError(diagnose(msg), code, error_type) from exc
        finally:
            self._evaluator.run_depth = outer_depth
            self._evaluator.max_steps = original_max_steps
            self.runtime.db_connection = original_db_connection
            self.runtime.db_type = original_db_type

    # ── Built-in function registration ─────────────────────────────────────────

    def _register_builtin_functions(self):
        from .mcn_runtime import MCNRuntime
        self.runtime = MCNRuntime()

        # ── Core runtime built-ins ────────────────────────────────────────────
        self._functions.update({
            "log":                self.runtime.log,
            "echo":               self._echo,
            "trigger":            self._trigger_event_or_http,
            "query":              self.runtime.query,
            "workflow":           self.runtime.workflow,
            "env":                self._env,
            "read_file":          self._read_file,
            "write_file":         self._write_file,
            "append_file":        self._append_file,
            "fetch":              self._fetch,
            "send_email":         self.runtime.send_email,
            "hash_data":          self.runtime.hash_data,
            "encode_base64":      self.runtime.encode_base64,
            "decode_base64":      self.runtime.decode_base64,
            "now":                self.runtime.now,
            "format_date":        self.runtime.format_date,
            "connect_postgresql": self.runtime.connect_postgresql,
            "connect_mongodb":    self.runtime.connect_mongodb,
        })

        # ── AI / intelligent primitives (Layer 1) ─────────────────────────────
        from .ai_builtins import register_ai_builtins
        register_ai_builtins(self._functions)

        # ── Standard library (Layer 2): session, cache, memory, vector, RAG,
        #    auth, data, strings, arrays, math, queue, crypto ─────────────────
        from .stdlib_builtins import register_stdlib_builtins
        register_stdlib_builtins(self._functions)

    def _init_v2_features(self):
        """Initialise MCN 2.0 features (packages, async, type hints, AI context)."""
        from .mcn_extensions import (
            MCNAIContext, MCNPackageManager, MCNAsyncRuntime, MCNTypeChecker,
            create_db_package, create_http_package, create_ai_package,
            create_analytics_package, create_reports_package,
        )

        self.ai_context      = MCNAIContext()
        self.package_manager = MCNPackageManager()
        self.async_runtime   = MCNAsyncRuntime()
        self.type_checker    = MCNTypeChecker()

        self.package_manager.add_package("db",        create_db_package())
        self.package_manager.add_package("http",      create_http_package())
        self.package_manager.add_package("ai",        create_ai_package())
        self.package_manager.add_package("analytics", create_analytics_package())
        self.package_manager.add_package("report",    create_reports_package())
        self.package_manager.add_package("reports",   create_reports_package())

        self._functions.update({
            "task": self._create_task,
            "agent_run": self._agent_run,
            "await": self._await_tasks,
            "use":  self._use_package,
            "type": self._set_type_hint,
            
            # v3.0 / ML / IoT / Event Primitives
            "train":               self._train_ml_model,
            "predict":             self._predict_ml_model,
            "load_dataset":        self._load_ml_dataset,
            "preprocess":          self._preprocess_dataset,
            "deploy_model":        self._deploy_ml_model,
            "batch_predict":       self._batch_predict,
            "compare_models":      self._compare_models,
            "export_model":        self._export_ml_model,
            "fine_tune":           self._fine_tune_model,
            "get_training_status": self._get_training_status,
            "cancel_fine_tune":    self._cancel_fine_tune,
            "fine_tuned_models":   self._fine_tuned_models,
            "generate_postman":    self._generate_postman_collection,
            "device":              self._device_operation,
            "lab":                 self._lab_operation,
            "policy":              self._policy_operation,
            "emergency_stop":      self._emergency_stop,
            "on":                  self._on_event,
            "agent":               self._agent_operation,
            "pipeline":            self._pipeline_operation,
            "translate":           self._translate_natural,
            "datasource":          self._datasource_operation,
            "rag":                 self._rag_operation,
            "ui":                  self._ui_operation,

            # The Agentic Engineering Stack (agentic.py): harness, loop, graph, SDLC
            "harness":             self._stack_harness,
            "loop":                self._stack_loop,
            "graph":               self._stack_graph,
            "graph_run":           self._stack_graph_run,
            "graph_resume":        self._stack_graph_resume,
            "agent_eval":          self._stack_eval,
            "stack_check":         self._stack_check,
            "agent_runs":          self._stack_runs,
            "agent_trace":         self._stack_trace,
            "agent_metrics":       self._stack_metrics,
            "agent_waiting":       self._stack_waiting,

            # Agent Toolkit Primitives for AI Coding Agents
            "agent_verify":        self._agent_verify,
            "agent_repair":        self._agent_repair,
            "agent_scaffold":      self._agent_scaffold,
            "agent_explain":       self._agent_explain,
        })

    # ── Built-in implementations ───────────────────────────────────────────────

    def _echo(self, message: Any) -> None:
        from .display import to_text
        print(to_text(message))

    def _trigger_event_or_http(self, target: str, payload: Any = None, *args, **kwargs):
        if isinstance(target, str) and (target.startswith("http://") or target.startswith("https://")):
            return self.runtime.trigger(target, payload, *args, **kwargs)
        else:
            self._ensure_v3_systems()
            data = payload if isinstance(payload, dict) else {}
            return self.event_system.trigger_event(target, data)

    def _env(self, key: str) -> Optional[str]:
        return os.getenv(key)

    def _resolve_sandbox_path(self, filepath: str) -> str:
        if not self.sandbox_dir:
            return filepath
        sandbox_path = os.path.abspath(self.sandbox_dir)
        prefix = sandbox_path if sandbox_path.endswith(os.sep) else sandbox_path + os.sep

        if os.path.isabs(filepath):
            resolved = os.path.abspath(filepath)
            if resolved != sandbox_path and not resolved.startswith(prefix):
                raise Exception(f"Sandbox violation: Attempted to access absolute path '{filepath}' outside sandbox directory '{self.sandbox_dir}'")
            return resolved
        else:
            resolved = os.path.abspath(os.path.join(sandbox_path, filepath))
            if resolved != sandbox_path and not resolved.startswith(prefix):
                raise Exception(f"Sandbox violation: Attempted to access path '{filepath}' outside sandbox directory '{self.sandbox_dir}'")
            return resolved

    def _read_file(self, filepath: str) -> str:
        try:
            target = self._resolve_sandbox_path(filepath)
            with open(target, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as exc:
            raise Exception(f"Failed to read file '{filepath}': {exc}") from exc

    def _write_file(self, filepath: str, content: str) -> None:
        try:
            target = self._resolve_sandbox_path(filepath)
            with open(target, "w", encoding="utf-8") as f:
                f.write(str(content))
        except Exception as exc:
            raise Exception(f"Failed to write file '{filepath}': {exc}") from exc

    def _append_file(self, filepath: str, content: str) -> None:
        try:
            target = self._resolve_sandbox_path(filepath)
            with open(target, "a", encoding="utf-8") as f:
                f.write(str(content))
        except Exception as exc:
            raise Exception(f"Failed to append to '{filepath}': {exc}") from exc

    def _fetch(self, url: str) -> Dict:
        import requests
        try:
            resp = requests.get(url, timeout=30)
            body = (
                resp.json()
                if resp.headers.get("content-type", "").startswith("application/json")
                else resp.text
            )
            return {
                "status_code": resp.status_code,
                "data":        body,
                "success":     200 <= resp.status_code < 300,
            }
        except Exception as exc:
            return {"status_code": 0, "data": str(exc), "success": False}

    def _agent_run(self, prompt: Any, options: Any = None) -> Any:
        """agent_run(prompt, {system, model, tools, history}) — see agent_tools.py."""
        from .agent_tools import run_agent
        from .evaluator import CURRENT
        caller = getattr(CURRENT, "evaluator", None) or self._evaluator
        return run_agent(prompt, options, caller.functions)

    # ── The Agentic Engineering Stack ──────────────────────────────────────────

    def _program_functions(self) -> dict:
        from .evaluator import CURRENT
        caller = getattr(CURRENT, "evaluator", None) or self._evaluator
        return caller.functions

    def _stack_harness(self, spec: Any) -> Any:
        """harness({model, context, tools, permissions, guardrails}) — see agentic.py."""
        from .agentic import harness
        return harness(spec)

    def _stack_loop(self, target: Any, input_value: Any = None, options: Any = None) -> Any:
        """loop(harness_or_function, input, {plan, validate, max_attempts, max_seconds, until})."""
        from .agentic import loop
        return loop(target, input_value, options, self._program_functions())

    def _stack_graph(self, spec: Any) -> Any:
        from .agentic import graph
        return graph(spec, self._program_functions())

    def _stack_graph_run(self, g: Any, input_value: Any = None, options: Any = None) -> Any:
        from .agentic import graph_run
        return graph_run(g, input_value, options, self._program_functions())

    def _stack_graph_resume(self, run_id: Any, decision: Any = True) -> Any:
        from .agentic import graph_resume
        return graph_resume(run_id, decision, self._program_functions())

    def _stack_eval(self, target: Any, cases: Any = None, options: Any = None) -> Any:
        from .agentic import agent_eval
        return agent_eval(target, cases, options, self._program_functions())

    def _stack_check(self, target: Any) -> Any:
        from .agentic import stack_check
        return stack_check(target)

    def _stack_runs(self, limit: Any = 20) -> Any:
        from .agentic import agent_runs
        return agent_runs(limit)

    def _stack_trace(self, run_id: Any) -> Any:
        from .agentic import agent_trace
        return agent_trace(run_id)

    def _stack_waiting(self) -> Any:
        """agent_waiting() — every human gate waiting for a decision, to show in your app."""
        from .agentic import waiting_gates
        return waiting_gates()

    def _stack_metrics(self) -> Any:
        from .agentic import agent_metrics
        return agent_metrics()

    def _create_task(self, name: str, func: Any, *args: Any) -> str:
        if not callable(func):
            func = self._evaluator.functions.get(func) or self._functions.get(func)
        if func is None:
            raise Exception(f"task '{name}': no function to run")
        self.async_runtime.create_task(name, func, *args)
        return f"Task '{name}' created"

    def _await_tasks(self, *task_names: str) -> Any:
        return self.async_runtime.await_tasks(*task_names)

    def _ensure_v3_systems(self):
        if not hasattr(self, 'module_system'):
            from .mcn_module_system import MCNModuleSystem
            from .mcn_v3_extensions import (
                MCNModelRegistry, MCNEventSystem, MCNIoTConnector, get_shared_iot_connector,
                MCNAgentSystem, MCNDataPipeline, MCNNaturalLanguage, MCNDataSourceSystem
            )
            self.model_registry = MCNModelRegistry()
            self.event_system = MCNEventSystem()
            self.iot_connector = get_shared_iot_connector()
            self.agent_system = MCNAgentSystem(self.model_registry)
            self.pipeline_system = MCNDataPipeline(self.model_registry)
            self.nl_system = MCNNaturalLanguage(self.model_registry)
            self.module_system = MCNModuleSystem()
            self.datasource_system = MCNDataSourceSystem()
            # Agents with tools run through agent_run(); pipeline steps may name the program's functions
            self.agent_system.tool_runner = self._agent_run
            self.pipeline_system.function_lookup = lambda name: (
                self._evaluator.functions.get(name) if isinstance(name, str) else None)

    def _use_package(self, package_name: str) -> str:
        from .mcn_packages import get_registry, PackageNotFoundError

        def _bind(pkg_name: str, pkg_fns: dict) -> str:
            """Bind package functions both flat and as a namespaced dict."""
            self._functions.update(pkg_fns)
            self._evaluator.functions.update(pkg_fns)
            if pkg_name == "workflows":
                # Workflow steps name the program's functions
                from .mcn_business_packages import workflow_engine
                workflow_engine.resolver = lambda name: self._evaluator.functions.get(name)
            for fn_name, fn_val in pkg_fns.items():
                self._evaluator.globals.define(fn_name, fn_val)
            # Also expose as package_name.fn() namespace object
            # Use only the last path component: "accenture/healthcare" → "healthcare"
            ns_key = pkg_name.split("/")[-1].replace("-", "_")
            if ns_key in self._functions:
                callable_dict = CallableDict(pkg_fns)
                callable_dict._callable = self._functions[ns_key]
                self._evaluator.globals.define(ns_key, callable_dict)
            else:
                self._evaluator.globals.define(ns_key, pkg_fns)
            return f"Package '{pkg_name}' loaded ({len(pkg_fns)} exports)"

        # 1. Try the new registry (bundled + disk + project)
        try:
            pkg_fns = get_registry().load(package_name)
            return _bind(package_name, pkg_fns)
        except PackageNotFoundError:
            pass

        # 2. Fall back to legacy in-memory package_manager (db/http/ai packages)
        if package_name == "ui":
            self._ensure_ui_integration()
            pkg_fns = {
                "button": self.ui_integration._ui_button,
                "input": self.ui_integration._ui_input,
                "text": self.ui_integration._ui_text,
                "container": self.ui_integration._ui_container,
                "form": self.ui_integration._ui_form,
                "table": self.ui_integration._ui_table,
                "chart": self.ui_integration._ui_chart,
                "page": self.ui_integration._ui_page,
                "bind_data": self.ui_integration._ui_bind_data,
                "export": self.ui_integration._ui_export,
                "export_flutter": self.ui_integration._ui_export_flutter
            }
            return _bind(package_name, pkg_fns)

        if package_name == "auth_auto":
            self._ensure_ui_integration()
            pkg_fns = self._setup_auth_auto()
            return _bind(package_name, pkg_fns)

        pkg_fns = self.package_manager.get_package_functions(package_name)
        if pkg_fns:
            return _bind(package_name, pkg_fns)

        # 3. Fall back to v3.0 module system (for ai_v3, iot, events, agents, natural, pipeline)
        try:
            self._ensure_v3_systems()
            pkg_fns = self.module_system.use_package(package_name, self)
            if pkg_fns:
                return _bind(package_name, pkg_fns)
        except Exception:
            pass

        from .mcn_packages import _BUNDLED
        raise Exception(
            f"Package '{package_name}' not found.\n"
            f"Built-in packages: {', '.join(sorted(_BUNDLED))}\n"
            f"Install custom: mcn install --path ./my_package"
        )

    def _set_type_hint(self, var_name: str, var_type: str) -> str:
        self.type_checker.add_type_hint(var_name, var_type)
        return f"Type hint set: {var_name} -> {var_type}"

    # ── MCN v3.0 Primitives implementations ─────────────────────────────────────

    def _train_ml_model(self, model_type: str, dataset_name: str, target_column: str,
                        params: dict = None, **kwargs):
        # Hyperparameters as a dict (train(..., {"n_estimators": 50})) or as named args
        kwargs = {**(params or {}), **kwargs}
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.train_model(model_type, dataset_name, target_column, **kwargs)
        except Exception as e:
            return {"error": f"ML training failed: {str(e)}"}
    
    def _predict_ml_model(self, model_id: str, input_data: dict):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.predict(model_id, input_data)
        except Exception as e:
            return {"error": f"ML prediction failed: {str(e)}"}
    
    def _load_ml_dataset(self, name: str, file_path: str, **kwargs):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.load_dataset(name, file_path, **kwargs)
        except Exception as e:
            return {"error": f"Dataset loading failed: {str(e)}"}
    
    def _preprocess_dataset(self, dataset_name: str, operations: list):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.preprocess_dataset(dataset_name, operations)
        except Exception as e:
            return {"error": f"Dataset preprocessing failed: {str(e)}"}
    
    def _deploy_ml_model(self, model_id: str, endpoint_name: str = None):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.deploy_model(model_id, endpoint_name)
        except Exception as e:
            return {"error": f"Model deployment failed: {str(e)}"}
    
    def _batch_predict(self, model_id: str, data_file: str, output_file: str = None):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.batch_predict(model_id, data_file, output_file)
        except Exception as e:
            return {"error": f"Batch prediction failed: {str(e)}"}
    
    def _compare_models(self, dataset_name: str, target_column: str, models: list = None):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.model_comparison(dataset_name, target_column, models)
        except Exception as e:
            return {"error": f"Model comparison failed: {str(e)}"}
    
    def _export_ml_model(self, model_id: str, format_type: str = "json"):
        try:
            from .mcn_ml_system import get_ml_system
            ml_system = get_ml_system()
            return ml_system.export_model(model_id, format_type)
        except Exception as e:
            return {"error": f"Model export failed: {str(e)}"}
    
    def _fine_tune_model(self, base_model: str, training_data: Any, new_model_name: str, params: Any = None):
        """Fine-tune a model on your examples (OpenAI): fine_tune("gpt-4.1-mini", "data.csv", "support-bot"). Use it with ai(prompt, {model: "support-bot"})."""
        from .fine_tuning import fine_tune
        return fine_tune(base_model, training_data, new_model_name, params)

    def _get_training_status(self, job_or_name: str):
        """Where a fine-tuning job is, by job id or the name given to fine_tune(): status, model id, latest message."""
        from .fine_tuning import get_training_status
        return get_training_status(job_or_name)

    def _cancel_fine_tune(self, job_or_name: str):
        """Stop a fine-tuning job that hasn't finished."""
        from .fine_tuning import cancel_fine_tune
        return cancel_fine_tune(job_or_name)

    def _fine_tuned_models(self):
        """The fine-tuning jobs started from this computer, with their status and model ids."""
        from .fine_tuning import fine_tuned_models
        return fine_tuned_models()

    def _generate_postman_collection(self, output_dir: str = "postman_exports"):
        try:
            from .mcn_postman_generator import generate_postman_collection
            result = generate_postman_collection(output_dir)
            return {
                "success": True,
                "collection_file": result["collection_file"],
                "environment_file": result["environment_file"],
                "endpoints_count": result["endpoints_count"],
                "message": f"Postman collection generated with {result['endpoints_count']} endpoints"
            }
        except Exception as e:
            return {"error": f"Postman generation failed: {str(e)}"}
            
    def _device_operation(self, operation: str, device_id: str = None, config: Any = None, extra: Any = None):
        from .iot import device
        self._ensure_v3_systems()
        return device(operation, device_id, config, extra)

    def _lab_operation(self, operation: str, options: Any = None):
        """Start a simulated world for Physical AI: lab("greenhouse") or lab("rover"); also lab("state"), lab("reset", name)."""
        from .iot_lab import lab
        return lab(operation, options)

    def _policy_operation(self, operation: Any, rules: Any = None):
        """Declare what a device may do, enforced on every change: policy("pump", {max_on: 600, cooldown: 300})."""
        from .iot_policy import policy
        return policy(operation, rules)

    def _emergency_stop(self, on: Any = True):
        """Put every output in its safe state and refuse changes until emergency_stop(false) releases it."""
        from .iot_policy import emergency_stop
        return emergency_stop(on)

    def _on_event(self, event_name: str, handler_func: Any = None):
        try:
            self._ensure_v3_systems()
            self.event_system.on_event(event_name, handler_func)
            return f"Registered event handler for {event_name}"
        except Exception as e:
            return {"error": str(e)}

    def _agent_operation(self, operation: str, name: str = None, *args, **kwargs):
        try:
            self._ensure_v3_systems()
            opts = {}
            if args and isinstance(args[0], dict):
                opts.update(args[0])
            opts.update(kwargs)
            
            if operation == "create":
                prompt = opts.get("prompt", args[0] if args and isinstance(args[0], str) else "")
                model = opts.get("model")
                tools = opts.get("tools")
                return self.agent_system.create_agent(name, prompt, model, tools)
            elif operation == "create_multi":
                sub_agents = opts.get("sub_agents", args[0] if args and isinstance(args[0], list) else [])
                prompt = opts.get("coordinator_prompt", args[1] if len(args) > 1 and isinstance(args[1], str) else "")
                model = opts.get("model")
                return self.agent_system.create_multi_agent(name, sub_agents, prompt, model)
            elif operation == "activate":
                return self.agent_system.activate_agent(name)
            elif operation == "think":
                self.agent_system.activate_agent(name)
                input_data = opts.get("input", args[0] if args and isinstance(args[0], str) else "")
                return self.agent_system.agent_think(name, input_data)
            elif operation == "reset":
                return self.agent_system.reset_agent(name)
            elif operation == "list":
                return self.agent_system.list_agents()
            return {"error": f"Unknown agent operation '{operation}'. Use create, create_multi, think, activate, reset or list"}
        except Exception as e:
            return {"error": str(e)}

    def _datasource_operation(self, operation: str, name: str, *args, **kwargs):
        try:
            self._ensure_v3_systems()
            if operation == "create":
                source_type = args[0] if len(args) > 0 else kwargs.get("type", "text")
                payload = args[1] if len(args) > 1 else kwargs.get("payload", "")
                return self.datasource_system.create_datasource(name, source_type, payload)
            if operation == "query":
                return self.datasource_system.query_rag(name, args[0] if args else kwargs.get("question", ""))
            if operation == "search":
                return self.datasource_system.search(name, args[0] if args else kwargs.get("question", ""))
            if operation == "list":
                return self.datasource_system.list_datasources()
            return {"error": f"Unknown datasource operation '{operation}'. Use create, query, search or list"}
        except Exception as e:
            return {"error": str(e)}

    def _rag_operation(self, query_or_op: Any, docs: Any = None, template: Any = ""):
        """rag(question [, docs [, template]])  — retrieval-augmented answer (documented form)
        rag("query_datasource", question, datasource_name)  — query a registered datasource"""
        if query_or_op == "query_datasource" and isinstance(template, str) and template:
            try:
                self._ensure_v3_systems()
                return self.datasource_system.query_rag(template, docs)
            except Exception as e:
                return {"error": str(e)}
        from .stdlib_builtins import mcn_rag
        return mcn_rag(str(query_or_op), docs, template or "")

    def _pipeline_operation(self, operation: str, name: str = None, steps_or_data=None):
        try:
            self._ensure_v3_systems()
            if operation == "create":
                step_list = []
                if isinstance(steps_or_data, list):
                    for step in steps_or_data:
                        if isinstance(step, str):
                            step_list.append({"type": step, "params": {}})
                        elif isinstance(step, dict):
                            step_list.append(step)
                return self.pipeline_system.create_pipeline(name, step_list)
            elif operation == "run":
                return self.pipeline_system.run_pipeline(name, steps_or_data)
            elif operation == "list":
                return self.pipeline_system.list_pipelines()
            return {"error": f"Unknown pipeline operation '{operation}'. Use create, run or list"}
        except Exception as e:
            return {"error": str(e)}

    def _translate_natural(self, natural_text: str, execute: bool = False):
        try:
            self._ensure_v3_systems()
            if execute:
                translated = self.nl_system.translate(natural_text)
                return self.execute(translated)
            return self.nl_system.translate(natural_text)
        except Exception as e:
            return {"error": str(e)}

    def _ensure_ui_integration(self):
        if not hasattr(self, "ui_integration") or self.ui_integration is None:
            from .mcn_ui_bindings import UIIntegrationLayer
            self.ui_integration = UIIntegrationLayer(self)

    def _ui_operation(self, operation: str, *args, **kwargs):
        try:
            self._ensure_ui_integration()
            method_name = f"_ui_{operation}"
            if hasattr(self.ui_integration, method_name):
                return getattr(self.ui_integration, method_name)(*args, **kwargs)
            return {"error": f"Unknown ui operation '{operation}'"}
        except Exception as e:
            return {"error": str(e)}

    def _setup_auth_auto(self) -> Dict[str, Callable]:
        """
        Auto-configures complete database-backed authentication.
        Creates default Login & Register pages, maps database tables, and registers auth controllers.
        """
        # 1. Initialize auth_users table
        try:
            self.runtime.query(
                "CREATE TABLE IF NOT EXISTS auth_users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, password TEXT)"
            )
        except Exception:
            try:
                self.runtime.query(
                    "CREATE TABLE IF NOT EXISTS auth_users (id SERIAL PRIMARY KEY, email TEXT UNIQUE, password TEXT)"
                )
            except Exception as e:
                print(f"Auth auto DB init warning: {e}")

        # 2. Define login and register backend logic
        def register_user(payload: dict) -> dict:
            email = payload.get("email")
            password = payload.get("password")
            if not email or not password:
                return {"success": False, "error": "Email and Password are required"}
            
            from .stdlib_builtins import mcn_auth_hash
            hashed = mcn_auth_hash(password)
            
            try:
                self.runtime.query(
                    "INSERT INTO auth_users (email, password) VALUES (?, ?)", (email, hashed)
                )
                return {"success": True, "message": "User registered successfully"}
            except Exception as e:
                err_str = str(e).lower()
                if "unique" in err_str or "duplicate" in err_str:
                    return {"success": False, "error": "Email is already registered"}
                try:
                    self.runtime.query(
                        "INSERT INTO auth_users (email, password) VALUES (%s, %s)", (email, hashed)
                    )
                    return {"success": True, "message": "User registered successfully"}
                except Exception as ex:
                    ex_str = str(ex).lower()
                    if "unique" in ex_str or "duplicate" in ex_str:
                        return {"success": False, "error": "Email is already registered"}
                    return {"success": False, "error": f"Registration error: {str(ex)}"}

        def login_user(payload: dict) -> dict:
            email = payload.get("email")
            password = payload.get("password")
            if not email or not password:
                return {"success": False, "error": "Email and Password are required"}

            try:
                users = self.runtime.query("SELECT * FROM auth_users WHERE email = ?", (email,))
            except Exception:
                try:
                    users = self.runtime.query("SELECT * FROM auth_users WHERE email = %s", (email,))
                except Exception as ex:
                    return {"success": False, "error": str(ex)}

            if not users:
                return {"success": False, "error": "Invalid email or password"}

            user = users[0]
            from .stdlib_builtins import mcn_auth_verify_hash, mcn_auth_create_token
            stored_pwd = user.get("password") or user.get("PASSWORD")
            if not stored_pwd or not mcn_auth_verify_hash(password, stored_pwd):
                return {"success": False, "error": "Invalid email or password"}

            token = mcn_auth_create_token({"email": email, "id": user.get("id") or user.get("ID")})
            return {"success": True, "token": token, "message": "Login successful"}

        # 3. Expose these backend endpoints
        self.register_function("register_user", register_user)
        self.register_function("login_user", login_user)

        # 4. Inject Login and Register UI pages in the UIBindingManager
        self._ensure_ui_integration()
        ui = self.ui_integration.ui_manager

        # --- Login Page ---
        email_in = ui.input("Enter email", id="login_email")
        pass_in = ui.input("Enter password", type="password", id="login_password")
        login_btn = ui.button("Log In", onClick="login_user", id="login_btn")
        login_form = ui.form([email_in, pass_in, login_btn], onSubmit="login_user", id="login_form")
        ui.create_page("Login", "/login", [login_form])

        # --- Register Page ---
        reg_email = ui.input("Enter email", id="register_email")
        reg_pass = ui.input("Enter password", type="password", id="register_password")
        reg_btn = ui.button("Register", onClick="register_user", id="register_btn")
        reg_form = ui.form([reg_email, reg_pass, reg_btn], onSubmit="register_user", id="register_form")
        ui.create_page("Register", "/register", [reg_form])

        return {
            "register_user": register_user,
            "login_user": login_user
        }

    # ── Agent Toolkit Built-ins for LLM & Coding Agent Integration ─────────────

    def _agent_verify(self, code: str):
        from .agent_toolkit import verify_agent_code
        return verify_agent_code(code)

    def _agent_repair(self, code: str, verification_result: Any = None):
        from .agent_toolkit import generate_repair_prompt
        return generate_repair_prompt(code, verification_result)

    def _agent_scaffold(self, template: str = "sales_calendar"):
        from .agent_toolkit import get_agent_scaffold
        return get_agent_scaffold(template)

    def _agent_explain(self, query: str):
        from .agent_toolkit import explain_syntax
        return explain_syntax(query)

