# TradePulse
## Project Initiation Document (PID)

**End-to-End Financial Trading Data Pipeline & Medallion Analytics Lakehouse**

---

| | |
|---|---|
| **Course** | Big Data |
| **Program** | BS Data Science |
| **University** | Punjab University College of Information Technology (PUCIT) |
| **Term** | Fall 2026 |
| **Instructor** | _<instructor name>_ |
| **Submission Date** | _<date>_ |
| **Document Version** | 1.1 |

### Group Members

| # | Name | Roll No. | Primary Role |
|---|---|---|---|
| 1 | Bisma Munir | BSDSF23M005 | Data Engineer & Dashboard Lead |
| 2 | Naimah Rehman | BSDSF23M011 | Backend Developer & DevOps Lead |

---

## Table of Contents

1. Executive Summary
2. Problem Statement & Motivation
3. Project Objectives
4. Scope
5. Domain & Use Case
6. System Architecture
7. Data Strategy & Sources
8. Relational Schema Design (OLTP)
9. Technology Stack & Justification
10. Big Data Concepts Coverage
11. Medallion Architecture (Bronze / Silver / Gold)
12. Dimensional Model (Gold Layer Star Schema)
13. Data Volume Plan — 1 Million Records
14. Deployment Strategy — Blue-Green
15. Testing & Code Quality Strategy
16. Analytics & Dashboard Deliverables
17. Team Roles & Responsibilities
18. Timeline & Milestones
19. Risk Assessment
20. Expected Deliverables
21. Success Criteria
22. References

---

## 1. Executive Summary

TradePulse is a containerised, cloud-portable **quantitative trading platform and data engineering pipeline**. It exposes a REST API through which traders place buy/sell orders, the transactional records are persisted in a relational database, and the accumulated trade history is then processed through a **Medallion Architecture (Bronze → Silver → Gold)** into an **analytical star schema** that powers a business intelligence dashboard.

The project deliberately covers the complete modern big data lifecycle in one continuous, verifiable pipeline:

> API ingestion → relational storage → 1M+ record scale → lakehouse transformation → dimensional model → analytics dashboard, all delivered through automated testing, containerization, CI/CD with a static-analysis quality gate, and a zero-downtime blue-green cloud deployment. The project is deployed live in the cloud, but does not depend on any one provider; the platform will be chosen later.

Rather than selecting a generic retail or messaging use case, the project uses **quantitative finance** as its domain. This choice is justified because financial market data is genuinely high-volume and time-series in nature, because system downtime in a trading system has direct monetary consequences (which makes blue-green deployment a real requirement rather than an academic checkbox), and because risk/portfolio analytics naturally produce the numeric facts and descriptive dimensions required by dimensional modelling.

---

## 2. Problem Statement & Motivation

### 2.1 The Problem

Retail and small-scale trading activity generates a high-volume stream of transactional records, but this data is almost always left in its raw operational form. Three concrete gaps motivate this project:

1. **Raw transactional data is not analytical.** An order-book table answers "what happened" but cannot answer "which sector generated the most traded value last quarter" without expensive, repeated joins over millions of rows.
2. **Scale degrades naive reporting.** Once the trade table grows into the millions of rows, dashboards that query the OLTP database directly become slow and begin to compete with live transaction processing for resources.
3. **Deployment downtime is unacceptable in finance.** A retail trading service that goes offline for even a few minutes during a release can miss order executions, produce stale quotes, and create a direct financial and reputational loss.

### 2.2 The Solution

TradePulse solves these gaps by separating the pipeline into clear layers:

- The **API + relational database** remain optimised for fast transactional writes (OLTP).
- A **Medallion pipeline** extracts that operational data into a Parquet data lake, progressively cleans and enriches it, and finally materialises a **dimensional star schema** (Gold layer) optimised for analytical reads (OLAP).
- The pipeline is **metadata-driven**: control tables define what runs and in what order, and a scheduler starts it with one command.
- The **dashboard** queries only Gold-layer data, so it stays fast regardless of how large the transactional table becomes.
- **Blue-green deployment** guarantees that releasing a new version never interrupts live traffic.

---

## 3. Project Objectives

| # | Objective | Measure of Success |
|---|---|---|
| O1 | Design a normalised relational schema for a trading platform | 5+ related tables, documented ERD, referential integrity enforced |
| O2 | Implement a REST API for trading operations | 6+ functional endpoints, OpenAPI docs auto-generated at `/docs` |
| O3 | Achieve automated test and style compliance | pytest suite passing, flake8 clean (exit code 0) |
| O4 | Package the service for portable deployment | Multi-stage Dockerfile + docker-compose running API and DB together |
| O5 | Automate quality gating and release | GitHub Actions pipeline: lint → test → SonarQube gate → image push |
| O6 | Deploy with zero downtime | Live cloud deployment with a blue-green release (Docker Compose + Nginx), health-checked traffic switch and rollback |
| O7 | Operate at realistic data scale | **1,000,000+ synthetic trade records** loaded into PostgreSQL |
| O8 | Implement a lakehouse medallion pipeline | Working Bronze, Silver and Gold Parquet layers in the data lake |
| O9 | Deliver an analytical model, not raw tables | Gold star schema: 3 dimension tables + 1 fact table |
| O10 | Deliver decision-support analytics | Streamlit dashboard with KPIs and 4+ visualisations on Gold data |
| O11 | Run the pipeline without manual steps | A scheduler runs Bronze → Silver → Gold from control tables, and each task's result is recorded |

---

## 4. Scope

### 4.1 In Scope

- Relational schema design and DDL for the trading domain
- FastAPI REST service (stocks, orders, portfolios, health, batch ingestion)
- Unit + integration testing with pytest; linting with flake8
- Multi-stage Docker build and a local docker-compose stack
- GitHub Actions CI/CD with SonarQube/SonarCloud quality gate
- Live cloud deployment on a provider chosen later: PostgreSQL, data lake, blue-green release behind Nginx
- Synthetic data generation at 1M+ record scale
- PySpark Medallion ETL (Bronze → Silver → Gold), with no vendor-specific APIs
- Metadata-driven orchestration: control tables, run log and a scheduled runner
- Star schema dimensional model in the Gold layer
- Streamlit analytics dashboard

### 4.2 Out of Scope

- Real money movement, brokerage licences, or live exchange connectivity
- Real-time streaming ingestion (Kafka/Kinesis) — batch ingestion is used
- Machine learning price prediction or forecasting models
- Mobile or web front-end beyond the analytical dashboard
- User authentication and payment gateway integration
- Multi-region disaster recovery, or failover between hosts
- A dependency on any one cloud provider's proprietary services

The exclusion of ML is a deliberate design decision: the Gold layer's deliverable is a **dimensional model** for reporting, which is the standard analytical end-state for a data engineering project. This keeps the scope achievable within the term while remaining architecturally complete.

---

## 5. Domain & Use Case

**Domain:** Quantitative finance / retail trading systems.

TradePulse models a simplified electronic trading platform. A trader holds a portfolio, places buy or sell orders on listed stocks, and each fulfilled order produces an executed trade with price, quantity, commission and realised profit/loss.

**Core entities and their business meaning:**

- **Trader** — the account holder, classified by risk appetite
- **Stock** — a listed security belonging to a sector
- **Portfolio** — a trader's holdings and cash balance
- **Order** — an instruction to buy or sell (may be pending, filled or cancelled)
- **Trade** — the executed result of an order, with actual price and timestamp

**Why this domain fits the course:**

| Requirement | How the trading domain satisfies it |
|---|---|
| High data volume | Market activity produces thousands of trades per trading day |
| Time-series character | Every trade carries an execution timestamp, enabling trend analysis |
| Clear analytical questions | Volume by sector, peak trading hours, trader profitability, P&L trends |
| Real downtime cost | Financial services are the canonical example of downtime-sensitive systems |
| Natural fact/dimension split | Trades (facts) described by stock, trader and calendar (dimensions) |
| No hardware dependency | All data is software-generated or publicly available market data |

---

## 6. System Architecture

```
                        ┌──────────────────────────┐
                        │      Client / Tester     │
                        └────────────┬─────────────┘
                                     │ REST (JSON)
                                     ▼
                        ┌──────────────────────────┐
                        │   Nginx traffic switch   │
                        └──────┬────────────┬──────┘
                               ▼            ▼
                     ┌─────────────┐    ┌─────────────┐
                     │ FastAPI     │    │ FastAPI     │
                     │ BLUE        │    │ GREEN       │
                     └──────┬──────┘    └──────┬──────┘
                            └───────┬──────────┘
                                    │ transactional writes
                                    ▼
              ┌──────────────────────────────────────────┐
              │              PostgreSQL                  │
              │  public.*  OLTP tables (1M+ trades)      │
              │  etl.*     pipeline control tables       │
              └──────────────────┬───────────────────────┘
                                 │
       cron (scheduler) ──> python -m pipeline.run (PySpark)
                                 │
                                 ▼
              ┌──────────────────────────────────────────┐
              │     Data lake under LAKE_ROOT            │
              │     (local folder, MinIO or S3)          │
              │  bronze/  raw Parquet, as-is             │
              │  silver/  cleaned, deduped, enriched     │
              │  gold/    star schema (facts + dims)     │
              └──────────────────┬───────────────────────┘
                                 │ reads Gold only
                                 ▼
                    ┌────────────────────────────┐
                    │  Streamlit Dashboard       │
                    │  KPIs, trends, leaderboards│
                    └────────────────────────────┘
```

**Flow in words:**

1. The client calls the FastAPI REST endpoints through Nginx, which sends traffic to the live (blue or green) version.
2. Transactional records are written to PostgreSQL.
3. The scheduler starts the pipeline runner, which reads the control tables to decide what to run and in what order.
4. **Bronze** tasks copy source rows to Parquet.
5. **Silver** tasks clean and conform the data.
6. **Gold** tasks build the star schema.
7. The Streamlit dashboard reads only Gold-layer data, using the run log to pick the latest successful batch.

---

## 7. Data Strategy & Sources

The project does not depend on any paid vendor, private dataset, or physical sensor hardware. All data is obtained through software:

| Data | Source | Method |
|---|---|---|
| Stock reference data (tickers, company names, sectors, market cap tiers) | Public market data | Retrieved programmatically via a market-data Python library; stored once in the `stocks` table |
| Reference prices for realistic trade pricing | Same public market source | Daily OHLCV history sampled to price synthetic trades |
| Trader profiles (names, emails, signup dates, risk tiers) | `Faker` library | Procedurally generated, seeded for reproducibility |
| 1,000,000+ executed trades and orders | Custom generator script | Simulation constrained to market rules |

**Realism constraints applied to synthetic generation:**

- Timestamps restricted to trading sessions (market open to close, weekdays only)
- Prices derived from real historical ranges rather than uniform random numbers
- Quantities drawn from realistic share-lot distributions
- Buy/sell mix, commission rates and partial fills modelled explicitly
- A fixed random seed so the dataset can be regenerated identically for grading

This approach satisfies the requirement for synthetic data at scale while keeping every record internally consistent and business-plausible.

---

## 8. Relational Schema Design (OLTP)

The operational database is normalised (3NF) to keep transactional writes fast and consistent.

### 8.1 Entities

| Table | Purpose | Key Columns |
|---|---|---|
| `traders` | Platform users | `trader_id` (PK), `name`, `email` (unique), `risk_tier`, `created_at` |
| `stocks` | Listed securities | `stock_id` (PK), `ticker` (unique), `company_name`, `sector`, `current_price` |
| `portfolios` | Holdings and cash per trader | `portfolio_id` (PK), `trader_id` (FK), `cash_balance`, `total_equity` |
| `orders` | Buy/sell instructions | `order_id` (PK), `portfolio_id` (FK), `stock_id` (FK), `side`, `quantity`, `limit_price`, `status`, `created_at` |
| `trades` | Executed fills | `trade_id` (PK), `order_id` (FK), `execution_price`, `executed_quantity`, `commission`, `executed_at` |
| `price_history` | Daily OHLCV reference | `price_id` (PK), `stock_id` (FK), `trade_date`, `open`, `high`, `low`, `close`, `volume` |

### 8.2 Relationships

```
traders 1 ────< portfolios 1 ────< orders 1 ────< trades
                                      │
stocks  1 ────< orders                │
stocks  1 ────< price_history         │
stocks  1 ────────────────────────────┘
```

- One trader holds one or more portfolios
- One portfolio issues many orders
- One order produces one or more trades (partial fills)
- One stock appears in many orders and trades

Referential integrity is enforced with foreign keys, and indexes are placed on the high-selectivity columns (`traders.email`, `stocks.ticker`) and on join/filter columns (`orders.portfolio_id`, `trades.executed_at`) to keep API response times low at million-row scale.

### 8.3 From OLTP to OLAP

This normalised schema is correct for transactions but unsuitable for analytics. The Medallion pipeline exists precisely to transform it into the denormalised star schema described in Section 12.

---

## 9. Technology Stack & Justification

| Layer | Technology | Why this choice is necessary |
|---|---|---|
| API framework | **FastAPI (Python 3.11)** | Async performance, automatic OpenAPI documentation, Pydantic request/response validation — validation is critical when ingesting financial records |
| ORM / DB driver | **SQLAlchemy + psycopg2** | Portable models, connection pooling, safe parameterised queries, and support for bulk inserts at million-row scale |
| Relational database | **PostgreSQL 15** | ACID-compliant OLTP store; also holds the pipeline control tables. Runs in Docker or as any managed PostgreSQL |
| Lake storage | **Local folder or MinIO**, or the chosen cloud's object storage | Parquet lake layers, located by the `LAKE_ROOT` setting. Analytical files should not live in the transactional database |
| ETL engine | **PySpark** | Distributed transformation of large Parquet datasets; plain PySpark, so AWS Glue or another Spark service can run it |
| Orchestration | **cron + control tables** | What to run, its dependencies and its history are data in PostgreSQL, not tied to a cloud scheduler |
| Unit/integration testing | **pytest** | Standard Python test framework; fixtures make database and API tests clean |
| Style enforcement | **flake8** | Enforces PEP 8, catches unused imports and excessive complexity before review |
| Static analysis gate | **SonarQube / SonarCloud** | Objective quality gate on bugs, vulnerabilities, code smells and coverage — prevents low-quality code from reaching production |
| Containerization | **Docker + Docker Compose** | Guarantees identical runtime locally and on any server; compose brings up the whole stack |
| CI/CD | **GitHub Actions** | Automates lint, test, scan, build and release on every push |
| Container registry | **GitHub Container Registry** | Versioned image storage next to the repository, usable from any host |
| Traffic switching | **Nginx** | Sends traffic to the blue or green API and reloads without dropping in-flight requests |
| Dashboard | **Streamlit** | Fastest route to a data application in pure Python, ideal for an analytics deliverable |
| Version control | **Git + GitHub (branch strategy)** | Feature-branch workflow with `main` / `dev` / feature branches protects the production line |

**Cloud platform:** to be chosen later. The stack is deployed there for the live system; a laptop with Docker is used for development. If the choice is AWS, RDS, S3, Glue and EventBridge can stand in for the matching components.

---

## 10. Big Data Concepts Coverage

This table is the core justification of the project: every concept taught in the course maps to a concrete, submitted artefact.

| Course Concept | Where it appears in TradePulse |
|---|---|
| Use case selection & requirement analysis | Section 5 — trading domain with defined entities and questions |
| Schema design / data modelling | Section 8 — normalised 6-table OLTP schema with keys and indexes |
| REST API development | FastAPI service with 6+ endpoints and OpenAPI docs |
| Unit & integration testing | pytest suite covering business logic and endpoint contracts |
| Code quality / linting | flake8 with a documented configuration |
| Containerization | Multi-stage Dockerfile, docker-compose stack |
| CI/CD automation | GitHub Actions workflow across 5 stages |
| Static code analysis | SonarQube quality gate blocking the pipeline on new issues |
| Cloud deployment | Docker Compose stack deployed live on a cloud platform, not tied to one provider |
| Zero-downtime release | Blue-green deployment with health checks and rollback |
| Database service | PostgreSQL in Docker; any managed PostgreSQL through `DATABASE_URL` |
| Synthetic data generation at scale | 1,000,000+ record generator with reproducibility seed |
| Object storage / data lake | Bronze, Silver, Gold Parquet layers (local folder, MinIO or S3) |
| Batch ETL / distributed processing | PySpark transformation jobs |
| Pipeline orchestration | Control tables with dependencies, watermarks and a run log |
| Medallion architecture | Three-layer progressive refinement pipeline |
| Dimensional modelling | Gold-layer star schema with fact and dimension tables |
| Analytical modelling | Aggregate KPIs and grain-defined fact table |
| Data visualisation | Streamlit dashboard over the Gold layer |

---

## 11. Medallion Architecture (Bronze / Silver / Gold)

### 11.1 Bronze — Raw Acquisition

- **Input:** extract from PostgreSQL (`trades`, `orders`, `traders`, `stocks`, `portfolios`, `positions`, `price_history`)
- **Output:** `LAKE_ROOT/bronze/<entity>/batch_id=<id>/` as Parquet
- **Load type:** `orders`, `trades` and `price_history` are incremental (watermark plus a 1-hour overlap); the other tables are full copies
- **Rules:** no transformation, no filtering, no cleaning; append-only, one folder per batch
- **Purpose:** an audit trail of what was extracted, so later layers can be rebuilt from it

### 11.2 Silver — Cleansed & Conformed

Silver repairs the defects that are unavoidable in generated and operational data:

| Transformation | Reason |
|---|---|
| Remove duplicate `trade_id` records | The incremental overlap window and re-runs can duplicate rows |
| Quarantine malformed or unparseable records | Defence in depth: PostgreSQL `CHECK` constraints already reject negative prices, zero quantities and negative commissions, so this catches corruption introduced in Bronze or in historical source data rather than dirty OLTP rows |
| Cast timestamps to a single timezone and truncate to the day | Enables consistent date-level aggregation |
| Standardise ticker symbols (uppercase, trimmed) | Prevents `aapl` and `AAPL` being treated as different stocks |
| Derive `gross_amount`, `net_amount`, `commission_rate` | Business metrics computed once, centrally |
| Validate that `executed_at` falls inside a trading session | Flags out-of-session trades (`is_out_of_session`), such as API orders placed outside NYSE hours; they are kept and counted in Gold |
| Reconcile `orders.filled_quantity` against the sum of its fills | The only invariant the database cannot `CHECK` (it spans rows); catches a lost or duplicated fill |
| Join trade → order → stock → trader to create a denormalised conformed view | Removes repeated join cost from downstream steps |

**Output:** `LAKE_ROOT/silver/trades/batch_id=<id>/` — clean, typed, keyed Parquet, rebuilt in full each run.

### 11.3 Gold — Business-Ready Analytical Model

- **Output:** `LAKE_ROOT/gold/<table>/batch_id=<id>/` — star schema tables (Section 12), rebuilt in full each run
- **Rules:** aggregated to a defined grain, surrogate keys assigned in source-ID order so they stay the same between rebuilds, fully denormalised for fast dashboard queries

**Layer summary:**

| Layer | Data quality | Consumer | Partitioning |
|---|---|---|---|
| Bronze | Raw, unvalidated | Data engineers (reprocessing) | By batch |
| Silver | Clean, typed, conformed | Downstream modelling jobs | By batch, then trade date |
| Gold | Aggregated, modelled | BI dashboard, analysts | By batch, then date key |

### 11.4 Orchestration — Metadata-Driven

Three tables in a separate `etl` schema drive the pipeline:

| Table | Holds |
|---|---|
| `etl.task_config` | One row per task: layer, handler, source, target path, load type, watermark column |
| `etl.task_dependency` | Which tasks must succeed first |
| `etl.run_log` | Status, watermarks, row counts and errors for every task run |

A scheduler runs `python -m pipeline.run`. A failed task does not move its watermark, tasks that depend on it are skipped, and readers use only batches marked `SUCCESS`. A nightly schedule is the working example; the final frequency is not yet decided. Full design: [`pipeline-control-design.md`](pipeline-control-design.md).

---

## 12. Dimensional Model (Gold Layer Star Schema)

The Gold layer's analytical model is a **Kimball star schema**. It is the project's primary analytical deliverable.

### 12.1 Diagram

```
        ┌────────────────────┐        ┌────────────────────────┐
        │      dim_date      │        │      dim_stock         │
        │  date_key   (PK)   │        │  stock_key      (PK)   │
        │  full_date         │        │  stock_id              │
        │  day_name          │        │  ticker                │
        │  month             │        │  company_name          │
        │  quarter           │        │  sector                │
        │  year              │        │  market_cap_category   │
        │  is_trading_day    │        │  exchange              │
        └─────────┬──────────┘        └───────────┬────────────┘
                  │                               │
                  ▼                               ▼
        ┌──────────────────────────────────────────────────────┐
        │                fact_daily_trades                     │
        │  date_key        (FK)                                │
        │  stock_key       (FK)                                │
        │  trader_key      (FK)                                │
        │  trade_count                                         │
        │  buy_volume / sell_volume                            │
        │  total_traded_value                                  │
        │  avg_execution_price                                 │
        │  total_commission                                    │
        │  net_profit_loss                                     │
        └───────────────────────────┬──────────────────────────┘
                                    │
                                    ▼
                        ┌───────────────────────┐
                        │      dim_trader       │
                        │  trader_key   (PK)    │
                        │  trader_code          │
                        │  risk_tier            │
                        │  country              │
                        │  account_created_date │
                        └───────────────────────┘
```

### 12.2 Grain

**One row per (trading date × stock × trader).**

This grain is chosen because it answers all the dashboard's questions (daily volume, sector performance, trader activity) while staying small enough to render instantly. Any finer grain would inflate row counts without adding reporting value.

### 12.3 Table Definitions

**`dim_stock`** — descriptive attributes of each security
`stock_key (PK)`, `stock_id`, `ticker`, `company_name`, `sector`, `market_cap_category`, `exchange`

**`dim_date`** — calendar attributes for time intelligence
`date_key (PK)`, `full_date`, `day_name`, `day_of_week`, `month`, `quarter`, `year`, `is_trading_day`

**`dim_trader`** — anonymised trader attributes
`trader_key (PK)`, `trader_code`, `risk_tier`, `country`, `account_created_date`

**`fact_daily_trades`** — business measures (additive and non-additive, see 12.4)
`date_key (FK)`, `stock_key (FK)`, `trader_key (FK)`, `trade_count`, `buy_volume`, `sell_volume`, `total_traded_value`, `total_traded_quantity`, `avg_execution_price`, `total_commission`, `net_profit_loss`

**`agg_hourly_activity`** — a small summary beside the star schema, for the day × hour heatmap (the fact grain has no hour). One row per date × hour in New York time:
`date_key (FK)`, `hour_of_day`, `trade_count`, `total_traded_quantity`, `total_traded_value`

### 12.4 Design Decisions Worth Noting

- **Surrogate keys** (`stock_key`, `trader_key`) decouple the warehouse from OLTP identifiers, so source-system changes never break historical reporting.
- **`dim_date` is pre-populated**, including non-trading days, so time-series charts have a continuous axis and gaps become visible rather than silently collapsing.
- **Additive and non-additive measures are separated.** `trade_count`, `buy_volume`, `sell_volume`, `total_traded_value`, `total_traded_quantity`, `total_commission` and `net_profit_loss` are additive: any grouping (by sector, by month, by risk tier) is a simple `SUM`. `avg_execution_price` is **non-additive** — it must be recomputed as `SUM(total_traded_value) / SUM(total_traded_quantity)`, never averaged or summed, and therefore the fact table also stores `total_traded_quantity` as the denominator.
- **No personally identifying information** is carried into Gold; `dim_trader` exposes a code and a risk tier only, reflecting sound data-handling practice.

---

## 13. Data Volume Plan — 1 Million Records

### 13.1 Composition

| Entity | Target Rows |
|---|---|
| `trades` | **1,000,000** |
| `orders` | ~400,000 |
| `traders` | 1,000 |
| `portfolios` | 5,000 |
| `stocks` | 50 |
| `price_history` | ~25,000 (50 tickers × 500 trading days) |

### 13.2 Why these numbers are realistic

- 1,000,000 trades over 24 months ≈ 1,370 trades per calendar day, or roughly **2,000 trades per trading day** (about 501 sessions) — normal throughput for a small-to-mid brokerage.
- 1,000 traders averaging 1,000 trades over two years is a plausible active-retail profile.
- 50 heavily traded large-cap tickers is a realistic watchlist size.
- As a cross-check, 50 tickers of one-minute OHLCV bars for a single year alone would exceed 4.8 million rows, confirming that financial market data reaches this volume naturally rather than by artificial padding.

### 13.3 Loading Strategy

- Generation and insertion are **decoupled**: the generator writes chunked batches, the loader inserts them.
- Inserts use **batched bulk loading (50,000 rows per commit)** rather than row-by-row inserts, which reduces load time from hours to minutes.
- A **fixed random seed** guarantees the same dataset on regeneration, so grading and demos are reproducible.
- The load is **idempotent**: re-running truncates or upserts rather than duplicating.

### 13.4 Purpose

Million-row scale is not a decoration — it is what forces the architectural decisions in this project. At this volume, direct dashboard queries against OLTP become visibly slow, the benefit of Parquet columnar storage and partitioning becomes measurable, and aggregation pushdown into Gold becomes demonstrably necessary.

---

## 14. Deployment Strategy — Blue-Green

### 14.1 Why zero downtime matters here

A trading API cannot be taken offline for a release. During downtime, order submissions fail, quotes go stale, and executed trades are missed — each of which is a direct financial and trust loss. This makes blue-green deployment a functional requirement of the domain, not a technical preference.

### 14.2 Mechanism

```
                    ┌───────────────────────────┐
        Traffic ───▶│           Nginx           │
                    └─────────┬─────────────────┘
                              │ 100% traffic
                    ┌─────────▼─────────┐
                    │  BLUE container   │  ← current stable version
                    │  (v1.0 live)      │
                    └───────────────────┘

    New release:   ┌───────────────────┐
                    │  GREEN container  │  ← v1.1 started & health-checked
                    │  (no traffic yet) │
                    └───────────────────┘

    After /health passes → Nginx is reloaded to point at Green
    On any failure        → traffic stays on Blue
```

### 14.3 Release Procedure

1. GitHub Actions builds the image and pushes it to **GitHub Container Registry**.
2. A release script on the Docker host, run by a self-hosted GitHub Actions runner or by hand, starts the new image as the idle colour; the live colour keeps serving 100% of traffic.
3. The script calls **`GET /health`** on the new container repeatedly.
4. Only after it is healthy does the script point Nginx at it and reload. A reload lets in-flight requests finish.
5. If health checks fail, traffic never moves and the new container is stopped.
6. The old container is kept until the release is confirmed, so rollback is one switch back.

Both versions share one database, so a release's schema changes must work with the old version too.

**Target:** no failed requests during a release. This covers releases only: with a single host, a host failure still causes an outage.

### 14.4 Where It Runs

The live system runs in the cloud on a virtual machine with Docker; a laptop is used for development. The cloud platform will be chosen later. If it is AWS, the same release could instead use ECS Fargate, an ALB and CodeDeploy.

---

## 15. Testing & Code Quality Strategy

### 15.1 Test Layers

| Layer | What is verified | Example |
|---|---|---|
| **Unit** | Pure business logic in isolation | Portfolio balance decreases by `quantity × price + commission` after a buy |
| **Unit** | Validation rules | Rejecting a sell order that exceeds held quantity |
| **Integration** | API contract via FastAPI `TestClient` | `POST /api/v1/orders/create` returns 201; malformed body returns 422 |
| **Integration** | Read endpoints | `GET /api/v1/stocks/{ticker}` returns the correct payload; unknown ticker returns 404 |
| **Integration** | Health endpoint | `GET /health` returns 200 (used by the release script) |
| **Data** | ETL correctness | Deduplication actually reduces the row count; measures match source totals |

**Target:** ≥80% coverage on the `api/app` layer, with the pytest suite required to pass before any image is built.

### 15.2 Style & Static Analysis

- **flake8:** `max-line-length = 100`, `max-complexity = 10`, unused imports and undefined names treated as errors.
- **SonarQube/SonarCloud quality gate:** reports on bugs, vulnerabilities, security hotspots, code smells and duplication. The pipeline **fails** if the gate fails, so poor-quality code cannot reach `main` or production.

### 15.3 CI/CD Pipeline Stages

```
push / pull request
        │
        ▼
 1. Lint          flake8 api pipeline tests
        │
        ▼
 2. Test          pytest + coverage → coverage.xml
        │
        ▼
 3. Quality gate  SonarQube scan → gate pass/fail
        │
        ▼
 4. Build         docker build → tag with commit SHA
        │
        ▼
 5. Publish       push image to GitHub Container Registry
        │
        ▼
 6. Release       blue-green script → health check → Nginx switch
```

Any failing stage stops the pipeline, so a broken build cannot be released.

---

## 16. Analytics & Dashboard Deliverables

The dashboard consumes **only** the Gold layer.

### 16.1 KPI Cards

- Total traded value (period)
- Total trade count
- Active stocks traded
- Net profit/loss
- Average commission per trade

### 16.2 Visualisations

| Visualisation | Question answered |
|---|---|
| **Daily trading volume trend** (with moving average) | Is market participation rising or falling? |
| **Sector breakdown** (share of traded value) | Which sectors dominate trading activity? |
| **Top 10 most traded stocks** | Where is liquidity concentrated? |
| **Top 10 traders by P&L** | Which traders generate returns? |
| **Trading activity heatmap** (day of week × hour) | When does activity peak? |
| **Risk-tier distribution** | How is activity spread across conservative/moderate/aggressive accounts? |

Every chart is backed by a documented Gold table and a stated grain, so each number on screen is traceable to its source.

---

## 17. Team Roles & Responsibilities

| Member | Role | Responsibilities |
|---|---|---|
| **Bisma Munir** (BSDSF23M005) | Data Engineer & Dashboard Lead | Synthetic data generator (1M records), PostgreSQL data loading, data lake design, PySpark Bronze→Silver→Gold jobs, star schema modelling, Streamlit dashboard, Gold-layer validation |
| **Naimah Rehman** (BSDSF23M011) | Backend Developer & DevOps Lead | OLTP schema and DDL, FastAPI implementation, pytest suite and flake8 configuration, Dockerfile and docker-compose, GitHub Actions workflow, SonarQube setup, Docker/Nginx blue-green release |
| **Both** | Integration & QA | Shared architecture decisions, pipeline control tables and runner (split still to be agreed), end-to-end verification, documentation, final demonstration |

The split is deliberately complementary: one member owns the **data plane** (storage → lakehouse → analytics), the other owns the **service plane** (API → tests → containers → cloud), and the contract between them — the relational schema — is designed jointly in Stage 1.

---

## 18. Timeline & Milestones

Eight-week plan (dates indicative; adjusted to the course calendar).

| Week | Milestone | Owner | Deliverable |
|---|---|---|---|
| 1 | Requirements, schema design, repo & branch setup | Both | ERD, `main`/`dev`/feature branches |
| 2 | FastAPI implementation (models, schemas, routes) | Naimah | Working API with OpenAPI docs |
| 3 | pytest suite + flake8 clean-up | Naimah | Passing tests, lint report |
| 4 | Dockerization + docker-compose stack | Naimah | Reproducible local environment |
| 5 | CI/CD pipeline + SonarQube gate | Naimah | Green pipeline on every push |
| 6 | Cloud provisioning and blue-green deployment | Naimah | Live URL, zero-downtime release proof |
| 7 | 1M synthetic records into PostgreSQL; control tables, Bronze + Silver ETL | Bisma | Seeded database, lake layers populated |
| 8 | Gold star schema, dashboard, documentation, demo | Bisma | Star schema, live dashboard, final report |

**Buffer:** Weeks 7–8 are intentionally paired so that if the release work slips, the data pipeline still progresses independently — the two workstreams are decoupled after Week 1.

---

## 19. Risk Assessment

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Cloud cost overruns or free-tier exhaustion | Medium | High | Choose the platform with cost in mind; keep resources minimal and stop them when idle; document what is provisioned |
| R2 | Synthetic data proves unrealistic or duplicates on re-run | Medium | Medium | Fixed seed, business-rule constraints, idempotent loader, validation queries on aggregates |
| R3 | SonarQube quality gate blocks releases late in the schedule | Medium | Medium | Introduce the gate in Week 5, not at the end; fix issues incrementally as they appear |
| R4 | Blue-green misconfiguration (Nginx upstream, health check path) | Medium | High | Verify `/health` on each container directly; rehearse the release with a trivial image change; confirm rollback works |
| R5 | PySpark local setup friction (Java dependency) | Medium | Medium | Provide a documented environment setup; keep transformations portable so they also run as plain Python on small samples |
| R6 | Scope creep (requests for ML, auth, streaming) | High | Medium | Scope is fixed in Section 4; extras logged as future work rather than implemented |
| R7 | Team member unavailability near submission | Low | High | Parallel workstreams; every artefact committed to its own branch so partial work is never lost |
| R8 | Choosing the cloud platform late delays the release milestone | Medium | Medium | Choose it before Week 6; build and test everything with Docker until then |

---

## 20. Expected Deliverables

1. **GitHub repository** with `main`, `dev` and feature branches, showing a real feature-branch workflow
2. **Relational schema** (DDL + ERD) for the trading domain
3. **FastAPI service** with OpenAPI documentation
4. **pytest suite** with coverage report; **flake8** clean run
5. **Dockerfile** and **docker-compose** stack
6. **GitHub Actions CI/CD workflow** with a SonarQube quality gate
7. **Live cloud deployment** using blue-green release, including release log evidence
8. **PostgreSQL database** populated with **1,000,000+ trade records**
9. **Data lake** with Bronze, Silver and Gold Parquet layers
10. **PySpark transformation jobs** and the metadata-driven runner with its control tables
11. **Star schema** in the Gold layer (3 dimensions + 1 fact table)
12. **Streamlit dashboard** with KPIs and visualisations
13. **Documentation:** README, architecture notes, this PID, and a final report
14. **Demonstration** of the full pipeline end to end

---

## 21. Success Criteria

The project is considered complete and successful when:

- A new trade can be submitted through the API, persisted in PostgreSQL, and observed in the Gold-layer star schema after the pipeline runs
- The pytest suite passes and flake8 reports zero issues
- The scheduler runs the pipeline end to end with no manual steps
- The CI/CD pipeline runs to completion with a passing SonarQube gate
- A release can be deployed to production with **no failed requests** and with a verified automatic rollback path
- The database holds **1,000,000+ trade records** and the dashboard still responds in interactive time
- Every dashboard figure is reproducible from a documented Gold table

---

## 22. References

1. FastAPI Documentation — <https://fastapi.tiangolo.com>
2. SQLAlchemy Documentation — <https://docs.sqlalchemy.org>
3. pytest Documentation — <https://docs.pytest.org>
4. flake8 Documentation — <https://flake8.pycqa.org>
5. Docker Documentation — <https://docs.docker.com>
6. GitHub Actions Documentation — <https://docs.github.com/actions>
7. SonarQube Documentation — <https://docs.sonarsource.com>
8. Nginx Documentation — <https://nginx.org/en/docs/>
9. PostgreSQL Documentation — <https://www.postgresql.org/docs/>
10. Apache Spark Documentation — <https://spark.apache.org/docs/latest>
11. Databricks, "What is the Medallion Architecture?" — <https://docs.databricks.com>
12. Kimball, R. & Ross, M., *The Data Warehouse Toolkit*, 3rd Edition, Wiley, 2013
13. Streamlit Documentation — <https://docs.streamlit.io>
