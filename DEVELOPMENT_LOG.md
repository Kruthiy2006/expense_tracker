# Development log

## 2026-11-27 — Phase 1 foundation

- Used the existing Git repository as the project root.
- Created the modular FastAPI and React applications. Added `GET /api/health` and a temporary page with loading, success, failure, and retry states.
- Centralized environment configuration in a root `.env.example`. Configured explicit development and preview origins for CORS and set the API origin through Vite.
- Configured SQLAlchemy and Alembic against the same database URL. Chose SQLite for local development and Psycopg 3 for PostgreSQL. The health endpoint can run independently of either database.
- Added backend health and CORS tests, an npm lockfile, and ignores for secrets, local databases, environments, and generated files.
- Verified three backend tests, a live HTTP 200 health response with CORS, SQLite connectivity, and Alembic initialization. Verified PostgreSQL driver initialization without a live PostgreSQL server.
- Built the frontend for production and verified in Chrome that the connection page reports an unavailable backend and recovers when retried after the API starts.

## 2026-11-27 — Phase 2 relational database architecture

- Added the nine requested tables plus `products` and `product_skus`. Grouped equivalent SKUs into product families with a canonical comparison unit and positive package quantities. Added currency to catalog offers and composite foreign keys for same-family cart alternatives.
- Used Decimal-compatible money columns, numeric checks, transaction types, draft and approved cart statuses, and server-generated timestamps. Restricted foreign-key deletions to protect linked records.
- Added Pydantic v2 creation, partial update, and read schemas. Added a shared session dependency and demo-user query scope for user-owned models, including receipt and cart children.
- Applied Alembic revision `0001` to a clean SQLite database. Verified that the schema matches ORM metadata, downgraded to base, and reapplied the revision. Exported SQLite DDL to `database/schema.sql` and compiled PostgreSQL migration SQL offline.
- Passed 75 tests covering relational integrity, decimal values, validation, user scoping, the SQLite export, and the existing health endpoint.

## 2026-11-27 — Phase 3 synthetic seed engine

- Added `backend/seed.py` and a shared deterministic generator. It accepts a reference date and creates a fictional Bengaluru user, seven allocations, 90 days of transactions, and a three-platform synthetic SKU catalog using the existing schema.
- Represented each charged delivery fee as a receipt line so stored order totals reconcile. Added opt-in startup seeding through `DEMO_MODE`. Explicit and automatic runs serialize the empty check and seed in one transaction. Populated databases are skipped.
- Verified the CLI and live FastAPI startup against separate clean SQLite databases. The reference run from 2026-08-30 through 2026-11-27 produced 230 transactions, including 64 grocery and 58 food delivery orders, with 280 receipt lines, 7 product families, 14 SKUs, and 42 offers.
- Passed 84 backend tests, including repeatability, idempotency, date bounds, receipt reconciliation, purchase cadence, catalog alternatives, startup gating, and rollback. No computed analytics were seeded.

## 2026-11-27 — Phase 4 frontend design system and application shell

- Replaced the temporary connectivity page with a responsive React Router shell for Overview, Transactions, Lifestyle Intelligence, Smart Shopping, Budget Planner, and AI Insights.
- Added shared Tailwind design tokens and 15 reusable UI components. Added a URL-backed month selector, a demo profile, and an assistant drawer using native dialogs with keyboard focus management.
- Added a reusable API client with typed errors, cancellation and timeouts, a request hook with loading and retry, and Indian locale formatters. Kept the existing backend health check available in the shell.
- Verified the production build, direct links and active navigation, month persistence, keyboard interactions, mobile behavior, and recovery from an unavailable API in Chrome. Axe found zero WCAG A/AA violations in the tested pages and dialogs. The existing 84 backend tests passed.

## 2026-11-27 — Phase 5 Expense Intelligence

- Added demo-user-scoped dashboard and transaction endpoints on the existing schema. Dashboard totals come from transaction rows. Receipt lines are returned as detail and excluded from aggregate spending.
- Documented recorded income, savings rate, unallocated cash, calendar trend buckets, and prorated category allocations. Used Decimal arithmetic and half-up rounding to reconcile receipts before committing a transaction and its items together.
- Connected Overview and Transactions to live responses. Added Recharts visualisations, month and date-range filters, searchable paginated results, expandable receipts, and an add-expense dialog. Successful saves invalidate expense queries.
- Added post-commit extension hooks for cadence and insight recalculation. Both engines remain future work.
- Passed 101 backend tests, including direct SQL comparisons, validation, transaction filtering, demo-user isolation, CORS, and rollback after a receipt insert fails. The production build passed. Verified charts, date filters, receipt entry, post-save refresh, empty states, and responsive layouts in Chrome. Axe found zero WCAG A/AA violations in the dashboard and expense dialog checks.

## 2026-11-27 — Phase 6 Lifestyle Intelligence and SKU cadence

- Implemented `GET /api/lifestyle` with Pandas summaries for delivery platforms, meal slots, weekdays, spending shares, and average order values. Used transaction totals for spending and receipt dates for SKU cadence.
- Added NumPy interval statistics, a documented confidence score, and stored repurchase estimates using the existing cadence table. Backfilled missing profiles on first use. Linked receipt saves now recalculate affected SKUs in the same transaction.
- Built the live Lifestyle page with platform and meal charts, a weekday heatmap, spending shares, and a recurring SKU table with prediction progress and status. Added catalogue SKU selection to receipt entry.
- Passed 109 backend tests and the frontend production build. Verified in Chrome that a linked milk receipt moved its estimated date from 23 November to 1 December 2026. Checked chart controls, empty periods, mobile layout down to 320 px, and WCAG A/AA rules with axe.

## 2026-11-27 — Phase 7 Smart Shopping and cart generator

- Added cadence-based suggestions, historical pack estimates, editable drafts, and server-priced platform comparisons. Equivalent packages cover the requested amount, and each complete basket includes one delivery fee. Documented the comparison baseline for potential savings.
- Added explicit simulated approval with quote freshness checks. A single database transaction saves the cart, expense, receipt, and updated cadence. The grocery allocation stays fixed and its remaining balance is derived from ledger spending.
- Applied revision `0002` and regenerated the SQLite schema export. Verified that upgrading, downgrading, and reapplying the migration preserves existing draft data. PostgreSQL migration SQL compiled offline.
- Passed 116 backend tests and the frontend production build. Verified package conversion, delivery fees, out-of-stock offers, invalid edits, stale quotes, concurrent approval, and full rollback. Checked switching platforms, changing quantities and brands, excluding items, and approving on mobile in Chrome. The demo receipt and dashboard matched the reviewed quote.

## 2026-11-27 — Phase 8 Adaptive Budget Planner

- Added the Budget Planner API and editable frontend for the seven existing allocations. Monthly balances, percentages, over-budget warnings, and manual edit validation use server calculations.
- Previewed recommendations from up to three completed months. Used recent rent and median spending to estimate essentials, preserved savings and emergency goals where possible, and required confirmation before applying a current preview.
- Tracked the weekly Swiggy and Zomato cap on a Monday–Sunday Bengaluru week. Verified that approved simulated shopping changes the remaining Food & Groceries balance and leaves the food-delivery cap calculation separate.
- Passed 124 backend tests and the frontend production build. Chrome verification covered over-allocation blocking, saving a cap, reviewing and applying a recommendation, and the updated shopping balance. Axe found zero A/AA violations in the tested planner views.

## 2026-11-27 — Phase 9 Intelligent Financial Insights Engine

- Implemented the modular, database-backed, deterministic rule engine in `backend/app/services/insight_rules.py`, `insight_shopping.py`, and `insights.py`, exposed through `GET /api/insights`, `POST /api/insights/{id}/apply`, and `POST /api/insights/{id}/dismiss`.
- Added all five deterministic insight types with documented severity thresholds (`high`, `warning`, `info`): equivalent-period food delivery surge (handling zero-spend baselines without fabricating percentages), recurring grocery bundling delivery-fee savings, current-week food delivery ordering frequency with a configurable weekly cap (`WEEKLY_FOOD_DELIVERY_CAP_SUGGESTION`, default INR 1,500.00, bounded by the Food & Groceries allocation), category budget utilisation (nearing, reached, and overspent including zero-allocation spend), and equivalent in-stock alternative SKU savings.
- Applied Alembic revision `0003` adding `condition_key` (with a unique `(user_id, condition_key)` index), `calculation`, `resolved_at`, and `applied_at` to `ai_insights`, and regenerated `database/schema.sql`. Wired post-commit insight refreshes after new expenses, budget writes, and approved simulated smart-cart orders.
- Enforced strict 1-Click Apply Cap validation requiring explicit `confirm: true`, exact amount matching, strict Pydantic validation of `action_payload_json`, and live budget-support checks before updating `budget_allocations.weekly_cap_amount`.
- Built the live AI Insights page (`InsightsPage.jsx`, `InsightCard.jsx`) with summary cards, Active/Resolved views, severity filters, calculation explanations, estimated savings, 1-Click Apply Cap and Dismiss controls, and empty/resolved states, plus the compact `RecentInsights` panel on Overview.
- Passed all 135 backend tests (including 11 insight API & migration roundtrip tests), compiled PostgreSQL migration SQL offline for `0002:0003`, and verified the frontend production build.

## 2026-11-27 — Phase 10 Ask FinPulse AI Financial Assistant

- Implemented `POST /api/assistant/chat` backed by an extensible `AssistantProvider` protocol (`backend/app/services/assistant.py`) and deterministic rule-based NLU (`backend/app/services/assistant_nlu.py`) requiring no external LLM or API keys.
- Supported all nine financial intents (spending summary, category-wise spending, monthly income and unallocated cash, overspending analysis, remaining category budget, food delivery spending, upcoming grocery purchases, smart-cart platform comparisons, and hypothetical expense affordability scenarios) plus a safe fallback for unsupported questions and read-only refusal of mutation requests.
- Extracted natural-language category names, rupee amounts (`INR`, `Rs.`, `₹`, `k`, `lakh`), and date periods (`today`, `yesterday`, weeks, `last/next N days`, named months, `YYYY-MM`, ISO ranges), reading exact figures from existing analytics services and parameterised ORM queries while rolling back the session to guarantee strict read-only execution.
- Built the globally accessible `AssistantDrawer` in `AppLayout` with session conversation history, user and assistant bubbles, financial summary cards, expandable calculation assumptions, clickable in-app page links, suggested questions, loading/error/retry states, scrollable message log, clear-conversation control, and explicit rule-based synthetic demo data disclosure.
- Added 6 backend test groups in `backend/tests/test_assistant_api.py` verifying all example prompts against ground-truth analytics endpoints, period/entity extraction, affordability verdicts, empty history, unknown prompts, read-only mutation refusal, malformed payloads, SQL injection safety, and the extensible provider interface.
- Passed all 141 backend tests and the frontend production build.
