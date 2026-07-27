# Budgeting App (`v2`) — Full Documentation

A personal budgeting tool that pulls bank transactions from **Plaid**, stores them
in a local **SQLite** database, and renders a **spending report** (a donut chart +
table) for the current month. It can run as a one-shot CLI script or as a small
password-gated local **Flask** web app.

---

## 1. What it does, end to end

```
        ┌────────────┐     transactions_sync      ┌──────────────┐
        │   Plaid    │  ───────────────────────▶  │  sync.py     │
        │  (bank)    │  ◀───  cursor pagination    │ run_sync()   │
        └────────────┘                             └──────┬───────┘
                                                          │ added / modified / removed
                                                          ▼
                                                   ┌──────────────┐
                                                   │   db.py      │
                                                   │ apply_updates│ ── writes ──▶  budget.db (SQLite)
                                                   └──────────────┘                 ├─ transactions
                                                                                    └─ sync_state (cursor)
                                                          ▲
                                    reads budget.db       │
        ┌────────────┐   render_report()   ┌──────────────┐
        │  Browser   │ ◀── HTML page ────── │  report.py   │
        └────────────┘                      └──────────────┘
                 ▲                                  ▲
                 │ opens                            │ called by
        ┌────────┴────────┐              ┌──────────┴──────────┐
        │  app.py (web)   │      or      │  main.py (CLI)      │
        │ Flask + login   │              │ sync + open report  │
        └─────────────────┘              └─────────────────────┘
```

There are **two entry points**:

- **`app.py`** — starts a local Flask server, prompts for a password in the
  terminal, and opens a live report page in the browser. The page reads the DB.
- **`main.py`** — a linear CLI run: ensure tables → sync from Plaid → write
  `report.html` and open it.

---

## 2. File map

| File | Role |
|------|------|
| `config.py` | Loads `.env`, exposes all settings + absolute file paths |
| `plaid_client.py` | Builds the shared, authenticated Plaid API client |
| `get_token.py` | One-off script to mint a **Sandbox** access token |
| `db.py` | SQLite schema + read/write functions |
| `sync.py` | Pulls transactions from Plaid into the DB (the sync loop) |
| `report.py` | Queries the DB and builds the HTML report |
| `app.py` | Flask web app + password gate + browser launcher |
| `main.py` | CLI orchestrator (sync + report) |
| `budget.py` | **Legacy** standalone Excel/OpenAI script (not part of the pipeline) |
| `budget.db` | SQLite database file (gitignored) |
| `report.html` | Last generated report (gitignored, only written by `main.py`) |
| `.env` | Secrets + settings (gitignored) |

---

## 3. Configuration & environment

### `.env` keys

| Key | Meaning |
|-----|---------|
| `PLAID_CLIENT_ID` | Your Plaid client ID (same across environments) |
| `PLAID_SECRET` | Sandbox secret |
| `PLAID_PRODUCTION_SECRET` | Production secret |
| `PLAID_ENV` | `sandbox` or `production` |
| `PLAID_ACCESS_TOKEN` | The Sandbox access token (`access-sandbox-…`) |
| `PLAID_ACCESS_TOKEN_PROD` | The Production access token (`access-production-…`) |
| `WEBHOOK_URL` | (Reserved; not currently used) |
| `HASH` | A **werkzeug password hash** — the login password for `app.py` |

`.env` is gitignored; nothing secret is committed.

### `config.py` — the single source of truth

```python
BASE_DIR = Path(__file__).resolve().parent      # the v2/ folder, absolute
load_dotenv(BASE_DIR / ".env")                  # load .env by ABSOLUTE path

PLAID_CLIENT_ID         = os.getenv("PLAID_CLIENT_ID")
PLAID_SECRET            = os.getenv("PLAID_SECRET")
PLAID_PRODUCTION_SECRET = os.getenv("PLAID_PRODUCTION_SECRET")
PLAID_ENV               = os.getenv("PLAID_ENV", "sandbox")
PLAID_ACCESS_TOKEN      = os.getenv("PLAID_ACCESS_TOKEN_PROD")   # ⚠️ see Known Issues

DB_PATH     = str(BASE_DIR / "budget.db")       # absolute DB path
REPORT_PATH = str(BASE_DIR / "report.html")     # absolute report path
```

**Every piece of logic:**

- `BASE_DIR = Path(__file__).resolve().parent` — resolves to the **absolute** path
  of the folder this file lives in (`v2/`). `resolve()` collapses any symlinks /
  `..`. This is what makes the app **work from any directory** — nothing depends on
  the current working directory.
- `load_dotenv(BASE_DIR / ".env")` — reads the `.env` file **by absolute path**. If
  you called plain `load_dotenv()` it would look in the *current* directory, so
  running the app from elsewhere would silently load nothing. **Note:** `load_dotenv`
  does **not** override variables already present in the OS environment.
- `DB_PATH` / `REPORT_PATH` — absolute paths handed to `db.py` and `report.py` so
  the database and report always resolve to the same files regardless of `cwd`.

---

## 4. The Plaid client — `plaid_client.py`

```python
configuration = plaid.Configuration(
    host=plaid.Environment.Sandbox,     # which Plaid environment
    api_key={'clientId': config.PLAID_CLIENT_ID, 'secret': config.PLAID_SECRET}
)
api_client = plaid.ApiClient(configuration)
client     = plaid_api.PlaidApi(api_client)      # <-- the shared object everyone imports
```

**Logic:**

- `client` is the **one authenticated connection to Plaid**. It knows your
  credentials and which environment to hit, and every Plaid call goes through it
  (`client.transactions_sync(...)`, `client.item_public_token_exchange(...)`, etc.).
- It's built **once** in this module so both `sync.py` and `get_token.py` can
  `from plaid_client import client` instead of each rebuilding it — one source of
  truth for the connection.
- `host` selects the environment. Currently **hardcoded to `Sandbox`**. To go live
  you change it to `plaid.Environment.Production` and swap the secret to
  `config.PLAID_PRODUCTION_SECRET`. (See Known Issues — this could be driven off
  `PLAID_ENV` instead of hardcoded.)

---

## 5. Getting an access token — `get_token.py`

An **access token** is what authorizes reading a specific bank connection. You only
get one *after* a bank is linked. In Sandbox you can fake the whole bank-login step
via API (no browser needed):

```python
# 1. Create a fake public token for a Sandbox test bank
pt = client.sandbox_public_token_create(SandboxPublicTokenCreateRequest(
        institution_id="ins_109508",
        initial_products=[Products("transactions")],
     )).public_token

# 2. Exchange it for a permanent access token
access_token = client.item_public_token_exchange(
        ItemPublicTokenExchangeRequest(public_token=pt)
     ).access_token

print("ACCESS TOKEN:", access_token)   # copy into .env as PLAID_ACCESS_TOKEN
```

**Logic / the two-step handshake:**

1. **`sandbox_public_token_create`** — Sandbox-only shortcut that returns a
   short-lived **`public_token`** for a test institution (`ins_109508`), as if a
   user had just finished Plaid Link. `initial_products=["transactions"]` says the
   Item should support transactions.
2. **`item_public_token_exchange`** — swaps that short-lived public token for a
   long-lived **`access_token`**. This is the real credential you store and reuse.

You run this **once**, copy the printed `access-sandbox-…` token into `.env`.

> **Production has no shortcut.** `sandbox_public_token_create` doesn't exist in
> production — there you must run the real **Plaid Link** UI (browser), log into
> your bank, and exchange the resulting public token. That's what the top-level
> `quickstart/` folder is for.

---

## 6. The database — `db.py`

### Schema (two tables)

```sql
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id  TEXT PRIMARY KEY,   -- Plaid's unique id (dedupe key)
    account_id      TEXT,               -- which account it belongs to
    amount          REAL,               -- POSITIVE = money out (spending)
    currency        TEXT,               -- e.g. "CAD"
    date            TEXT,               -- posted date, ISO string "YYYY-MM-DD"
    authorized_date TEXT,               -- when authorized (may be NULL)
    name            TEXT,               -- merchant / description
    category        TEXT                -- Plaid personal_finance_category.primary
);

CREATE TABLE IF NOT EXISTS sync_state (
    item_id TEXT PRIMARY KEY,           -- one row per linked bank ("Item")
    cursor  TEXT                        -- Plaid sync cursor = "where I left off"
);
```

**Why two tables:** `transactions` is the *data*; `sync_state` is *bookkeeping*.
The cursor is a fact about "how far along the sync is," not about any single
transaction — so it lives in its own table (one row), instead of being duplicated
onto every transaction row. This gives a trivial "what's my latest cursor?" lookup.

**Why `transaction_id` is the PRIMARY KEY:** it makes writes **idempotent**. Re-syncing
the same transaction can't create a duplicate row, and updates become a clean
overwrite (see `apply_updates`).

### `create_tables()`

```python
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
cursor.execute("CREATE TABLE IF NOT EXISTS transactions (...)")
cursor.execute("CREATE TABLE IF NOT EXISTS sync_state (...)")
conn.commit()
conn.close()
```

- Opens the DB (creates the file if missing), runs **two separate** `execute`
  calls (SQLite runs one statement per `execute`), commits, closes.
- `IF NOT EXISTS` makes it safe to call every run — but it also means it will
  **not alter** an existing table. If you change a column you must delete
  `budget.db` and rebuild (or `ALTER TABLE`).

### `get_latest_cursor(item_id)`

```python
cursor.execute("SELECT cursor FROM sync_state WHERE item_id = ?", (item_id,))
row = cursor.fetchone()
return row[0] if row is not None else None
```

- Parameterized query (`?` + tuple) — prevents SQL injection and binding errors.
- `fetchone()` returns a tuple like `('CAES…',)` or `None`. So `row[0]` is the
  cursor string; `None` means "never synced this Item" → the caller treats that as
  a first sync.

### `apply_updates(item_id, added, modified, removed, cursor)`

This is where all writes happen. It takes the three lists Plaid returned plus the
final cursor, and applies them in one transaction:

```python
conn = sqlite3.connect(DB_PATH); cur = conn.cursor()

for transaction in added:                 # new transactions
    cur.execute("INSERT OR REPLACE INTO transactions (...8 cols...) VALUES (?,…)",
                (transaction.transaction_id, transaction.account_id,
                 transaction.amount, transaction.iso_currency_code,
                 str(transaction.date), transaction.authorized_date,
                 transaction.name, transaction.personal_finance_category.primary))

for transaction in modified:              # edited transactions — SAME upsert
    cur.execute("INSERT OR REPLACE INTO transactions (...) VALUES (?,…)", (...))

for transaction in removed:               # deletions (ids only)
    cur.execute("DELETE FROM transactions WHERE transaction_id = ?",
                (transaction.transaction_id,))

cur.execute("INSERT OR REPLACE INTO sync_state (item_id, cursor) VALUES (?, ?)",
            (item_id, cursor))            # save cursor LAST

conn.commit(); conn.close()               # single commit = all-or-nothing
```

**Every piece of logic:**

- **`added` + `modified` use `INSERT OR REPLACE`** (an "upsert"). Because
  `transaction_id` is the primary key, INSERT-if-new / overwrite-if-exists happens
  automatically — so re-runs never duplicate, and edits just replace the row. The
  two loops are identical and could be merged (`for t in added + modified`).
- **Field mapping from the Plaid object:**
  - `transaction.iso_currency_code` → `currency` (note: the field is
    `iso_currency_code`, **not** `.currency`).
  - `str(transaction.date)` → `date` — Plaid returns a `datetime.date`; stored as
    an ISO string.
  - `transaction.personal_finance_category.primary` → `category` — Plaid's own
    categorization (e.g. `FOOD_AND_DRINK`). Using this means no separate
    categorization step is needed.
- **`removed`** contains lightweight objects with just a `transaction_id`; we
  delete those rows.
- **Cursor saved last, then a single `commit()`** — this is the correctness core:
  the cursor only advances **after** the data is written, and it's all in one
  transaction. If the process crashed mid-write, nothing commits, the cursor stays
  where it was, and the next run safely re-fetches the same batch. No lost or
  double-counted transactions.

---

## 7. Fetching transactions — `sync.py`

```python
def run_sync():
    item_id = "my_bank"
    cursor = db.get_latest_cursor(item_id) or ""       # "" on first sync
    added, modified, removed = [], [], []
    has_more = True
    while has_more:
        request  = TransactionsSyncRequest(access_token=PLAID_ACCESS_TOKEN, cursor=cursor)
        response = client.transactions_sync(request)
        added.extend(response['added'])
        modified.extend(response['modified'])
        removed.extend(response['removed'])
        has_more = response['has_more']
        cursor   = response['next_cursor']
    db.apply_updates(item_id, added, modified, removed, cursor)
```

**Every piece of logic:**

- **`item_id = "my_bank"`** — a constant key for the single bank connection. It ties
  the stored cursor to this Item. (Single-user app, so one hardcoded id is fine;
  it's the seam you'd generalize for multiple banks/users.)
- **`db.get_latest_cursor(item_id) or ""`** — get the saved cursor, or `""` if there
  is none. Plaid's `cursor` field must be a **string**; `""` means "start from the
  beginning." Passing `None` would error (`cursor must be a properly formatted
  string`) — the `or ""` guards the first run.
- **The `while has_more` loop = cursor pagination.** `transactions_sync` returns one
  *page* of changes since `cursor`, plus:
  - `added` / `modified` / `removed` — the changes on this page,
  - `has_more` — whether more pages remain,
  - `next_cursor` — where to continue.
  We accumulate all pages, advancing `cursor` each time, until `has_more` is false.
- **`apply_updates(...)` once at the end** with the **final** cursor — so the DB and
  the saved cursor move forward together, atomically.

**Why cursor-based sync matters:** after the first run the cursor means later syncs
only return *what changed* — you never re-download everything. It's incremental,
resumable, and idempotent.

> **Pending → posted:** a transaction often appears first as *pending* then is
> replaced when it posts (sometimes with a new id). Plaid handles this by putting
> the old id in `removed` and the new one in `added` in the same batch — which this
> loop applies correctly as long as `removed` is processed.

---

## 8. The report — `report.py`

Turns rows in `budget.db` into an HTML page: a hero total + a donut chart + a table,
for the **current month**. Colors come from a validated, colorblind-safe categorical
palette (light + dark mode).

### `render_report()` — the web entry point

```python
def render_report():
    month_prefix = date.today().strftime("%Y-%m-")   # "2026-07-"
    month_label  = date.today().strftime("%B %Y")     # "July 2026"
    rows = get_month_spending(month_prefix)
    labels, values, colors_light, colors_dark = fold_to_other(rows)
    return build_html(month_label, labels, values, colors_light, colors_dark)
```

- Computes the current month, queries it, folds categories, and **returns the HTML
  string** (used by `app.py`'s route). No file writing here.

### `get_month_spending(month_prefix)`

```sql
SELECT category, SUM(amount) AS total
FROM transactions
WHERE date LIKE ? AND amount > 0      -- ? = "2026-07-%", amount>0 = spending only
GROUP BY category
ORDER BY total DESC
```

- **`date LIKE '2026-07-%'`** filters to the current month (dates are ISO strings).
- **`amount > 0`** keeps only spending (Plaid's positive = money out); income/inflow
  (negative) is excluded.
- Groups by category and sums, sorted biggest first.

### `fold_to_other(rows)`

```python
top  = rows[:MAX_SLICES]        # MAX_SLICES = 7
rest = rows[MAX_SLICES:]
labels = [prettify(c) for c, _ in top]
values = [round(t, 2) for _, t in top]
colors_light = COLORS_LIGHT[:len(top)]
colors_dark  = COLORS_DARK[:len(top)]
if rest:                        # everything past the top 7 → one "Other" slice
    labels.append("Other"); values.append(round(sum(t for _, t in rest), 2))
    colors_light.append(OTHER_COLOR); colors_dark.append(OTHER_COLOR)
```

- Keeps the **top 7** categories, folds the rest into a single grey **"Other"**
  slice. This keeps the donut readable and within the validated 7-color palette
  (an 8th+ hue isn't guaranteed colorblind-distinct).
- `prettify()` turns `FOOD_AND_DRINK` → `Food And Drink`.
- Each kept category gets a fixed color by position (light + dark variants).

### `build_html(...)`

- Builds the full HTML document as an f-string: `<style>` (light/dark via
  `prefers-color-scheme`), a hero **total**, a **table** (category / amount / % —
  this is the accessible fallback so identity isn't color-only), and a **Chart.js
  donut** (`<script src="…cdn…chart.js">`).
- The data is injected as JSON into a `<script>` block; a small JS block reads it,
  picks light/dark colors, and renders the doughnut with per-slice tooltips.
- If there's no spending, it renders an "empty" card instead of a chart.

### `main()` — the CLI entry point

```python
rows = get_month_spending(...); labels, values, ... = fold_to_other(rows)
html = build_html(...)
with open(OUT, "w") as f: f.write(html)          # write report.html
webbrowser.open("file://" + os.path.abspath(OUT))# open it in the browser
```

- Same rendering, but **writes `report.html` to disk and opens it** — used by the
  CLI flow (`main.py`), not the web app.

---

## 9. The web app — `app.py`

```python
app = Flask(__name__)
STORED_HASH = os.getenv("HASH")                  # password hash from .env

@app.route("/")
def show_report():
    return report.render_report()                # the returned HTML IS the page

def main():
    if not check_password_hash(STORED_HASH, getpass.getpass("Password: ")):
        print("Wrong password"); sys.exit(1)
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=False, use_reloader=False)     # 127.0.0.1 = local only
```

**Every piece of logic:**

- **`@app.route("/")` → `show_report`** — in Flask, whatever a route **returns** is
  sent to the browser as the page. Returning `render_report()` (an HTML string)
  makes the DB-driven report *be* the page. No file, no `webbrowser` here.
- **Password gate (`getpass` + `check_password_hash`)** — on launch it prompts in
  the terminal, hashes the input, and compares against `HASH` from `.env`. Wrong
  password → exit. (This gates *starting the server*; it's a launch-time lock, not
  data encryption — see Security.)
- **`threading.Timer(1.0, … webbrowser.open …)`** — `app.run()` blocks forever, so
  the browser must be opened *before* it. The timer fires after 1s (server booted),
  opening the page, then `app.run()` takes over.
- **`use_reloader=False`** — Flask's debug reloader would start the process twice
  (double password prompt + double browser tab); disabling it keeps a single run.
- **Binds to `127.0.0.1`** (Flask default) — only this machine can reach it; nothing
  is exposed to the network.
- **Shebang + `chmod +x`** and a shell alias (`alias budget='python3 …/app.py'`)
  let you launch it as `budget` from any directory.

> Note: `show_report()` currently only **reads** the DB (`render_report`), it does
> **not** call `sync.run_sync()`. So the web page shows whatever is already stored;
> it doesn't refresh from Plaid on load. (See Known Issues for how to add that.)

---

## 10. The CLI orchestrator — `main.py`

```python
def main():
    db.create_tables()   # ensure tables exist (safe, IF NOT EXISTS)
    sync.run_sync()      # fetch new transactions from Plaid -> budget.db
    report.main()        # write report.html and open it
```

- The linear, non-web flow: make sure the schema exists, pull fresh data, then
  build + open the report file. Run with `python3 main.py`.

---

## 11. Legacy — `budget.py`

A **standalone** earlier script (pre-Plaid) that reads a CSV export, writes rows
into `Budget Tracking.xlsx`, and classifies each transaction via the **OpenAI API**
(`gpt-4o-mini`) into Gas/Clothing/Food/etc. It is **not** part of the Plaid pipeline
and none of the other modules import it. Kept for reference / its categorization
logic.

---

## 12. Core concepts (the interview-worthy bits)

- **Cursor-based incremental sync** — `transactions_sync` + a persisted cursor means
  each run only fetches changes since last time; resumable and cheap.
- **Idempotency** — `transaction_id` primary key + `INSERT OR REPLACE` means
  re-running never duplicates and edits overwrite cleanly.
- **Atomic cursor advance** — the cursor is saved *after* the data, in the same
  commit, so a crash can't leave the cursor ahead of stored data.
- **Plaid amount sign** — positive = money out (spending); negative = money in.
- **Separation of concerns** — integration (`plaid_client`), persistence (`db`),
  orchestration (`sync`/`main`), presentation (`report`/`app`), settings (`config`).
- **Location independence** — absolute paths anchored to `BASE_DIR` so it runs from
  anywhere.

---

## 13. How to run

### Sandbox (demo)
```bash
# one-time: mint a sandbox token
python3 get_token.py                 # copy access-sandbox-… into .env PLAID_ACCESS_TOKEN

# ensure sandbox in .env: PLAID_ENV=sandbox ; plaid_client host = Sandbox
python3 db.py                        # create tables
python3 sync.py                      # pull sandbox transactions
budget                               # (alias) launch the web app  — OR —
python3 main.py                      # CLI: sync + open report.html
```

### Production (real bank)
1. Get Production access + production secret from the Plaid dashboard.
2. `.env`: `PLAID_ENV=production`, set `PLAID_PRODUCTION_SECRET`.
3. `plaid_client.py`: host → `Environment.Production`, secret →
   `config.PLAID_PRODUCTION_SECRET`.
4. Run the **Plaid Link** flow (e.g. the `quickstart/` app) to link your bank and
   get an `access-production-…` token → put in `.env`.
5. Delete `budget.db` (clear sandbox data + stale cursor) → rebuild → sync → run.

---

## 14. Known issues & gotchas

| Where | Issue | Fix |
|-------|-------|-----|
| `config.py` line 16 | `PLAID_ACCESS_TOKEN = os.getenv("PLAID_ACCESS_TOKEN_PROD")` reads the **prod** key even in sandbox — causes `INVALID_ACCESS_TOKEN: expected "sandbox", got "production"` | Read `"PLAID_ACCESS_TOKEN"`, or pick the key based on `PLAID_ENV` |
| `plaid_client.py` | `host` hardcoded to `Sandbox` — changing `PLAID_ENV` alone does nothing | Map `PLAID_ENV` → `plaid.Environment.*` and pick the matching secret |
| `app.py` route | Only reads the DB; doesn't sync on load | Add a (throttled) `sync.run_sync()` inside `show_report()` for live refresh |
| `db.py` schema | `CREATE TABLE IF NOT EXISTS` won't alter existing tables | Delete `budget.db` and rebuild after a schema change |
| Cursor reuse | A cursor from one token/environment is invalid for another | Clear `sync_state` (delete `budget.db`) when switching token/env |
| `report.py` | Shows only the current month; folds >7 categories into "Other" | Add a month selector; raise `MAX_SLICES` only with palette care |

---

## 15. Security notes

- Secrets and data live in gitignored files (`.env`, `budget.db`, `report.html`).
- Never hardcode secrets in tracked `.py` files (an earlier version did — it was
  moved to `.env`; the git history was scrubbed before pushing).
- The `app.py` password is a **launch-time gate**, not encryption — the real
  boundary is your Mac login. `budget.db` is plaintext next to the code.
- The report is served on `127.0.0.1` only; if you ever expose it publicly you must
  add real auth (login page / access control) and HTTPS.
