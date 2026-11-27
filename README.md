# FinPulse AI — Smart Expense & Lifestyle Manager

FinPulse AI is a full-stack application with live expense reporting, lifestyle analytics, estimated repurchase dates, simulated grocery carts, an adaptive budget planner, deterministic financial insights, and a rule-based Ask FinPulse AI assistant.

## Technology and architecture

- The backend uses Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, and Alembic. SQLite is the local default. PostgreSQL is supported through Psycopg 3. Pandas and NumPy power the lifestyle and cadence calculations.
- The frontend uses React 18, React Router, Vite, Tailwind CSS, Lucide React, and Recharts.
- The frontend calls the JSON API through its service layer. Backend API routes are under `/api`, response contracts live in schemas, and future persistence and business rules belong in models and services.

See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for module boundaries and the proposed 12-phase roadmap, and [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) for completed work.

## Run locally

Use Python 3.11 or newer and Node.js 20.19+ on the 20.x line or Node.js 22.12 or newer. Run these commands from the repository root. The examples use Windows PowerShell.

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend
```

In a second terminal, start the frontend.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

On macOS or Linux, use `cp`, `.venv/bin/python`, forward slashes in paths, and `npm`.

- Application shell at [http://localhost:5173](http://localhost:5173)
- Health endpoint at [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health), which returns HTTP 200 with `{"status":"ok"}` when the API is running
- Interactive API docs at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## Application shell

The shell includes Overview, Transactions, Lifestyle Intelligence, Smart Shopping, Budget Planner, and AI Insights. All six views read live data for the configured demo user. Use **Month** or **Date range** to change the reporting period where available. **Ask FinPulse AI** opens the globally accessible rule-based financial assistant drawer, and **API connected** or **API unavailable** opens the live connection check.

On **Transactions**, use **Add expense / receipt** to save an expense. Itemised entries and any delivery fee must add up to the expense amount. Choose a **Catalog SKU** on a receipt line to include it in repurchase estimates. After a successful save, the ledger opens the new expense’s month and refreshes its data.

When serving the production build outside Vite, configure your static server to serve `frontend/dist/index.html` for application routes such as `/transactions`. This lets direct links and reloads reach the client router.

## Environment and database

Defaults work without a local `.env`. Use the root `.env` to override them.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Defaults to `sqlite:///./finpulse.db`, resolved relative to `backend/`. Set it to `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME` for PostgreSQL. Standard `postgresql://` URLs also use Psycopg 3. |
| `DEMO_USER_ID` | Positive integer ID of the active demo user, defaulting to `1`. The seed engine uses this ID for the fictional user it creates. |
| `DEMO_MODE` | Defaults to `false`. Set to `true` to automatically seed an empty, migrated database when FastAPI starts. |
| `WEEKLY_FOOD_DELIVERY_CAP_SUGGESTION` | Target weekly food delivery cap suggested by the weekly ordering insight when supported by the Food & Groceries allocation. Defaults to `1500.00` (INR). |
| `CORS_ORIGINS` | JSON array of permitted frontend origins, including scheme and port. Defaults cover localhost and 127.0.0.1 on Vite's development and preview ports (5173 and 4173). |
| `VITE_API_BASE_URL` | Public API origin, without the `/api` suffix. Defaults to `http://127.0.0.1:8000`. Restart Vite or rebuild after changing it. |

Keep credentials in the ignored local `.env` or in process environment variables. Vite embeds `VITE_*` values in the client bundle.

Alembic uses the same database URL and SQLAlchemy metadata as the application. Use Alembic to apply migrations for either database. [database/schema.sql](database/schema.sql) is the SQLite export for inspecting or initializing an empty SQLite database. The health endpoint reports API uptime independently of database availability.

## Generate demo data

After applying migrations, run the seed command from the repository root:

```powershell
.\.venv\Scripts\python.exe backend\seed.py
```

The command uses today's date in Bengaluru and prints a JSON summary. Pass `--reference-date YYYY-MM-DD` to reproduce a specific 90-day window. For example:

```powershell
.\.venv\Scripts\python.exe backend\seed.py --reference-date 2026-11-27
```

The CLI is an explicit seed request and can be run with `DEMO_MODE=false`. Both the CLI and startup seeding skip a database with any application data. To generate a different window, point `DATABASE_URL` to a separate empty database, apply migrations, and run the command there.

## Expense Intelligence API

The expense endpoints require the configured demo user. Seed an empty local database before opening the live Overview and Transactions pages. Requests use the existing demo-user scope.

| Endpoint | Behaviour |
| --- | --- |
| `GET /api/dashboard` | Returns recorded income, consumption, investments, available cash, savings rate, category and merchant totals, trend buckets, allocations, and five recent transactions. Defaults to the current month in Bengaluru. |
| `GET /api/transactions` | Returns paginated summaries and available category/platform options. Supports `month` or inclusive `start_date` and `end_date`, `category`, `platform`, `search`, `transaction_type`, `page`, and `page_size`. With no date filters, returns transactions across all dates. |
| `GET /api/transactions/{id}` | Returns the transaction and its itemised receipt. |
| `POST /api/transactions` | Creates a transaction and its optional receipt in one database transaction. The expense form creates consumption expenses. The API accepts income and investment transactions without receipts. |

Money is returned as decimal strings. Savings rate is `(recorded income − consumption expenses) / recorded income × 100`, including invested and unallocated savings. With zero income the rate is unavailable. See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for allocation and trend rules.

## Lifestyle Intelligence API

`GET /api/lifestyle` accepts the same reporting period as the dashboard and defaults to the current Bengaluru month. It returns delivery orders and spending, average order values, meal slots, weekday patterns, essential and discretionary spending shares, and the current SKU repurchase estimates. The estimates use the full set of recorded purchase dates regardless of the reporting period. A linked SKU needs purchases on at least three distinct dates. See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for confidence, timing, and refresh rules.

## Smart Shopping API

Apply migrations through revision `0002` before opening **Smart Shopping**. The page shows suggested products, simulated platform totals, and the remaining monthly grocery allocation. Choose **Start draft** to edit items and switch platforms, then review the full quote before choosing **Approve & Place Demo Order**. Approval activity stays within FinPulse AI and adds a simulated expense and receipt to the ledger. Catalogue offers and prices are synthetic.

| Endpoint | Behaviour |
| --- | --- |
| `GET /api/smart-cart` | Returns the saved draft or suggested cart, complete platform quotes, current grocery budget and latest simulated approval. |
| `POST /api/smart-cart/draft` | Saves a suggested cart when there is no active draft. Repeated calls return the existing draft. |
| `PUT /api/smart-cart/{id}` | Saves platform and line selections. Each line supplies its original SKU, integer pack count, inclusion flag, and optional preferred equivalent SKU. |
| `POST /api/smart-cart/approve` | Requires the cart ID, current server quote token, and `confirm: true`. Returns the recorded expense and price breakdown. Repeating approval for the same cart returns the recorded invoice. |

Potential savings are measured against the highest available complete quote for the same requested basket. Approval uses fresh server prices and requires another review if the quote changes.

## Adaptive Budget Planner API

Open **Budget Planner** to review the seven seeded allocations, change amounts and the weekly food-delivery cap, or select **Auto-Calibrate to My Lifestyle**. Recommendations show the months of history used and require you to select **Apply recommendations** in the comparison dialog.

| Endpoint | Behaviour |
| --- | --- |
| `GET /api/budget` | Returns monthly income, allocations, spending, utilisation, and the current weekly food-delivery cap. Accepts an optional `month=YYYY-MM` for monthly spending. |
| `PUT /api/budget` | Saves allocation and cap edits. Send `mode: "validate"` to preview the numbers for manual edits, or `mode: "manual"` to save. An explicit `weekly_food_delivery_cap: null` clears the cap. |
| `POST /api/budget/auto-calibrate` | Previews recommendations using up to three completed months. Apply via `PUT /api/budget` with `mode: "apply_recommendation"`, the `preview_token`, and `confirm: true`. |

The weekly cap covers recorded Swiggy and Zomato consumption expenses from Monday through Sunday in Bengaluru time. It is tracked separately from monthly allocations. See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for history and recommendation rules.

## Intelligent Financial Insights API

Apply migrations through revision `0003` before opening **AI Insights**. Insights are computed deterministically from recorded transactions, budget allocations, and the simulated SKU catalogue without calling an external LLM. Active recommendations also appear in the compact **Recent insights** panel on Overview.

| Endpoint | Behaviour |
| --- | --- |
| `GET /api/insights` | Refreshes and returns active and resolved insights with severity counts, calculation explanations, estimated savings, and validated action payloads. Accepts optional `limit` (`1`–`100`). |
| `POST /api/insights/{id}/apply` | Applies an explicitly supported action (currently `set_weekly_food_delivery_cap`) after verifying `confirm: true`, the approved amount, and current budget support, then updates `budget_allocations`. |
| `POST /api/insights/{id}/dismiss` | Marks an active insight as dismissed so it moves to the resolved list and is not re-opened for the same period. |

Insights automatically refresh after new expenses, budget changes, and approved simulated smart-cart orders. See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) for rule definitions, severity thresholds, and deduplication rules.

## Ask FinPulse AI Assistant API

Select **Ask FinPulse AI** from any route to open the rule-based conversational assistant drawer. It answers questions directly from the active demo user's ledger without external API keys or LLM calls, and is strictly read-only.

| Endpoint | Behaviour |
| --- | --- |
| `POST /api/assistant/chat` | Accepts `{ "message": "...", "history": [...] }`, classifies intent and extracts category, amount, and date-period entities, queries existing analytics services via parameterised ORM queries, and returns the recognised intent, answer, structured figures/summary metrics, analysed period, assumptions, and in-app navigation links. |

Supported question types cover spending summaries, category-wise spending, monthly income and unallocated cash, overspending analysis, remaining category budgets, food delivery spending, upcoming grocery purchases, smart-cart platform comparisons, and hypothetical expense affordability scenarios. Unsupported questions and mutation requests receive a safe fallback response.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest backend
Invoke-RestMethod http://127.0.0.1:8000/api/health
npm.cmd --prefix frontend run build
```

With the API running, serve the built frontend using `npm.cmd --prefix frontend run preview` and open [http://localhost:4173](http://localhost:4173).
