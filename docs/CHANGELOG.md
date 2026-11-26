# Changelog

All notable changes to MCN will be documented in this file.

## [Unreleased]

### Added
- **The Agentic Engineering Stack**: reliable systems of agents and people in five layers. **Model**: fallback models tried in order when a provider fails, and effort. **Harness** (`harness()`): context (system prompt, facts, a context loader), tools, permissions (`allow`, `ask` for a person's approval, `deny`, per-run `limits`, an `approver` function) and guardrails (blocked inputs and outputs, redaction of emails, phones, cards and secrets, length limits, JSON answers, custom checks). **Loop** (`loop()`): plan, execute, retry with the reason for the last rejection, validate (rules, functions or both) and stop (`max_attempts`, `max_seconds`, `until`), on a harness or any function. **Graph** (`graph()`, `graph_run()`, `graph_resume()`): routing, parallel branches with a join, human gates that pause the run until someone approves, rejects or edits, retries, error routes and cycle limits. **Agentic SDLC**: `agent_eval()` gates delivery on pass rate, `stack_check()` and `mcn stack check --min-score` score readiness layer by layer, and every run records a trace (`agent_runs()`, `agent_trace()`, `agent_metrics()`, `mcn stack runs | trace | metrics`). Runs waiting at a human gate are saved to disk and survive restarts and deploys (`agent_waiting()` lists them; each gate is answered once). Tools and graph nodes can be marked `risky` when their names don't say so. Studio's **Agent runs** tab shows waiting steps with Approve and Reject, health metrics and every run's trace. New guide: *The Agentic Engineering Stack*
- **Default test process for web and mobile apps**: `mcn test .` checks the UI contract (every UI call is a real endpoint with the right arguments; forms, buttons and fields are wired; fields are labelled; the layout names real screens). `mcn build` now writes Vitest tests for every screen (loading, load errors with Retry, form submits, failures that keep typed values, buttons, accessible names) and Playwright end-to-end tests for a desktop and a phone browser (`npm run test:e2e`); the Flutter build writes widget tests (forms and buttons while offline, a 320-point phone with large text, dark mode) and an on-device integration test (`flutter test integration_test`). `mcn testplan` writes every case with manual web and phone checklists and a release gate to `tests/TEST_PLAN.md` and `tests/test-cases.json`
- **Hire a builder**: Developer Club members can mark themselves available for work with what they build and a contact link of their choice (never their email); the club site's new **Hire a builder** page lists them with their apps, usage and awards
- **Guides for businesses**: *Your first business tool* (idea to a deployed tool in about 15 minutes), *Security and trust* (a one-page summary for IT and security reviews, with common questions) and *Starter packs by industry* (which template, connectors and features to start from), linked from the website
- **Connectors**: `use "sheets"` (Google Sheets), `"files"` (CSV and Excel), `"sql"` (PostgreSQL, MySQL, SQLite), `"hubspot"`, `"salesforce"`, `"airtable"`, `"slack"` and `"whatsapp"` (Meta Cloud API or Twilio), with short functions that return lists of maps. Without credentials, reads return labelled sample data and writes aren't sent, with one line saying what to set. Studio's **Connect** tab shows each connector's status, saves its settings as workspace secrets (not on hosted Studio), tests them and inserts examples. `mcn add sheets`, `excel` and `mysql`. Fixes Slack's bot-token path, which failed
- **Phone app design settings**: `navbar` (bar, floating, icons, drawer), `header` (standard, large, centered), `cards` (outlined, elevated, flat) and `toasts` (bottom, top) in the `app` block style the Flutter app's navigation, screen headers, cards and `notify()` toasts (now with an icon per kind). Studio's Design panel has a Phone app section; the phone preview rebuilds when one is showing
- **Design settings**: `font`, `corners`, `buttons` and `mode` lines in the `app` block (next to `brand`) set an app's font (any Google Font), corner style, button shape and light or dark mode, on the web and in the Flutter app. Studio's **Design** button above the Preview offers swatches, a colour picker, fonts and toggles; each choice writes its line into `ui/app.mcn` and the preview reloads at once
- **A modern default look for every app**: MCN's violet brand color by default (the `professional` and `minimal` themes are indigo and slate instead of near-black), a softly tinted background, rounder cards with gentle depth, bolder headings, larger KPI numbers and icon tiles, buttons with weight, pill badges, charts in the brand color, a gradient logo tile, and comfortable spacing between what a plain `div` stacks (it had none). The same default color on phones. Templates' first screens open with a `hero` banner
- **Developer Club site, easier to use**: apps are visible straight away (a compact header with the search built in), colour-coded app covers by category with author avatars, a simple filter bar (All, Award winners, Spotlighted, By students, By professionals, plus category, season and sort), result counts with Clear filters, Sign in or your name in the header, "how the club works" only for people who haven't joined, a footer (Verify a certificate moved there), and a cover on each app's page
- **Control policies**: `policy(device, rules)` declares what a device may do (`min`/`max`, `max_on` with automatic switch-off, `cooldown`, `rate`, `hours`, your own `check`, a person's `approve`al, a `safe` value, `audit`), enforced on every change whoever asks (the program, an AI agent's tool call, Studio); refusals raise a clear error and are logged. `emergency_stop()` puts every output in its safe state and refuses changes until released. Studio's IoT panel has a STOP button, approvals with Approve/Reject, and each device's policy. In the virtual lab the rules follow the simulated clock
- **Virtual lab**: `lab("greenhouse")` and `lab("rover")` start simulated worlds whose devices behave like real ones (soil dries in the sun and the pump wets it through a whole day; a robot drives, steers and senses walls and obstacles). Programs drive them with the usual `device()` calls; Studio's IoT panel draws them live with Reset and speed controls, for scripts and the Preview backend alike. Two new templates in a **Physical AI lab** category, Greenhouse Lab and Rover Lab (30 templates)
- **Physical AI guide and roadmap (MCN Physical Intelligence)**: how MCN's sensors, devices, events, agents, workflows and audit log already let an app sense, decide and act (with a tested smart-irrigation example), the three-layer architecture, the Application, Agent and Physical studios, and what's planned: cameras and `vision()`, control policies, Modbus, OPC UA, ROS 2 and fleet telemetry. Also on the website and in the README
- **My club** in Studio's toolbar (and the Build menu) opens your club page directly, beside **Publish**
- **Landing Page (Pulse) template**, the 28th, in a new **Websites** category of the Templates gallery: navbar, gradient hero, features, pricing, reviews, FAQ and a waitlist backend, with a brand colour; it builds to React and Flutter like every template
- **Developer Club showcase**: every marketplace starts with two showcase apps built with the new design elements, **Pulse** (a fitness app) by Praveen P and the **Pulse landing page** by Karthiga R, both of Macincode, with their certificates. The members have no login until an account is created with their email, which then owns the profile, apps and certificates. `MCN_CLUB_SHOWCASE=0` turns it off
- **Landing pages and consumer-style app screens**: a `page` layout without the app frame; landing-page sections `navbar`, `hero`, `logo_cloud`, `feature_grid`/`feature`, `pricing`/`plan` (with a highlighted plan), `testimonials`/`testimonial`, `faq`/`question`, `cta_band` and `site_footer`, whose links scroll to sections; app design elements `avatar`, `list_item`, `progress_ring` and `carousel`; and `brand "violet"` (or a hex color) in the `app` block to color the app in light and dark mode. Every element compiles to the React kit and to native Flutter widgets. `button` takes `icon=` on the web too, and `on_*` handlers on these elements receive the value given with `item=`
- **Developer Club on its own site**: the club's site now has **My club** (join, your projects with notes, scores and usage, certificates, profile) and, for reviewers, **Review** (queue with the rubric beside the code, approved apps with awards and spotlights, seasons with standings, dashboard). Studio's Club tab is replaced by a focused **Publish** dialog (join, pre-flight check, season, launch) and **Build → Open the Developer Club**. The website's landing page has a **Developer Club** button and section
- **Developer Club seasons and scoring**: seasons with a theme and deadline (starting soon, open for entries, judging, results out), entries chosen at launch, awards and certificates carrying the season's name, public Seasons and season pages, a season filter, and admin controls to create seasons and publish results. A five-criterion rubric (overall quality, innovation, technical implementation, use of MCN, use of AI or N/A) scored 1–5 by each reviewer; averages per criterion, season standings with a suggested winner per award and People's Choice from usage; scores private to reviewers, with averages shown to the developer as feedback. Older club databases gain the new columns automatically
- **Developer Club, round two**: redesigned certificates (print-ready A4, a look per kind, emblem and seal, QR code to the verification page, optional signatory with `MCN_CLUB_SIGNATORY`, Add to LinkedIn); usage tracking (uses by other registered members, likes, daily views) with most used / most liked / trending sorting, a public leaderboard of apps and builders, developer profile pages, and the most used apps on the reviewer dashboard; a club site with Marketplace, Leaderboard, Awards and Verify pages; in Studio a Publish button, a step guide, a pre-flight checklist with tips before launching, usage on your approved apps, and a notice when a review decision arrives
- **MCN Developer Club**: students (with their college) and professionals (with their company) join from Studio's **Club** tab, launch the app in their workspace for review (it must parse; reviewers see its type check and app map, and submitted code is never run on the server), and follow reviews. Approved apps are listed in a public marketplace (`/club`) with awards (Best Overall Application, Best Innovation, Best Technical Implementation, Best Use of MCN, Best AI-Powered Application) and spotlights (funding candidate, recognition, showcase), filters and search, and **Open in Studio**. Every developer gets a Certificate of Participation, plus Certified MCN Developer and award certificates, each verifiable and printable at `/club/certificate/<code>`. Reviewers (admins or the `reviewer` role) get a dashboard (members by kind, projects by status, awards, spotlights, top colleges and companies), the review queue with notes, and award and spotlight controls. Runs on hosted Studio; installed Studio forwards to the account server after sign-in
- Fixed: the admin and device sign-in pages weren't included in installed packages
- **The MSG round trip**: MCN prints any syntax tree back as canonical MCN (parsing it gives the same tree, checked on every template and example); `mcn msg apply` writes an edited MSG back to the app, reprinting only the declarations that changed and keeping everything else (comments, spacing) as it was, and refuses stale MSGs; `mcn msg build` builds the web app straight from an MSG with the same output as building from source
- Fixed: `schedule name at "cron"` blocks crashed the parser (it had no code for them); they now parse and run
- **MCN's agents work with any model**: `mcn change`, `mcn generate`, the agent team and Studio's Agent run on Claude, OpenAI, Gemini, OpenRouter, a local model in Ollama, or any OpenAI-compatible server (`--provider`, `--model`, `--api-key`, `--base-url`; `ai_provider`/`ai_model`/`ai_base_url` in config; or whichever key is set). One adapter (`mcn.ai.llm`) with the same tool-calling loop for every provider; the researcher's web search and direct PDF reading stay Claude-only, and `mcn add pdf` sends PDF text to other models
- **MCN Semantic Graph (MSG)**: `mcn describe --msg` gives a versioned (`msg_version` 1.0), canonical model of the app: the semantic graph (declarations with typed signatures, edges, issues) plus every file's complete syntax tree and exact source, each node pointing into its subtree with `ast_ref`. Published JSON Schema (`--msg-schema`); round-trips to the parser's AST and the original files (checked on every template); `semantic_graph` in the agent interface and MCP server
- **Database explorer in Studio**: the Database page is a tree of tables (this app's tables first, others apart) with row counts and columns; clicking a table shows its schema with **Show rows** and **Write a query**; the SQL console runs with Cmd/Ctrl+Enter and shows a results grid with the row count and time, column headers even for empty results, and changed-row counts for updates
- **One place for AI in Studio**: the Generate, AI Copilot Studio, AI Backend Agent and "Wire a Process" dialogs, which each regenerated or rewrote whole files, are replaced by the Agent panel; **New app** takes attachments (specs, flowcharts, mockups) and **Fix with the Agent** hands an error to **Change**. Removed `/api/agent/enhance` (whole-file rewrites)
- **Clearer Studio pages and dialogs**: every right-panel page (Database, IoT, AI calls, Terminal, Build, REPL) has the same header saying what it's for, with plain names and empty states; the preview's footer only shows under Preview; dialogs share one calm style; the header's duplicate Web/Mobile/REPL switch is gone; menus use plain words; the feedback dialog says what it does. New templates show up without restarting Studio
- **Studio looks and works like an AI editor**: an **Agent** chat beside the code (Cmd/Ctrl+L) with **Change** (a checked patch you review and apply), **Ask** (answers from your code using only read-only operations) and **New app** (the agent team) modes, steps shown as the agent works, and a key prompt when no Claude key is set. A calmer neutral theme with MCN's coral as the one accent, shorter panel names, and the Copilot button now opens the Agent
- **Phone calls with Twilio**: `voice_say`, `voice_hangup` and `voice_transfer` answer Twilio voice webhooks with TwiML; `twilio_call` starts an outgoing call through Twilio's REST API; `twilio_request_ok()` checks `X-Twilio-Signature` (using `MCN_PUBLIC_URL`). Endpoints accept form-encoded posts and can answer with any content type with `respond(body, content_type, status)`
- **Voice Agent Builder template**: AI phone agents on Twilio, each with its own number, greeting, instructions, voice and transfer number; a call simulator that runs the same steps as a real call and shows the TwiML; transfers to a person; silence handling; a call log with transcripts; a setup screen with the webhook addresses and a "call me" test. 11 tests; builds to React and Flutter
- Fixed: a screen whose only labelled form field was a `select` (or file upload) failed to type-check in React because `Label` wasn't imported
- **The agent interface**: change an app through structured operations instead of rewriting files. `inspect`, `find`, `explain`, then `create` / `modify` / `remove` declarations as a patch (endpoints go into their service, code into its module, a new table into the module's `owns`, a screen into navigation), `validate` it (parse and type errors, new problems in the app map, what it affects, staying inside a module), `test` it against a fresh database, and `execute` it only when it passed both, was approved, and the files haven't changed since. `mcn op <operation>` on the command line (`--json` for tools), `Workspace` and `AGENT_TOOLS` in Python
- **`mcn mcp`**: the agent interface as an MCP server (stdio), so Claude Code, Claude Desktop, Cursor and other MCP clients can inspect an MCN app and change it through validated, tested patches. Tools: `inspect`, `find`, `explain`, `create`, `modify`, `remove`, `validate`, `test`, `show`, `patches`, `language_guide`, plus `execute` with `--allow-execute`. Read-only tools are annotated; `--print-config` prints the client settings. No extra dependency
- Studio's AI changes go through the agent interface: the agent's operations stream in, then the summary, validation, what it affects, test results and diff, and nothing is written until you click **Apply change**. `/api/agent/change` and `/api/agent/change/apply`
- **`mcn change "<request>"`**: Claude changes the app using only those operations as tools, adds a test, and validates and tests its patch until both pass; you see the diff, what it affects and the test results, and approve before anything is written
- **The agent team builds modules in parallel**: for an app with several areas the architect splits it into modules (owned tables, endpoints, screens), one builder per module writes at the same time, the team assembles the files and navigation, sends a module back to its builder when the map finds it writing another module's table or calling an endpoint nobody built, and routes QA's `[module]` fixes to those modules in parallel. Progress per module in the CLI and Studio
- A module can span files: the same `module` in `backend/` and `ui/` puts its screens and endpoints together on the map
- **`mcn describe`**: a map of the app read from source (tables, services, endpoints with auth and the tables they read and write, functions, contracts, workflows, tests, screens, navigation) with the edges between them, as text or `--json`; it reports calls to missing endpoints (including a table screen's generated create/update/delete calls), navigation to missing screens, SQL on undefined tables, and unused endpoints. `--strict` for CI
- **`mcn impact`**: what changing a table, endpoint, function, contract or screen affects (by name, `kind:name`, `file:line`, or `--changed` from git), and which tests cover it
- The agent team's QA lead gets the map's issues, and after each fix, what changed and what that affects
- **Typed endpoint parameters**: `endpoint add(customer: str, amount: float, who: Customer)`. Every call is checked before the endpoint runs (text like `"42"` is accepted for an `int`); wrong or missing values get a 400 naming the parameter. Contracts work as types. The type checker uses the types inside the endpoint and reports unknown types; `mcn check --strict` requires a type on every endpoint parameter. The map shows them
- **Modules**: `module billing` / `owns invoices` blocks. Their code runs as if written at the top level; `mcn describe` reports code that writes another module's table and tables owned twice, and lists each module's members and the modules it depends on. `mcn impact` names the modules a change reaches, takes a module as a target, and `--module NAME` exits with code 1 when a change goes outside that module, so several agents can work on one app at once
- Table screens offer only the actions the backend has: **New**, **Edit** and **Delete** appear when `create_`/`update_`/`delete_<item>` exists and the table's columns supply its parameters, and show the server's error if one fails. Before, every table showed all three, even when the endpoints didn't exist
- The Construction template has full create, edit and delete on every table (new `update_*`, `delete_procurement`, `update_approval`, `delete_approval` endpoints) and typed endpoints that pass `mcn check --strict`
- Fixed: table screens guessed endpoint names with bad plurals (`ResourcesTable` called `create_resourc`); they now prefer the backend's real endpoint names
- **No more simulated AI features**: `agent("think", …)` calls the model with the agent's role, conversation memory and tools (via `agent_run`), and coordinators combine their sub-agents' real answers; pipeline `ai_classify`/`ai_extract` use `classify()`/`extract()` (per item for lists, function steps, unknown steps are errors); `datasource()` reads files, PDFs and web pages and answers from the most relevant passages with `rag()`; `translate()` has AI write MCN and checks it with the parser (offline patterns now produce today's syntax, and `use "natural"` runs code in the program's scope); `use "workflows"` steps run the functions they name, with retries; `use "integrations"` syncs Salesforce through its REST API and any HubSpot object; unknown `agent`/`pipeline`/`datasource` operations explain the valid ones instead of returning "simulated"
- Removed fake model catalogs and dead simulated modules (`mcn_ai_models.py`, `mcn_cli_enhanced.py`, the runtime's unused AI helpers)
- **Real fine-tuning**: `fine_tune(base_model, data, name, options)` checks and converts examples (CSV, JSON, JSONL or an MCN list) to chat format, uploads them and starts a job on OpenAI's fine-tuning API; `get_training_status(name)`, `cancel_fine_tune(name)` and `fine_tuned_models()`; `ai()` and `llm()` use the model by name once it's trained. Replaces a simulation that never trained anything. `use "ai_v3"`'s `train` and `run` now call the real code
- **Single sign-on for services**: `auth "sso"` signs people in with Okta, Microsoft Entra ID, Google Workspace, Auth0, Keycloak or any OpenID Connect provider (PKCE, nonce, signature, issuer and audience checks; no server-side state, so it works on serverless hosts). `current_user()` has `sub`, `email`, `name` and `roles`; the generated web app redirects to sign-in and keeps the session token. `mcn add sso`
- **Automatic audit logs**: `audit` in a service logs every call (actor, endpoint, masked arguments, status, duration, IP) to the tamper-evident log; `mcn audit-log verify` and `mcn audit-log export --format ocsf|jsonl|csv`; `MCN_AUDIT_WEBHOOK` streams OCSF events to a SIEM. The audit log now reads only its last entry per write
- **Deploy to AWS and Cloudflare**: `mcn deploy --target aws [--region]` runs one container (web app at `/`, API at `/api`) on AWS App Runner in your account; `--target cloudflare` serves the web app from Cloudflare and runs the API in a Cloudflare container. `MCN_DEPLOY_SOURCE` can point at a local checkout
- **The agent team**: `mcn generate --team` and Studio's Generate dialog run a researcher (with web search), architect, designer, builder and QA lead. QA type-checks, calls every endpoint, builds the web app and, in Studio, opens every screen in headless Chrome (`mcn add browser-qa`), then sends fixes back to the builder up to twice
- Landing page: an "own your software" section with a tool-stack cost estimator, what every MCN app comes with, and FAQ entries on AI app builders, SSO and audit logs, and AWS/Cloudflare deploys
- Hosted Studio limits sign-in attempts (per account and per network address), sign-ups, sign-in code requests and wrong codes, answering 429 with `Retry-After`; `MCN_TRUST_PROXY=1` behind a reverse proxy
- The admin panel shows the installed MCN version instead of a fixed "3.0.0"; removed the unused `static/js/admin.js`
- **Generated code you'd commit**: `mcn build` and Studio's App view produce typed, lint-clean, formatted and tested projects
  - React: state typed from its starting value and from backend tables (`Order[]` from `SELECT * FROM orders`), `BackendValue` instead of `any`, a typed API client, and screens using kit components such as `<Stat>`
  - Each screen shows a loading bar and load errors with Retry; failed actions show an error notification; independent backend calls run in parallel (`Promise.all` / `Future.wait`)
  - React projects include ESLint, Prettier and Vitest with a smoke test per screen (`npm run lint`, `format`, `test`, `typecheck`); output is Prettier-formatted once dependencies are installed
  - Flutter: typed state fields, `flutter_lints` with no blanket ignore list, `dart format`, and a widget smoke test per screen
  - UI kit: no `any`, lint-clean and Prettier-formatted; new `LoadStatus`, richer `Stat` (icon, tone, change), `Badge` variants
- `MCN_BACKEND_PORT` moves Studio's preview backend off 8080
- **Accounts across installs**: installed Studio has no accounts of its own; hosted Studio (`mcn studio --hosted`, `MCN_STUDIO_MODE=hosted`) requires sign-in, gives each person a workspace and is the account server for installed copies
  - Installed Studio's **Sign In** and `mcn login` / `mcn whoami` / `mcn logout` sign in through the browser with a device code; the token stays in `~/.mcn/credentials.json`
  - Admins see each user's signed-in computers at `/admin` and can sign them out; `MCN_ADMIN_EMAILS` makes the first admins, `MCN_STUDIO_SIGNUP_DOMAINS` limits sign-up
  - Admin pages escape user-supplied text, and sign-up checks the email address
- **MCN UI kit** (`mcn/ui-kit/react`): one component library for exported apps and Studio's preview
  - App frame: collapsible sidebar with groups, mobile drawer, breadcrumb, ⌘K search, notification bell, dark mode, footer
  - `data_table` (search, column filters, sorting, pagination, table/grid/list views, CSV export, row actions), `kanban`
  - SVG charts: `bar_chart` (multi-series, stacked), `line_chart`, `area_chart`, `pie_chart`, `donut_chart`, `sparkline`
  - `chat` / `chat_widget`, `agent_builder`, `workflow_builder`, `breadcrumb`, `empty_state`, `notify()`
  - `app` blocks take `footer` and `logo`; `nav` items take `group`
- **Live preview**: Studio runs the actual compiled app in the browser with the kit, against the running backend (it used to show an approximation with sample data)
- Templates: Operations Dashboard, AI Agent Builder, Workflow Automation, Data Labeling Studio, ML Training Lab (23 in total)
- **`agent_run(prompt, options)`**: Claude calls MCN functions as tools. Parameters become the tool schema; MCN runs the loop and returns `{reply, tool_calls, steps}`. The AI Agent Builder template's tools (search docs, look up customers, create tasks, draft emails, notify the team) now really run, and `chat` shows the tools used under each reply
- **Mobile apps compiled from MCN components**: `ui/app.mcn` compiles to Flutter screens with state, handlers, endpoint calls and navigation, instead of a separate screen manifest
- `kanban` cards move by touch (drag the grip) and keyboard (← →), with screen-reader announcements
- **Template gallery** in Studio: a searchable, categorized gallery from the left bar, the Templates menu and the welcome screen, shown once to newcomers
- Flutter apps are native Material 3: bottom navigation (rail on tablets, drawer beyond five sections), a page history per tab with back navigation, collapsing large titles, pull to refresh, list rows that open detail pages and swipe to delete, kanban columns that snap per screen, adaptive switches and dialogs, haptics, the web kit's Lucide icons and fl_chart charts. Needs Flutter 3.27 or newer
- Studio's App view runs the real Flutter app in the phone frame (built for the web from `ui/app.mcn` when Flutter is installed, the components at phone size otherwise), replacing hard-coded mock screens
- Studio's file explorer shows nested folders (`frontend/src/components/ui`) instead of a flat list
- **Deploy to Vercel**: `mcn deploy --target vercel [--prod]` and Studio's **Build → Deploy** put the React app and its backend (at `/api`) online at one URL; settings come from `.env`, with a stable `MCN_AUTH_SECRET`
- **IoT hardware**: the same `device()` code is simulated in Studio and drives real hardware
  - Drivers: `gpio` (Raspberry Pi pins, DHT sensors, MCP3008), `serial` (Arduino, ESP32, Pico over USB), `mqtt` (ESP32, Tasmota, Zigbee2MQTT, Home Assistant) and `http`
  - 28 device types; `on`, `off`, `toggle`, `write`, `watch`, `list` and `remove`
  - `mcn iot firmware arduino|esp32` writes board firmware; `mcn iot ports`; `mcn iot service` starts an app when a Pi boots; `mcn add iot`
  - `MCN_IOT_SIMULATE`: simulate, require hardware, or fall back to simulation
  - Studio's IoT Simulator updates live, controls every device type, and shows and drives the devices of the running backend
  - Smart Home template rebuilt on real devices and automations; Telemetry Hub takes readings over HTTP and MQTT and sounds an Arduino alarm
- **Security**
  - `auth "token" | "jwt"` and `public ...` in services; `current_user()` in endpoints
  - Check functions: `validate`, `escape_html`, `sanitize_html`, `is_email`, `is_url`, `password_strength`, `rate_limit`, `require`, `secure_token`, `safe_equals`, `mask`, `audit_log`, `verify_audit_log`
  - `mcn audit`: finds SQL injection, hard-coded secrets, request-controlled file paths and URLs, weak password hashing, open services and plain-http URLs
  - Servers send security headers, rate-limit (`MCN_RATE_LIMIT`), cap body size (`MCN_MAX_BODY_BYTES`) and restrict CORS with `MCN_CORS_ORIGINS`
  - Generated React and Flutter apps and Studio's preview send a bearer token

### Fixed
- Labelled fields in the React app weren't tied to their labels (the label pointed at an id the input didn't have), so screen readers couldn't name them
- The phone landing-page navbar overflowed on narrow screens; the title and button now shorten instead
- `mcn/ui-kit/react/src/lib` and `mcn/ui-kit/flutter/lib` were excluded by `.gitignore`'s `lib/` rule, so fresh clones built React apps that couldn't resolve `@/lib/utils`
- A `device("watch", ...)` handler that takes no parameters (`function steer()`) failed on every change; it's now called without arguments
- The MCN printer behind the MSG round trip kept `brand` and the `page` layout (it dropped the first and printed `page` as `main`)
- The club site's first step pointed to Studio's old Club tab; counts like "1 endpoints" read correctly
- `accordion_item "Title"` now shows its title (it showed "Item 1") on the web and on phones; stat units on phones are spaced and muted like the web ("64 bpm"); added fitness and health icons (`Footprints`, `HeartPulse`, `Dumbbell`, `Salad`, `Apple`, `Bike`, `Watch`, `Quote`, `Medal`, `Gift`, `Crown`, `CalendarCheck`) on both
- Exported apps read `.data` from an unresolved promise (`items = list_tasks().data` left lists empty)
- State read right after an assignment in a handler saw the old value
- Endpoint calls with literal arguments sent `arg0` instead of the parameter name (the backend is now consulted)
- A handler named after a JavaScript keyword (`on delete`) produced invalid code
- `a or b` was typed as a boolean by `mcn check`
- UI attributes can use keyword names (`chat endpoint=ask`)
- **Security:** the built-in HTTP server let requests call any function, including built-ins such as `query` and `write_file`; only declared endpoints are reachable now
- **Security:** tokens were signed with a built-in default secret when `MCN_AUTH_SECRET` wasn't set; each install now generates its own
- The IoT Simulator didn't show the devices of a running backend, and the IoT templates didn't use `device()`
- Pressing Run reset the IoT Simulator's demo devices, and running a script again doubled its `watch` handlers
- Studio's deploy dialog couldn't be opened from any menu
- **Servers stopped answering after about 100 requests**: the statement limit was shared by every request for the life of the process. Each run, request, `watch` handler and test now gets its own budget (default 5 million statements, `MCN_MAX_STEPS`)
- **Export Flutter Package** downloaded the React project; it now holds the Flutter app, the backend and its Docker files, and a README
- The App view hid `ui/app.mcn`, the source of the Flutter app, and kept writing a stale `ui-manifest.json`
- MCN's internal databases (`mcn_auth.db` and others) were created in the project folder; they're in `~/.mcn/data` now
- Flutter stat cards broke words on narrow phones
- Studio's backend wrote its database outside the workspace, so DB Explorer showed different data
- `log`, `str`, `+` and `{interpolation}` printed `True`, `None` and `{'a': None}`; they now print `true`, `null` and `{a: null}`, as MCN writes them
- The Flutter runtime and board firmware were missing from installed packages
- Docs pages could show a stale copy after an update (the build now versions its files)
- **Security:** serving a file without a `service` ran the whole script per request and returned its variables; it now serves nothing

### Changed
- The Developer Club site uses no emojis and calmer, low-saturation app covers (a monogram on a muted category tint) in the club's own colours
- Generated React apps depend only on React: the kit replaces recharts, sonner, lucide-react, react-router, clsx and tailwind-merge

## [2.4.0] - 2026-11-03

### Added
- `mcn init` creates a working full-stack project (backend with tests, UI, README, `mcn.json`); `mcn validate` checks every `.mcn` file in it
- `mcn studio [folder]` opens a project folder in Studio; `mcn vscode` installs the bundled VS Code extension
- `mcn check` reports syntax errors and names that are never defined (with "Did you mean" hints), and `--json` output for editors and CI
- VS Code extension: language server packaged inside it, errors underlined as you type, `Generate App with AI` runs `mcn generate`
- `mcn serve file.mcn`: GET and POST for every endpoint, port taken from the service, `GET /` route list, `--postman` opt-in
- `sleep(seconds)` and `now_ms()` built-ins; built-ins callable as methods (`text.contains("a")`)
- Every example and use-case is run twice and checked in CI (`tests/test_examples_run.py`)

### Fixed
- `task` / `await` never ran tasks; they now run in parallel and `await` results work by name or position
- The runtime silently pre-created `users`/`tasks` tables, overriding a script's own `CREATE TABLE`
- `query(sql, "one value")` bound each character; objects and lists are stored as JSON
- The ML module failed to import (syntax error); `train`/`fine_tune` accept a parameters object
- Type errors in operators (`5 > null`) now report the line and a hint
- Flutter build failed from a pip install (`mcn.fullstack` wasn't packaged)
- Studio no longer deletes or overwrites files in a project folder opened with `mcn studio <folder>`
- `trigger()` gives up on unreachable hosts after 5s instead of 30s
- The wheel no longer ships `node_modules`, Studio's workspace or scratch files (17 MB → 1 MB)
- MCN's own logs and package metadata live in `~/.mcn`, not the project folder

### Changed
- One version number everywhere (`mcn/version.py`)
- Scripts using an API that was never built moved to `examples/legacy/`

## [2.0.0] - 2025-10-07

### Added
- Complete MCN interpreter with lexer, parser, and runtime
- AI integration with multiple model support
- Database connectivity (PostgreSQL, MongoDB)
- HTTP client and server capabilities
- Async task system with await functionality
- Package system for extensions
- Type checking system
- Enhanced error logging and debugging
- VS Code extension support
- Web playground for online testing
- Docker and Kubernetes deployment configs
- Comprehensive documentation and examples

### Features
- Variables and expressions
- Control flow (if/else, for, while)
- Functions with parameters and return values
- Exception handling (try/catch/throw)
- Built-in functions (log, echo, query, ai, etc.)
- File operations (read, write, append)
- Environment variable access
- HTTP requests and responses
- Email sending capabilities
- Data encoding/decoding (base64, hashing)
- Date/time operations

### Developer Experience
- Zero-setup execution with `python run_mcn.py`
- Interactive REPL mode
- API server mode
- Cross-platform support (Windows, macOS, Linux)
- Rich error messages with suggestions
- Performance monitoring and logging

## [1.0.0] - 2025-08-03

### Added
- Initial MCN prototype
- Basic scripting capabilities
- Simple business automation features
