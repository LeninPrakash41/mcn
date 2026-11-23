# Testing

Tests live in the same file as the code they check, in `test` blocks. `mcn run` skips them; `mcn test` runs them.

```mcn
function grade(score)
    if score >= 90
        return "A"
    if score >= 70
        return "B"
    return "C"

test "high scores get an A"
    assert grade(95) == "A"

test "boundaries"
    assert grade(90) == "A"
    assert grade(70) == "B"
    assert_equal(grade(10), "C")
```

```bash
mcn test grades.mcn          # one file
mcn test tests/ --verbose    # every .mcn file in a folder
```

```output
grades.mcn
  ✓ high scores get an A  (0.0 ms)
  ✓ boundaries  (0.0 ms)

  All 2 test(s) passed.
```

The exit code is non-zero when a test fails, so `mcn test` works in CI.

## Assertions

`assert condition` fails when the condition is false. The helpers give clearer failure messages:

| Helper | Passes when |
|---|---|
| `assert_equal(a, b)` / `assert_not_equal(a, b)` | `a == b` / `a != b` |
| `assert_truthy(x)` / `assert_falsy(x)` | `x` is truthy / falsy |
| `assert_null(x)` / `assert_not_null(x)` | `x` is / isn't null |
| `assert_contains(list_or_text, item)` / `assert_not_contains(...)` | The item is / isn't in it |
| `assert_gt`, `assert_gte`, `assert_lt`, `assert_lte` | Numeric comparisons |
| `assert_len(x, n)` | `len(x) == n` |
| `assert_type(x, "string")` | `x` has that type: `string`, `number`, `bool`, `list`, `object` or `null` |
| `assert_throws(fn)` | Calling `fn` raises an error |

## Testing an API

Endpoints are functions, so test them directly — no server needed:

```mcn
query("CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, name TEXT)")

service items_api
    port 8080

    endpoint add_item(name)
        if not name
            return {success: false, error: "Name is required"}
        query("INSERT INTO items (name) VALUES (?)", (name,))
        return {success: true}

test "names are required"
    assert add_item("").success == false

test "items are saved"
    add_item("Lamp")
    assert len(query("SELECT * FROM items WHERE name = ?", ("Lamp",))) > 0
```

> **Note** Tests use the same `mcn_data.db` as the program. Write tests that don't depend on the database starting empty, or run them from a scratch folder.

## Static checks

`mcn check` finds syntax errors, misspelt names and type problems without running anything — fast enough for a pre-commit hook:

```bash
mcn check backend/main.mcn
mcn validate                # every .mcn file in the project
```

## Web and mobile apps

Every MCN app gets a default test process for its web and phone versions. MCN reads `ui/app.mcn` (its screens, forms, fields, buttons, the endpoints each handler calls and the navigation) and writes the tests from that, so they change when the app does. You write the backend's `test` blocks; MCN writes the rest.

| Layer | What it checks | Command | Written by |
|---|---|---|---|
| 1. Backend | Endpoint logic | `mcn test backend/main.mcn` | you, in `test` blocks |
| 2. UI contract | Every call from the UI is a real endpoint with the right number of arguments; forms and buttons have handlers; fields are bound to state and labelled; the layout names real screens | `mcn test .` | MCN, no Node or Flutter needed |
| 3. Web screens | Each screen renders, loads from its endpoint, shows a load error with Retry, submits its forms to the right endpoint, keeps typed values when sending fails, presses its buttons, and names its fields and buttons for screen readers | `npm test` | `mcn build` → `src/test/flows.test.tsx` (Vitest) |
| 4. Web end to end | The real app opens with its title, every navigation item works, no uncaught errors, in a desktop and a phone-sized browser | `npm run test:e2e` | `mcn build` → `e2e/app.spec.ts` (Playwright) |
| 5. Phone screens | Forms and buttons work while the backend is unreachable, every screen fits a 320-point phone with large text, and renders in dark mode | `flutter test` | Studio's App build → `test/flows_test.dart` |
| 6. Phone on a device | The real app opens on an emulator or phone and every section shows | `flutter test integration_test` | → `integration_test/app_test.dart` |
| 7. Manual and release | Browsers, keyboard and screen readers, back button, rotation, safe areas, offline, the release gate | `TEST_PLAN.md` | `mcn testplan` |

```bash
mcn test .                  # backend tests, then the UI contract
```

```output
UI contract — ui/app.mcn
  ✓ 2 screen(s): every call is a real endpoint, forms have handlers, fields have labels
  17 default test cases (14 automated in the web and mobile builds). `mcn testplan` writes them to TEST_PLAN.md
```

A broken contract fails `mcn test` before anything is built:

```output
UI contract — ui/app.mcn
  ✗ OrderForm: calls add_ordr(), which isn't an endpoint in the backend
  ✗ OrderForm: field bind=qty but there's no `state qty`
  ! OrderForm: a field bound to notes has no label (screen readers can't name it; tests can't find it)
```

**The web tests** run against a mocked backend, so they need no server:

```bash
mcn build ui/app.mcn --out frontend
cd frontend && npm install
npm test                                  # Vitest: screens and flows
npx playwright install && npm run test:e2e   # start the backend first (mcn serve backend/main.mcn)
E2E_BASE_URL=https://my-app.vercel.app npm run test:e2e   # test a deployed app
```

**The phone tests** run offline (backend calls fail, and each screen must show that rather than crash). The integration test runs the real app against your backend:

```bash
cd mobile
flutter test
flutter test integration_test --dart-define=MCN_API_URL=http://10.0.2.2:8080   # Android emulator
```

**The plan.** `mcn testplan` writes `tests/TEST_PLAN.md` and `tests/test-cases.json`: every case with its steps, expected result, platforms and which generated test automates it, plus manual checklists for the web and for phones and a release gate. The web and phone builds include the same `TEST_PLAN.md`.

```bash
mcn testplan                # or: mcn testplan path/to/project --out qa/
```

The generated files are rewritten on every build. Put your own tests next to them in other files (`src/test/*.test.tsx`, `e2e/*.spec.ts`, `test/*_test.dart`). Give every `input` a `label`: it's what screen readers announce and what the tests use to find the field.
