# TradePulse: Metadata-Driven Pipeline Design

**Status:** draft for review · **Date:** 2026-12-24
**Owners:** Bisma Munir (BSDSF23M005), Naimah Rehman (BSDSF23M011)

## 1. Goal

Run Bronze → Silver → Gold automatically from control tables, without tying the pipeline to one
cloud. A scheduler starts one command. The command reads the control tables to decide what to run,
in what order, and from which point.

This builds on the [OLTP schema design](schema-design.md), v1.4.

## 2. Decisions

| Piece | Choice | If deployed on AWS |
|---|---|---|
| Control tables | PostgreSQL, separate `etl` schema | RDS |
| Scheduler | cron in a Docker container | EventBridge can call the same command |
| Processing | plain PySpark, no Glue-specific APIs | Glue can run it |
| Lake storage | local folder or MinIO | S3 |

```
scheduler ──> python -m pipeline.run ──reads/writes──> etl.* (PostgreSQL)
                        │
                        ├──> Bronze: copy source tables to Parquet
                        ├──> Silver: deduplicate, validate, join
                        └──> Gold:   dimensions and fact_daily_trades
```

Portability rules:

1. Locations come from environment variables: `DATABASE_URL` and `LAKE_ROOT`.
2. `etl.task_config.target_path` is relative to `LAKE_ROOT`.
3. The scheduler only starts the run. Ordering, retries of failed work and logging live in the runner.

## 3. Control tables

Three tables: what to run, what it depends on, and what happened.

```sql
CREATE SCHEMA etl;

CREATE TABLE etl.task_config (
    task_name        VARCHAR(80)  PRIMARY KEY,
    layer            VARCHAR(8)   NOT NULL,
    handler          VARCHAR(80)  NOT NULL,
    source_table     VARCHAR(80),
    target_path      VARCHAR(200) NOT NULL,
    load_type        VARCHAR(12)  NOT NULL,
    watermark_column VARCHAR(63),
    overlap          INTERVAL     NOT NULL DEFAULT '0',
    key_columns      TEXT[]       NOT NULL,
    is_active        BOOLEAN      NOT NULL DEFAULT TRUE,
    CONSTRAINT task_layer_valid     CHECK (layer IN ('BRONZE', 'SILVER', 'GOLD')),
    CONSTRAINT task_load_type_valid CHECK (load_type IN ('FULL', 'INCREMENTAL')),
    CONSTRAINT task_watermark_match CHECK (
        (load_type = 'INCREMENTAL') = (watermark_column IS NOT NULL)
    ),
    CONSTRAINT task_bronze_source   CHECK (layer <> 'BRONZE' OR source_table IS NOT NULL),
    CONSTRAINT task_path_relative   CHECK (
        target_path NOT LIKE '/%' AND target_path NOT LIKE '%:%'
    )
);

CREATE TABLE etl.task_dependency (
    task_name  VARCHAR(80) NOT NULL REFERENCES etl.task_config (task_name),
    depends_on VARCHAR(80) NOT NULL REFERENCES etl.task_config (task_name),
    PRIMARY KEY (task_name, depends_on),
    CONSTRAINT dependency_not_self CHECK (task_name <> depends_on)
);

CREATE TABLE etl.run_log (
    run_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id       UUID        NOT NULL,
    task_name      VARCHAR(80) NOT NULL REFERENCES etl.task_config (task_name),
    status         VARCHAR(8)  NOT NULL DEFAULT 'RUNNING',
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    watermark_from TIMESTAMPTZ,
    watermark_to   TIMESTAMPTZ,
    rows_read      BIGINT,
    rows_written   BIGINT,
    rows_rejected  BIGINT,
    error_message  TEXT,
    CONSTRAINT run_status_valid CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED', 'SKIPPED'))
);

CREATE INDEX idx_run_log_last_success ON etl.run_log (task_name, run_id DESC)
    WHERE status = 'SUCCESS';
```

## 4. Initial configuration

```sql
INSERT INTO etl.task_config
    (task_name, layer, handler, source_table, target_path,
     load_type, watermark_column, overlap, key_columns)
VALUES
    ('bronze.traders',       'BRONZE', 'extract', 'public.traders',
     'bronze/traders',       'FULL', NULL, '0', '{trader_id}'),
    ('bronze.stocks',        'BRONZE', 'extract', 'public.stocks',
     'bronze/stocks',        'FULL', NULL, '0', '{stock_id}'),
    ('bronze.portfolios',    'BRONZE', 'extract', 'public.portfolios',
     'bronze/portfolios',    'FULL', NULL, '0', '{portfolio_id}'),
    ('bronze.positions',     'BRONZE', 'extract', 'public.positions',
     'bronze/positions',     'FULL', NULL, '0', '{portfolio_id,stock_id}'),
    ('bronze.orders',        'BRONZE', 'extract', 'public.orders',
     'bronze/orders',        'INCREMENTAL', 'updated_at', '1 hour', '{order_id}'),
    ('bronze.trades',        'BRONZE', 'extract', 'public.trades',
     'bronze/trades',        'INCREMENTAL', 'created_at', '1 hour', '{trade_id}'),
    ('bronze.price_history', 'BRONZE', 'extract', 'public.price_history',
     'bronze/price_history', 'INCREMENTAL', 'created_at', '1 hour', '{price_id}'),
    ('silver.trades',        'SILVER', 'silver_trades', NULL,
     'silver/trades',        'FULL', NULL, '0', '{trade_id}'),
    ('gold.dim_stock',       'GOLD', 'dim_stock', NULL,
     'gold/dim_stock',       'FULL', NULL, '0', '{stock_id}'),
    ('gold.dim_trader',      'GOLD', 'dim_trader', NULL,
     'gold/dim_trader',      'FULL', NULL, '0', '{trader_code}'),
    ('gold.dim_date',        'GOLD', 'dim_date', NULL,
     'gold/dim_date',        'FULL', NULL, '0', '{full_date}'),
    ('gold.fact_daily_trades', 'GOLD', 'fact_daily_trades', NULL,
     'gold/fact_daily_trades', 'FULL', NULL, '0', '{date_key,stock_key,trader_key}');

INSERT INTO etl.task_dependency (task_name, depends_on)
VALUES
    ('silver.trades', 'bronze.trades'),
    ('silver.trades', 'bronze.orders'),
    ('silver.trades', 'bronze.portfolios'),
    ('silver.trades', 'bronze.stocks'),
    ('silver.trades', 'bronze.traders'),
    ('gold.dim_stock', 'bronze.stocks'),
    ('gold.dim_trader', 'bronze.traders'),
    ('gold.fact_daily_trades', 'silver.trades'),
    ('gold.fact_daily_trades', 'gold.dim_stock'),
    ('gold.fact_daily_trades', 'gold.dim_trader'),
    ('gold.fact_daily_trades', 'gold.dim_date');
```

**Still to add, in migration `0003`:** the heatmap table (schema design, section 8.2).

```sql
INSERT INTO etl.task_config
    (task_name, layer, handler, source_table, target_path,
     load_type, watermark_column, overlap, key_columns)
VALUES
    ('gold.agg_hourly_activity', 'GOLD', 'agg_hourly_activity', NULL,
     'gold/agg_hourly_activity', 'FULL', NULL, '0', '{date_key,hour_of_day}');

INSERT INTO etl.task_dependency (task_name, depends_on)
VALUES
    ('gold.agg_hourly_activity', 'silver.trades'),
    ('gold.agg_hourly_activity', 'gold.dim_date');
```

## 5. How a run works

1. Take a PostgreSQL advisory lock. If another run holds it, exit. The lock is released if the
   process dies.
2. Read the active tasks and dependencies, sort them into dependency order, and fail on a cycle.
3. Create one `batch_id` for the run.
4. For each task, if a dependency did not succeed in this run, log `SKIPPED`. Otherwise log
   `RUNNING` and call its handler.
5. On success, record row counts and `watermark_to`. On failure, record the error and carry on
   with tasks that do not depend on it.
6. Exit with a non-zero code if any task failed or was skipped.

**Watermarks.** For an incremental task:

```
watermark_from = watermark_to of the last SUCCESS  (beginning of time on the first run)
watermark_to   = source database now() - 1 minute
rows           = column >= watermark_from - overlap AND column < watermark_to
```

A failed run never moves the watermark, so the next run covers the same rows. The 1-hour overlap
relies on the transaction timeouts in the schema design, section 8.1.

**Output folders.** Every task writes to `LAKE_ROOT/<target_path>/batch_id=<id>/`. Readers use only
batches marked `SUCCESS`, so half-written output is ignored.

- `FULL` sources: Silver and Gold read the latest successful batch.
- `INCREMENTAL` sources: read all successful batches and keep one row per key. For `orders`, keep
  the row with the newest `updated_at`.

Bronze keeps raw batches, including overlap duplicates, and Silver removes them.

Silver and Gold are rebuilt in full each run, which is the simplest option at about 1M trades.
Surrogate keys must be assigned in source-ID order so they stay the same between rebuilds.

## 6. Operating it

**Schedule.** For example, nightly at 01:00 in the container's time zone:

```
0 1 * * * python -m pipeline.run
```

**Adding a source table.** Insert a `task_config` row with handler `extract`, plus any dependency
rows. New Silver or Gold outputs also need a handler in code.

**Reset after reseeding.** Reseeding reuses the same IDs. Clear the run history and the whole lake
together with the source tables:

```sql
TRUNCATE etl.run_log;
```

**Migrations.** Create the `etl` schema and its rows through Alembic. Include the schema in
Alembic's autogenerate settings so it is not reported as drift.

## 7. Scope change

The team has agreed that the original scope can change. The system is deployed live in the cloud, but
neither the pipeline nor the API depends on AWS; the platform will be chosen later. The API's blue-green release uses Docker Compose
with an Nginx traffic switch and images in GitHub Container Registry (project initiation document,
section 14). The whole stack runs on a cloud VM with Docker from any provider.

Outside a single Docker host, check that:

- a managed PostgreSQL allows the `citext` extension, and the runner keeps one session for its
  advisory lock (a transaction-mode connection pooler would break this);
- cloud object storage has its Spark connector and credentials configured for `LAKE_ROOT`.

## 8. Open questions

- Which cloud platform hosts the live system?
- Is nightly frequent enough?
