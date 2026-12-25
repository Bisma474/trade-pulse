CREATE EXTENSION IF NOT EXISTS citext;

CREATE TABLE traders (
    trader_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       VARCHAR(120) NOT NULL,
    email      CITEXT       NOT NULL,
    risk_tier  VARCHAR(16)  NOT NULL DEFAULT 'MODERATE',
    country    CHAR(2)      NOT NULL DEFAULT 'PK',
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT traders_email_key       UNIQUE (email),
    CONSTRAINT traders_name_not_blank  CHECK (length(btrim(name)) > 0),
    CONSTRAINT traders_email_shape     CHECK (email LIKE '%_@_%._%'),
    CONSTRAINT traders_risk_tier_valid CHECK (risk_tier IN ('CONSERVATIVE','MODERATE','AGGRESSIVE')),
    CONSTRAINT traders_country_shape   CHECK (country ~ '^[A-Z]{2}$')
);

CREATE TABLE stocks (
    stock_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticker              VARCHAR(10)    NOT NULL,
    company_name        VARCHAR(160)   NOT NULL,
    sector              VARCHAR(40)    NOT NULL,
    market_cap_category VARCHAR(16)    NOT NULL,
    exchange            VARCHAR(16)    NOT NULL DEFAULT 'NASDAQ',
    current_price       NUMERIC(18,6)  NOT NULL,
    created_at          TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT stocks_ticker_key             UNIQUE (ticker),
    CONSTRAINT stocks_ticker_shape           CHECK (ticker ~ '^[A-Z][A-Z0-9.-]{0,9}$'),
    CONSTRAINT stocks_market_cap_valid       CHECK (market_cap_category IN ('LARGE','MID','SMALL')),
    CONSTRAINT stocks_exchange_valid         CHECK (exchange IN ('NASDAQ','NYSE','AMEX')),
    CONSTRAINT stocks_current_price_positive CHECK (current_price > 0),
    CONSTRAINT stocks_sector_not_blank       CHECK (length(btrim(sector)) > 0)
);

CREATE TABLE portfolios (
    portfolio_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trader_id    BIGINT         NOT NULL,
    name         VARCHAR(80)    NOT NULL DEFAULT 'Main',
    cash_balance NUMERIC(20,4)  NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT portfolios_trader_fk FOREIGN KEY (trader_id) REFERENCES traders (trader_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT portfolios_cash_non_negative CHECK (cash_balance >= 0),
    CONSTRAINT portfolios_name_not_blank    CHECK (length(btrim(name)) > 0)
);
CREATE INDEX idx_portfolios_trader_id ON portfolios (trader_id);

CREATE TABLE orders (
    order_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    portfolio_id    BIGINT         NOT NULL,
    stock_id        BIGINT         NOT NULL,
    side            VARCHAR(4)     NOT NULL,
    order_type      VARCHAR(8)     NOT NULL DEFAULT 'MARKET',
    quantity        NUMERIC(18,4)  NOT NULL,
    limit_price     NUMERIC(18,6),
    status          VARCHAR(20)    NOT NULL DEFAULT 'PENDING',
    filled_quantity NUMERIC(18,4)  NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT orders_portfolio_fk FOREIGN KEY (portfolio_id) REFERENCES portfolios (portfolio_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT orders_stock_fk FOREIGN KEY (stock_id) REFERENCES stocks (stock_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT orders_side_valid   CHECK (side IN ('BUY','SELL')),
    CONSTRAINT orders_type_valid   CHECK (order_type IN ('MARKET','LIMIT')),
    CONSTRAINT orders_status_valid CHECK (status IN ('PENDING','PARTIALLY_FILLED','FILLED','CANCELLED','REJECTED')),
    CONSTRAINT orders_quantity_positive      CHECK (quantity > 0),
    CONSTRAINT orders_limit_price_positive   CHECK (limit_price IS NULL OR limit_price > 0),
    CONSTRAINT orders_limit_price_present    CHECK (order_type <> 'LIMIT'  OR limit_price IS NOT NULL),
    CONSTRAINT orders_market_has_no_limit    CHECK (order_type <> 'MARKET' OR limit_price IS NULL),
    CONSTRAINT orders_filled_within_quantity CHECK (filled_quantity >= 0 AND filled_quantity <= quantity),
    CONSTRAINT orders_status_matches_fills CHECK (
           (status = 'PENDING'          AND filled_quantity = 0)
        OR (status = 'PARTIALLY_FILLED' AND filled_quantity > 0 AND filled_quantity < quantity)
        OR (status = 'FILLED'           AND filled_quantity = quantity)
        OR (status = 'CANCELLED'        AND filled_quantity < quantity)
        OR (status = 'REJECTED'         AND filled_quantity = 0)
    )
);
CREATE INDEX idx_orders_portfolio_created ON orders (portfolio_id, created_at DESC);
CREATE INDEX idx_orders_stock_id          ON orders (stock_id);
CREATE INDEX idx_orders_open              ON orders (portfolio_id)
    WHERE status IN ('PENDING','PARTIALLY_FILLED');

CREATE TABLE trades (
    trade_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id          BIGINT         NOT NULL,
    fill_seq          SMALLINT       NOT NULL,
    execution_price   NUMERIC(18,6)  NOT NULL,
    executed_quantity NUMERIC(18,4)  NOT NULL,
    commission        NUMERIC(12,4)  NOT NULL DEFAULT 0,
    realized_pnl      NUMERIC(20,4),
    executed_at       TIMESTAMPTZ    NOT NULL,
    created_at        TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT trades_order_fk FOREIGN KEY (order_id) REFERENCES orders (order_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT trades_order_fill_key      UNIQUE (order_id, fill_seq),
    CONSTRAINT trades_fill_seq_positive   CHECK (fill_seq > 0),
    CONSTRAINT trades_price_positive      CHECK (execution_price > 0),
    CONSTRAINT trades_quantity_positive   CHECK (executed_quantity > 0),
    CONSTRAINT trades_commission_non_negative CHECK (commission >= 0)
);
CREATE INDEX idx_trades_executed_at   ON trades (executed_at);
CREATE INDEX idx_trades_created_at_id ON trades (created_at, trade_id);

CREATE TABLE price_history (
    price_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    stock_id   BIGINT        NOT NULL,
    trade_date DATE          NOT NULL,
    open       NUMERIC(18,6) NOT NULL,
    high       NUMERIC(18,6) NOT NULL,
    low        NUMERIC(18,6) NOT NULL,
    close      NUMERIC(18,6) NOT NULL,
    volume     BIGINT        NOT NULL,
    created_at TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT price_history_stock_fk FOREIGN KEY (stock_id) REFERENCES stocks (stock_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT price_history_stock_date_key UNIQUE (stock_id, trade_date),
    CONSTRAINT price_history_prices_positive CHECK (open > 0 AND high > 0 AND low > 0 AND close > 0),
    CONSTRAINT price_history_ohlc_ordered CHECK (
        high >= low AND high >= least(open, close) AND low <= least(open, close)
        AND low <= greatest(open, close) AND high >= greatest(open, close)
    ),
    CONSTRAINT price_history_volume_non_negative CHECK (volume >= 0)
);
CREATE INDEX idx_price_history_trade_date ON price_history (trade_date DESC);

CREATE TABLE positions (
    portfolio_id BIGINT        NOT NULL,
    stock_id     BIGINT        NOT NULL,
    quantity     NUMERIC(18,4) NOT NULL DEFAULT 0,
    avg_cost     NUMERIC(18,6) NOT NULL DEFAULT 0,
    updated_at   TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT positions_pk PRIMARY KEY (portfolio_id, stock_id),
    CONSTRAINT positions_portfolio_fk FOREIGN KEY (portfolio_id) REFERENCES portfolios (portfolio_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT positions_stock_fk FOREIGN KEY (stock_id) REFERENCES stocks (stock_id)
        ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT positions_quantity_non_negative CHECK (quantity >= 0),
    CONSTRAINT positions_avg_cost_non_negative CHECK (avg_cost >= 0),
    CONSTRAINT positions_flat_zero_cost CHECK (
        (quantity = 0 AND avg_cost = 0) OR (quantity > 0 AND avg_cost > 0)
    )
);
CREATE INDEX idx_positions_stock_id ON positions (stock_id);

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER traders_set_updated_at    BEFORE UPDATE ON traders    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER stocks_set_updated_at     BEFORE UPDATE ON stocks     FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER portfolios_set_updated_at BEFORE UPDATE ON portfolios FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER orders_set_updated_at     BEFORE UPDATE ON orders     FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER positions_set_updated_at  BEFORE UPDATE ON positions  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
