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
