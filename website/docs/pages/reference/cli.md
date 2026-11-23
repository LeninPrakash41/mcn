# CLI reference

Every command is a subcommand of `mcn`. Run `mcn <command> --help` for the full option list.

## Projects

| Command | What it does |
|---|---|
| `mcn init <name>` | Create a full-stack project: backend with tests, UI, README, `mcn.json`. Refuses a non-empty folder |
| `mcn validate [--path .]` | Check every `.mcn` file in a project (skips `frontend/`, `node_modules/`) and that `mcn.json`'s files exist |
| `mcn studio [folder] [--port 5003] [--host 127.0.0.1]` | Open MCN Studio. With a folder, edits that project; without, Studio's own workspace. Aliases: `playground`, `ide` |
| `mcn studio --hosted --host 0.0.0.0` | Run a shared, multi-user Studio: everyone signs in, admins manage users at `/admin`. See [accounts](#/guide/accounts) |
| `mcn vscode` | Install the VS Code extension bundled with this version |

## Running code

| Command | What it does |
|---|---|
| `mcn run <file>` | Run a script. Errors print the line, a caret and a hint; exit code 1 on error |
| `mcn repl` | Interactive prompt |
| `mcn serve <file or folder>` | Serve endpoints as an HTTP API (GET and POST). Options: `--port` (default: the service's `port`, else 8080), `--host` (default 127.0.0.1), `--postman` |

## Quality

| Command | What it does |
|---|---|
| `mcn test <file or folder> [-v]` | Run `test` blocks. Exit code 1 if any fail |
| `mcn test .` | In a project: the backend's `test` blocks, then the UI contract (every UI call is a real endpoint, forms and fields are wired and labelled). See [testing](#/guide/testing) |
| `mcn testplan [project] [--out DIR]` | Write the default web and phone test cases, manual checklists and release gate to `tests/TEST_PLAN.md` and `tests/test-cases.json` |
| `mcn check <file>` | Syntax errors, never-defined names and type problems, without running |
| `mcn check --json <file>` | The same as JSON: `{"file", "diagnostics": [{kind, message, line, col, length, hint, severity}]}` |
| `mcn check --strict <file>` | Treat warnings as errors, and require a type on every endpoint parameter |
| `mcn audit [file or folder]` | Find security problems: SQL injection, hard-coded secrets, open services and more. See [security](#/guide/security) |
| `mcn audit --json` / `--fail-on high\|medium\|low` | JSON output for CI / the lowest severity that fails (default `medium`) |
| `mcn fmt <file or folder>` | Print formatted code |
| `mcn fmt --write <path>` | Format in place |
| `mcn fmt --check <path>` | Exit 1 if anything needs formatting (for CI) |
| `mcn describe [folder] [--json] [--strict] [--msg [--no-ast]] [--msg-schema]` | Map the app: tables, endpoints, screens, tests and how they connect, plus problems such as calls to missing endpoints. `--msg` gives the MCN Semantic Graph (versioned JSON with every file's syntax tree); `--msg-schema` its JSON Schema. See [building with AI agents](#/guide/ai-agents) |
| `mcn impact <name>... \| --changed [--base REF] [--module NAME] [--json]` | What changing a table, endpoint, function, screen or module would affect, and which tests cover it. With `--module`, exit code 1 if anything outside that module changed |

## Full stack

| Command | What it does |
|---|---|
| `mcn build <ui-file> [--out frontend]` | Compile MCN components to a React + Vite + Tailwind + shadcn/ui project |
| `mcn generate "<description>"` | Write a backend and UI with Claude, then validate them. Options: `--out DIR`, `--port`, `--build`, and `--provider`, `--model`, `--api-key`, `--base-url` to pick any model with tool calling |
| `mcn generate --team "<description>"` | Have the agent team research, plan, design, build and test the app; an app with several areas is built as modules, in parallel. `--no-research` skips web search. See [the agent team](#/guide/ai) |
| `mcn op <operation> [args] [--dir DIR] [--json]` | The agent interface: `inspect`, `find`, `explain`, `create`, `modify`, `remove` (build a patch), `validate`, `test`, `show`, `patches`, `execute --yes`. Options: `--source FILE\|-`, `--patch ID`, `--module`, `--service`, `--nav`, `--reason`, `--strict`. See [building with AI agents](#/guide/ai-agents) |
| `mcn mcp [--dir DIR] [--allow-execute] [--print-config]` | Serve the agent interface over MCP (stdio) for Claude Code, Claude Desktop, Cursor and other agents. `execute` is offered only with `--allow-execute`; `--print-config` prints the client settings JSON |
| `mcn msg apply <file.json> [--dir DIR] [--dry-run] [--force]` | Write an edited MCN Semantic Graph back to the app: only changed declarations are reprinted, everything else keeps its text. Refuses if the files changed since the MSG was made |
| `mcn msg build <file.json> [--out DIR]` | Build the web app straight from an MSG, without touching any `.mcn` files |
| `mcn change "<request>" [--dir DIR] [--yes] [--provider P] [--model M]` | An AI agent changes the app through the agent interface: it builds a patch, validates and tests it, and you approve it before it's written |
| `mcn deploy --target vercel [--name] [--prod]` | Put the React app and its backend (at `/api`) on Vercel. `--stage-only` writes the Vercel project without uploading. See [deploying](#/guide/deploy) |
| `mcn deploy --target aws [--region R] [--name]` | Run the app on AWS App Runner in your account, in the region you choose |
| `mcn deploy --target cloudflare [--name]` | Serve the web app from Cloudflare and run the API in a Cloudflare container |
| `mcn deploy [folder] [--target zip\|docker] [--name] [--out]` | Package a project as a zip with Docker files |
| `mcn audit-log verify` | Check that the audit log of `audit` services hasn't been changed |
| `mcn audit-log export [--format ocsf\|jsonl\|csv] [--out FILE]` | Export the audit log, e.g. OCSF events for a SIEM |

## Packages

| Command | What it does |
|---|---|
| `mcn packages list` | Every available package |
| `mcn packages info <name>` | A package's functions and descriptions |
| `mcn install <name>` | Check a bundled package is available |
| `mcn install --path <dir> [--name]` | Install a package from a local folder into `mcn_packages/` |
| `mcn packages remove <name>` | Uninstall |
| `mcn new-package <org/name> [--path] [--author] [--description]` | Scaffold a new package |

## Hardware

| Command | What it does |
|---|---|
| `mcn add iot` | Install hardware support: Raspberry Pi GPIO, USB serial and MQTT |
| `mcn iot firmware arduino [--out DIR]` | Write the USB firmware sketch for Arduino, ESP32 and Pico (`driver: "serial"`) |
| `mcn iot firmware esp32 [--out DIR]` | Write the WiFi + MQTT sketch for ESP32 (`driver: "mqtt"`) |
| `mcn iot ports` | List boards plugged in over USB |
| `mcn iot service <file> [--serve] [--port]` | Write a systemd unit that starts the app when a Raspberry Pi boots |
| `mcn stack runs [--limit N] [--json]` | The latest agent runs (loops, graphs, evals) with status, attempts and time. See [the Agentic Engineering Stack](#/guide/agentic-stack) |
| `mcn stack trace <run_id>` | Every step of one run: plan, model calls and fallbacks, tools, permissions, guardrails, gates |
| `mcn stack metrics` | Success rate, retries, tool errors, guardrail blocks and model fallbacks |
| `mcn stack check <file> [--min-score N]` | Score each harness and graph a file defines against the stack; exit code 1 below the score (for CI) |

See [IoT and hardware](#/guide/iot).

## Account

| Command | What it does |
|---|---|
| `mcn login [--url URL] [--no-browser]` | Sign this computer in to your MCN account: shows a code and opens the browser to approve it |
| `mcn whoami` | Show the signed-in account |
| `mcn logout` | Sign this computer out, on the account server too |

See [accounts and hosted Studio](#/guide/accounts).

## Configuration and logs

| Command | What it does |
|---|---|
| `mcn config set <key> <value>` | Save a setting, e.g. `api_key` |
| `mcn config get <key>` / `mcn config show` | Read settings (secrets are masked) |
| `mcn logs [--type errors\|debug\|all]` | Show MCN's own logs from `~/.mcn/logs` |
| `mcn --version` | Print the version |

## Exit codes

`0` means success. `1` means an error, a failing test, a check that found problems, or files that need formatting — so every command can gate a CI step.
