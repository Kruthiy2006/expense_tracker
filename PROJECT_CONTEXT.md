# FinPulse AI project context

FinPulse AI — Smart Expense & Lifestyle Manager combines expense reporting, lifestyle analytics, estimated repurchase dates, simulated grocery carts, adaptive budgets, a deterministic financial insights engine, and a rule-based conversational assistant. Phases 1–4 established the foundation, schema, synthetic data and design system. Phases 5–10 added Expense Intelligence, Lifestyle Intelligence, Smart Shopping, the Adaptive Budget Planner, the Intelligent Financial Insights Engine, and the Ask FinPulse AI Financial Assistant.

## Architecture

| Area | Responsibility |
| --- | --- |
| `backend/app/api` | FastAPI routing for health, dashboards, lifestyle data, transactions, simulated carts, budgets, financial insights, and the conversational assistant. |
| `backend/app/schemas` | Pydantic v2 creation, partial update, and ORM read contracts. |
| `backend/app/config` | Environment settings, SQLAlchemy 2.0 engine, and shared session dependency. |
| `backend/app/models` | Declarative models for users, expenses, products, carts, and insights. |
| `backend/app/services`, `backend/app/utils` | Demo-user scoping, synthetic data, transaction persistence, dashboard reporting, lifestyle analysis, cadence estimates, cart pricing and approval, budget calibration, deterministic insight rules, and rule-based assistant NLU and orchestration. |
| `backend/seed.py` | Explicit CLI entry point for generating a synthetic dataset. |
| `backend/alembic`, `backend/tests` | Versioned schema migrations and backend tests. |
| `database/schema.sql` | SQLite DDL and revision stamp exported from Alembic. |
| `frontend/src/pages`, `layouts`, `components` | React 18 pages and shell with React Router navigation. Tailwind CSS handles styling and Lucide React supplies icons. Recharts is available for future charts. |
| `frontend/src/styles/tokens.css`, `components/ui` | Shared color, typography, radius and shadow tokens, plus reusable controls, dialogs, feedback, and data display components. |
| `frontend/src/services`, `hooks`, `utils` | API requests, request state, and `en-IN` number, INR and Bengaluru date formatting. Vite builds and serves the frontend. |

The shell's backend connection dialog requests `/api/health` through the frontend API service and displays the result. Local CORS permits requests from the Vite development and preview origins. SQLAlchemy and Alembic read `DATABASE_URL`, with SQLite for local use and PostgreSQL available through Psycopg 3.

## Frontend shell and design system

| Route | Page |
| --- | --- |
| `/` | Overview |
| `/transactions` | Transactions |
| `/lifestyle` | Lifestyle Intelligence |
| `/shopping` | Smart Shopping |
| `/budget` | Budget Planner |
| `/insights` | AI Insights |

- The desktop sidebar stays visible while scrolling. Mobile navigation, the assistant, and profile details use native modal dialogs with visible close buttons and Escape support. The shell includes a skip link and transfers focus to the main content when navigating.
- Overview, Transactions, and Lifestyle Intelligence share a `month=YYYY-MM` value or `start_date` and `end_date` in the URL. Transactions also stores search, category, platform and pagination independently. The assistant opens from every route.
- Call `apiRequest` for HTTP and `useApiRequest` for loading, errors and retry. The expense query hook reads the shell’s revision counter to refresh affected views after a successful save.

## Expense Intelligence calculations

- Income, consumption, and investment totals sum the corresponding transaction types over the inclusive reporting dates. The user profile’s monthly income is a baseline and does not contribute to recorded income. Unallocated cash is recorded income minus consumption and investment contributions. It can be negative.
- Savings rate is `(income − consumption expenses) ÷ income × 100`, rounded to two decimal places. It includes investment contributions and any unallocated cash as components of savings. The API returns `null` for zero income. A deficit can produce a negative rate.
- Category and merchant totals and trends use consumption transactions only. Weekly buckets run Monday through Sunday, monthly buckets follow the calendar, and the first and last buckets are clipped to the selected dates. Empty buckets have zero spend. Receipt lines are details of their parent transactions, so their values are never added again.
- Remaining allocation equals the allocation for the selected period minus consumption and investment transactions with that category. A partial month uses `monthly allocation × included days ÷ calendar days in the month`. For a range spanning multiple months, sum those monthly shares and round once to paise. Negative balances show overspending.
- Receipt totals are derived from quantity times unit price, rounding each line to paise using half-up rounding. The transaction amount must match the sum of all lines including delivery fees. Parent, children and affected cadence profiles commit atomically. A post-commit hook refreshes derived insights for the user.

## Lifestyle and purchase cadence

- Usage metrics group consumption transactions within the inclusive reporting dates. Platform spending includes the full order total, including delivery fees already recorded in that amount. Receipt lines contribute SKU purchase dates. Their amounts are excluded from usage totals to prevent double-counting.
- Recognized food delivery platforms are Swiggy and Zomato. Grocery platforms are Blinkit, Zepto and Instamart. `Swiggy Instamart` maps to Instamart. Labels are compared without case, spaces or punctuation. Other expenses still contribute to the weekday and essential/discretionary breakdowns.
- Meal slots use recorded slots on consumption transactions. Food delivery orders without a slot appear under **Unspecified**. Weekday heatmap columns partition expenses into food delivery, grocery delivery and other expenses. Spending shares use total consumption spending. Average order value is spending divided by count and rounded to paise. An empty group has no average, and zero total spending has no spending share.
- Cadence uses all eligible history through today's Bengaluru date, independent of the selected reporting period. It groups by exact catalogue SKU and ignores unlinked receipt lines, delivery fees, future dates and repeated purchases on the same date. At least three distinct purchase dates are needed. Variants retain separate purchase histories, even within one product family.
- NumPy computes the median gap and population standard deviation across consecutive purchase dates. Estimated repurchase date is the last purchase date plus the median gap rounded half-up to a whole day. These dates estimate repurchase timing from recorded behaviour. Physical stock is outside the model.
- Confidence is a score from 0 to 1, rounded to four decimal places. Let `m` be the median gap, `s` its population standard deviation and `n` the number of distinct purchase dates. Frequency is `30 / (30 + m)`, sample size is `min((n - 1) / 8, 1)` and consistency is `1 / (1 + s / m)`. Confidence equals `sample size × (0.25 × frequency + 0.75 × consistency)`.
- The status is **Upcoming** before the estimated date, **Due today** on it and **Overdue** after it. The progress indicator measures days elapsed since the last purchase as a share of the estimated interval, capped at 100%. An overdue prediction keeps its original date until new purchase data changes it.
- `GET /api/lifestyle` backfills missing profiles from existing ledgers. Saving a linked receipt recalculates only its eligible SKUs inside the same database transaction. The existing profile table stores the estimates, and the API computes their status and progress when requested.

## Smart Shopping

- Suggest SKUs estimated to be due today or within the next three Bengaluru calendar days. Overdue SKUs require a cadence confidence score of at least 0.40. If several equivalent SKUs qualify, use the earliest estimate in that product family, with confidence breaking ties. Suggestions use the median pack count across the eight most recent qualifying purchase dates, summing same-day quantities. Linked receipt units `pack`, `item` and `each` represent pack counts. Round half-up and default to one pack when history is unavailable. Drafts support up to 49 product families, leaving room for a delivery line, and allow 1–9,999 original-size packs per item.
- Compare each platform as a standalone basket using in-stock offers in the user’s currency. Convert the requested original packs into a quantity in the product family’s base unit. Buy enough whole packages of the selected SKU to cover that quantity. An explicit brand and package choice must be available on that platform. Automatic selection compares equivalent options using merchandise plus delivery. A platform missing an included item has no complete total.
- Charge delivery once at the maximum listed delivery fee among the chosen items on the platform. The pricing search evaluates each feasible delivery-fee ceiling, so a cheaper individual item can lose to a cheaper complete basket. Bundle discounts are outside the current catalogue model.
- Potential savings equal the highest complete total across Blinkit, Zepto and Swiggy Instamart for the same requested quantities and preferences, minus the selected platform’s complete total. A single viable platform gives zero savings. Package rounding can change the quantity actually supplied.
- Approval recomputes the prices, stock, quantities and totals, then compares them with the reviewed quote token. It records the approved cart, one linked consumption expense, priced receipt items, and cadence refreshes for the SKUs actually purchased in one transaction. All orders are simulated.
- A unique approval record per cart links it to a unique transaction and stores the approved price breakdown. Replays return that invoice, including after catalogue changes. The current grocery balance uses the same ledger rule as Overview. Eligible spending, including the demo expense, is subtracted from the monthly **Food & Groceries** allocation.

## Adaptive Budget Planner

- The planner reads the active demo user’s configured monthly income and the seven seeded categories. Allocations are recurring amounts. The selected month changes the ledger spending shown against those amounts. Consumption and investment transactions count toward their exact categories. Income is excluded. Remaining equals allocated amount minus spending. Utilisation is spending divided by allocation, expressed as a percentage, and is unavailable at zero allocation.
- Manual validation returns the figures for the proposed edits without saving them. A saved update must keep the total of the seven allocations at or below monthly income. The current revision detects outdated edits. Applied recommendations are recorded on the existing allocation rows. The database schema is unchanged.
- Calibration uses up to three recent completed Bengaluru calendar months with recorded ledger activity. The current month is excluded. The first recorded month is treated as partial if the user's first transaction falls after day one. Months with no records are excluded, and a category with no eligible spending in a qualifying month contributes zero to its median. The response lists the months used. Fewer than two qualifying months produce a history warning and no actionable recommendation.
- Recommended targets use the category medians, with a floor based on median essential consumption. Rent uses the latest positive rent in the selected history so a recent change can take effect. Rent and bills count toward essentials regardless of their transaction flag. Estimated essential obligations outside the seven categories reserve unallocated income.
- Fund essential obligations first, then protect the configured savings and emergency allocations before distributing discretionary amounts. If the two goals cannot both be met, reduce them proportionally and explain this in the preview. Income below essential obligations produces an infeasibility warning and no apply token. Proposed amounts are rounded to paise and stay within income.
- Saved allocations change only after a confirmed write. The server recomputes and verifies the recommendation token on apply. Weekly cap settings remain in place through calibration.
- The cap uses the current Monday–Sunday Bengaluru week, independent of the selected reporting month. It sums only recorded Swiggy and Zomato consumption transactions through today. Grocery delivery, including approved simulated shopping orders, affects the monthly Food & Groceries balance only. The cap is informational and leaves all ledger records intact.

## Intelligent Financial Insights Engine

- All insights are generated deterministically from database records (transactions, receipts, budget allocations, and in-stock synthetic catalogue offers in the user's currency). No external LLM is required and no fictional statistics are invented.
- Five rule types are supported, with documented severity thresholds (`high`, `warning`, `info`):
  1. **Food delivery spending surge** (`food_delivery_surge`): Compares recorded Swiggy and Zomato consumption spending from day 1 through `min(today.day, previous_month_days)` in the current and previous Bengaluru months. Emits `high` at ≥ 50% increase, `warning` at ≥ 20% and < 50%, and `info` (without a percentage change) when the previous-month baseline is zero and current spending is positive.
  2. **Grocery bundling** (`grocery_bundling`): Scans the last 60 days for recurring grocery SKUs (≥ 3 distinct purchase dates) from different product families ordered separately on the same platform within 2 days with recorded delivery fees across ≥ 2 distinct non-overlapping weeks. Estimates per-bundle savings as the median combined separate delivery fees minus the simulated single-basket delivery fee (`max` of the two in-stock catalogue delivery fees on that platform). Emits `info` when savings are positive, keeping the highest-saving platform per SKU pair.
  3. **Weekly ordering frequency** (`weekly_ordering_frequency`): Counts recorded Swiggy and Zomato consumption orders in the current Monday–Sunday Bengaluru week through today. When count ≥ 3, no weekly cap is already set, monthly income is positive, the budget is not overallocated, currency is `INR`, and Food & Groceries has a positive allocation, suggests a weekly cap equal to `min(WEEKLY_FOOD_DELIVERY_CAP_SUGGESTION, floor_to_paise(food_allocation × 12 ÷ 52))` (default target INR 1,500.00). Emits `warning` at ≥ 5 orders and `info` for 3–4 orders.
  4. **Category budget utilisation** (`category_budget_utilisation`): Evaluates calendar-month consumption and investment spending against each of the seven budget categories. Emits `high` when overspent (`spent > allocated`, including positive spending against a zero allocation) and `warning` at ≥ 80% utilisation (distinguishing nearing allocation vs. reached 100%).
  5. **Alternative SKU savings** (`alternative_sku_savings`): For each product family purchased on grocery platforms in the last 60 days, compares the cheapest in-stock standalone quote of the most recently bought SKU against the cheapest in-stock equivalent SKU in the same family (rounding whole packages up to cover one original pack and including one platform delivery fee). Emits `info` when a lower-cost equivalent exists.
- **Persistence, deduplication, and refresh**: Derived insights are persisted in `ai_insights` with a deterministic `condition_key` (SHA-256 of `[insight_type, period, subjects]`) enforced by a unique index on `(user_id, condition_key)`. Active insights whose conditions no longer hold are expired (`resolved_at` set). Dismissed and applied insights remain resolved for that period and are not duplicated or reopened. Refresh runs on `GET /api/insights` and post-commit after `POST /api/transactions`, `POST /api/smart-cart/approve`, `PUT /api/budget` (non-validation writes), and `POST /api/insights/{id}/apply`. Active insights are ordered by severity (`high`, `warning`, `info`), then recency.
- **Validated actions**: Only `set_weekly_food_delivery_cap` on `weekly_ordering_frequency` insights is executable. `POST /api/insights/{id}/apply` requires `confirm: true` and an exact `amount` match, validates `action_payload_json` strictly (`extra="forbid"`), recomputes current budget support from live data, and updates `budget_allocations.weekly_cap_amount` through the budget service without executing arbitrary code or dynamic queries.

## Ask FinPulse AI Financial Assistant

- Exposed via `POST /api/assistant/chat` and accessible globally through the **Ask FinPulse AI** slide-over drawer in `AppLayout`. Session conversation history persists while navigating across routes until cleared.
- Built behind an extensible `AssistantProvider` protocol (`backend/app/services/assistant.py`), currently backed by `RuleBasedAssistantProvider` and deterministic NLU (`backend/app/services/assistant_nlu.py`) with zero external LLM or API-key dependencies.
- Supports nine structured intents plus a safe fallback (`unsupported`): `spending_summary`, `category_spending`, `income_and_cash`, `overspending_analysis`, `remaining_budget`, `food_delivery_spending`, `upcoming_groceries`, `smart_cart_comparison`, and `affordability_check`.
- Extracts category names (canonical categories, natural aliases, and recorded ledger categories), INR amounts (`INR`, `Rs.`, `₹`, `k`, `lakh`), and date periods (`today`, `yesterday`, `this/last/next week`, `last/next N days`, `this/last month`, named months, `YYYY-MM`, and ISO date ranges) purely in Python.
- Every number comes from existing analytics services (`dashboard`, `budget`, `lifestyle`, `cadence`, `smart_cart`) or parameterised SQLAlchemy ORM queries scoped to `ActiveDemoUser`. User text is never interpolated into SQL; SQL-injection probes and mutation requests are rejected cleanly, and the route rolls back the session so the assistant remains strictly read-only.
- Affordability checks compute hypothetical post-expense unallocated cash and compare against remaining planned monthly commitments (Rent / PG, Bills & Essentials, Savings & Investments), clearly stating assumptions and avoiding guarantees or personalised investment advice.

## Relational database

| Tables | Relationships and keys |
| --- | --- |
| `users`, `budget_allocations`, `transactions`, `receipt_items` | A user owns their budgets and transactions. A budget is unique per user and category. Receipt lines belong to a transaction and can reference a SKU after identification. Historical labels and prices are stored on the line. |
| `products`, `product_skus`, `sku_catalog_prices` | A product represents one family of equivalent items. Each SKU identifies a sellable variant with a brand and package quantity. A catalog offer is unique per SKU, platform, and currency. |
| `sku_cadence_profiles` | One profile per user and SKU, with a score from 0 to 1 and a due date on or after the last purchase. |
| `smart_cart_orders`, `smart_cart_items` | A user owns their carts and a cart owns its lines. A cart starts as `DRAFT`. `APPROVED` requires an approval timestamp. Composite foreign keys keep a line's selected and alternative SKUs in the same product family. |
| `smart_cart_approvals` | One approval per cart and one cart per approved expense. Stores the frozen simulated invoice. |
| `ai_insights` | Each insight belongs to a user. Stores `condition_key` (unique per user), calculation explanation, validated JSON action payload, and dismissal/resolution/application timestamps. |

- Transactions store non-negative amounts tagged as `CONSUMPTION_EXPENSE`, `INVESTMENT_CONTRIBUTION`, or `INCOME`. Monetary values use `NUMERIC(14, 2)` and travel through Python as `Decimal`. User-owned amounts use the user's currency, which is fixed by the write schemas. Quantities use positive `NUMERIC(12, 3)` values. SQLite uses numeric affinity while PostgreSQL enforces declared precision natively.
- Compare catalog offers within a product family and currency. Divide the package price by the package quantity in the family's base unit (`GRAM`, `MILLILITER`, or `EACH`). Delivery fees are stored separately. Use one family for equivalent products across brands, and distinct families for materially different items. Keep SKU identity, family, and package size fixed when updating the master.
- SQLite enables foreign keys for each application and Alembic connection. Foreign keys use `ON DELETE RESTRICT` to block deletion of parents with dependents. Indexes cover ownership, transaction dates, cart status, due dates, and SKU lookups.
- Future user-owned endpoints should use the shared `DatabaseSession` and `ActiveDemoUser` dependencies. Start each user-owned lookup with `scope.select(Model)`, then add any resource filters. For child writes, look up the parent through that same scope. For direct writes, use the scope's user ID. Shared product and catalog records are global. A missing configured demo user returns HTTP 404 when the dependency is used.
- Apply updates using `model_dump(exclude_unset=True)` and authorize them through a scoped lookup. Parent IDs, user ownership, and cart approval fields are set by the service. Services commit or roll back writes explicitly. SQLite returns stored timestamps without timezone metadata, and server-generated timestamps represent UTC.

## Migrations and schema export

Run `.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head` from the repository root to apply the schema through revision `0003`. Revision `0002` adds the approval link table and a draft line’s automatic-equivalent preference. Revision `0003` adds insight deduplication (`condition_key`), calculation explanations, and resolution/application timestamps on `ai_insights`. Configure `DEMO_USER_ID` to match an existing user once user data is available.

[database/schema.sql](database/schema.sql) uses the **SQLite 3.35+ dialect** and includes `PRAGMA foreign_keys=ON` and the Alembic version stamp. To regenerate it, set `DATABASE_URL=sqlite://` for the command and capture the UTF-8 output from `alembic -c backend/alembic.ini upgrade head --sql`. For PostgreSQL, use Alembic with the PostgreSQL connection URL.

## Synthetic demo data

- The seed engine creates a fictional Bengaluru resident with INR 100,000 of monthly income, seven initial allocations, and 90 days of salary, bills, investments, transport, personal spending, meals, and grocery purchases. The window ends on the reference date, which defaults to the current date in Bengaluru.
- The run uses a fixed random seed. Grocery purchases vary around category-specific intervals with occasional brand substitutions. The catalog contains synthetic current prices and stock for two brands per family on Blinkit, Zepto, and Swiggy Instamart. Historical receipts preserve their own purchase prices and can include items currently out of stock.
- A charged delivery fee is a receipt line with category `Delivery Fee`, unit `fee`, quantity 1, and no SKU. Every itemised order total equals the sum of its merchandise lines and delivery fee. Fee-free orders omit the line.
- Automatic seeding requires `DEMO_MODE=true` and runs on FastAPI startup after migrations have been applied. The explicit CLI accepts `--reference-date YYYY-MM-DD`. Both entry points write in one transaction and skip the entire run if any application table has data.
- The seed engine writes source transactions, catalogue rows and initial allocations. Lifestyle Intelligence and Smart Shopping derive missing cadence profiles from receipts on first use. The Budget Planner offers a preview before applying calibrated amounts.

## Planned modules

| Module | Planned responsibility |
| --- | --- |
| Expense Intelligence | Capture, categorize, and summarize transactions and spending patterns. |
| Lifestyle Intelligence | Relate recurring spending patterns to habits, subscriptions, and routines. |
| Smart Shopping | Support purchase planning and comparisons using spending and budget context. |
| Adaptive Budget Planner | Build and adjust budgets as spending patterns and goals change. |
| AI Financial Assistant | Answer questions using relevant expense, lifestyle, shopping, and budget information. |

## Development roadmap

Phases 1–10 are complete. Phases 11–12 remain provisional.

| Phase | Scope |
| --- | --- |
| 1 | Project foundation and connectivity verification. |
| 2 | Relational models, initial migration, schema export, and database tests. |
| 3 | Generate and verify deterministic synthetic demo data. |
| 4 | Frontend design system, responsive shell, and module placeholders. |
| 5 | Expense Intelligence API, Overview dashboard, and Transactions ledger. |
| 6 | Lifestyle analytics and estimated SKU repurchase cadence. |
| 7 | Smart Shopping suggestions, complete platform quotes, and simulated cart approval. |
| 8 | Adaptive Budget Planner, calibration preview and weekly food delivery cap. |
| 9 | Intelligent Financial Insights Engine, 1-Click Apply Cap, AI Insights page, and Overview recent insights. |
| 10 | Ask FinPulse AI rule-based conversational financial assistant API and global chat drawer. |
| 11 | Expand end-to-end, performance, and reliability verification. |
| 12 | Prepare deployment, operations, and release documentation. |
