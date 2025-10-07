-- Trading Bot Database Schema
-- PostgreSQL 16+

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Trades table
CREATE TABLE IF NOT EXISTS trades (
    id SERIAL PRIMARY KEY,
    trade_id VARCHAR(50) UNIQUE NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    side VARCHAR(4) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    entry_price DECIMAL(18, 8) NOT NULL,
    exit_price DECIMAL(18, 8),
    quantity DECIMAL(18, 8) NOT NULL,
    stop_loss DECIMAL(18, 8),
    take_profit DECIMAL(18, 8),
    entry_time TIMESTAMP NOT NULL DEFAULT NOW(),
    exit_time TIMESTAMP,
    pnl DECIMAL(18, 2),
    pnl_percent DECIMAL(8, 4),
    commission DECIMAL(18, 2) DEFAULT 0,
    slippage DECIMAL(8, 4) DEFAULT 0,
    strategy_name VARCHAR(50) NOT NULL,
    timeframe VARCHAR(10),
    status VARCHAR(20) NOT NULL CHECK (status IN ('OPEN', 'CLOSED', 'CANCELLED', 'FAILED')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Orders table
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    order_id VARCHAR(50) UNIQUE NOT NULL,
    trade_id VARCHAR(50) REFERENCES trades(trade_id),
    symbol VARCHAR(20) NOT NULL,
    order_type VARCHAR(20) NOT NULL CHECK (order_type IN ('MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT')),
    side VARCHAR(4) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    quantity DECIMAL(18, 8) NOT NULL,
    price DECIMAL(18, 8),
    filled_quantity DECIMAL(18, 8) DEFAULT 0,
    filled_price DECIMAL(18, 8),
    status VARCHAR(20) NOT NULL CHECK (status IN ('PENDING', 'FILLED', 'PARTIALLY_FILLED', 'CANCELLED', 'REJECTED', 'EXPIRED')),
    mt5_ticket BIGINT,
    placed_at TIMESTAMP DEFAULT NOW(),
    filled_at TIMESTAMP,
    cancelled_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Daily statistics table
CREATE TABLE IF NOT EXISTS daily_stats (
    id SERIAL PRIMARY KEY,
    date DATE UNIQUE NOT NULL,
    starting_balance DECIMAL(18, 2) NOT NULL,
    ending_balance DECIMAL(18, 2) NOT NULL,
    daily_pnl DECIMAL(18, 2) NOT NULL,
    daily_pnl_percent DECIMAL(8, 4) NOT NULL,
    trades_count INT DEFAULT 0,
    winning_trades INT DEFAULT 0,
    losing_trades INT DEFAULT 0,
    breakeven_trades INT DEFAULT 0,
    total_commission DECIMAL(18, 2) DEFAULT 0,
    max_drawdown DECIMAL(8, 4) DEFAULT 0,
    max_profit DECIMAL(18, 2) DEFAULT 0,
    max_loss DECIMAL(18, 2) DEFAULT 0,
    win_rate DECIMAL(5, 2),
    profit_factor DECIMAL(8, 4),
    avg_win DECIMAL(18, 2),
    avg_loss DECIMAL(18, 2),
    largest_win DECIMAL(18, 2),
    largest_loss DECIMAL(18, 2),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Risk events table
CREATE TABLE IF NOT EXISTS risk_events (
    id SERIAL PRIMARY KEY,
    event_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL', 'FATAL')),
    description TEXT NOT NULL,
    action_taken TEXT,
    related_trade_id VARCHAR(50),
    related_symbol VARCHAR(20),
    account_balance DECIMAL(18, 2),
    daily_pnl DECIMAL(18, 2),
    timestamp TIMESTAMP DEFAULT NOW()
);

-- System logs table
CREATE TABLE IF NOT EXISTS system_logs (
    id SERIAL PRIMARY KEY,
    level VARCHAR(20) NOT NULL CHECK (level IN ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    module VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    exception TEXT,
    extra_data JSONB,
    timestamp TIMESTAMP DEFAULT NOW()
);

-- Performance metrics table
CREATE TABLE IF NOT EXISTS performance_metrics (
    id SERIAL PRIMARY KEY,
    metric_date TIMESTAMP NOT NULL,
    equity DECIMAL(18, 2) NOT NULL,
    balance DECIMAL(18, 2) NOT NULL,
    margin_used DECIMAL(18, 2),
    margin_free DECIMAL(18, 2),
    margin_level DECIMAL(8, 2),
    open_positions INT DEFAULT 0,
    total_pnl DECIMAL(18, 2) DEFAULT 0,
    unrealized_pnl DECIMAL(18, 2) DEFAULT 0,
    realized_pnl DECIMAL(18, 2) DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Strategy performance table
CREATE TABLE IF NOT EXISTS strategy_performance (
    id SERIAL PRIMARY KEY,
    strategy_name VARCHAR(50) NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    total_trades INT DEFAULT 0,
    winning_trades INT DEFAULT 0,
    losing_trades INT DEFAULT 0,
    win_rate DECIMAL(5, 2),
    profit_factor DECIMAL(8, 4),
    total_pnl DECIMAL(18, 2) DEFAULT 0,
    avg_win DECIMAL(18, 2),
    avg_loss DECIMAL(18, 2),
    sharpe_ratio DECIMAL(8, 4),
    max_drawdown DECIMAL(8, 4),
    last_updated TIMESTAMP DEFAULT NOW(),
    UNIQUE(strategy_name, symbol, timeframe)
);

-- Create indexes
CREATE INDEX idx_trades_symbol ON trades(symbol);
CREATE INDEX idx_trades_status ON trades(status);
CREATE INDEX idx_trades_strategy ON trades(strategy_name);
CREATE INDEX idx_trades_entry_time ON trades(entry_time);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_symbol ON orders(symbol);
CREATE INDEX idx_daily_stats_date ON daily_stats(date);
CREATE INDEX idx_risk_events_timestamp ON risk_events(timestamp);
CREATE INDEX idx_risk_events_severity ON risk_events(severity);
CREATE INDEX idx_system_logs_timestamp ON system_logs(timestamp);
CREATE INDEX idx_system_logs_level ON system_logs(level);
CREATE INDEX idx_performance_metrics_date ON performance_metrics(metric_date);

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Create triggers
CREATE TRIGGER update_trades_updated_at BEFORE UPDATE ON trades
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_daily_stats_updated_at BEFORE UPDATE ON daily_stats
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Insert initial daily stats
INSERT INTO daily_stats (date, starting_balance, ending_balance, daily_pnl, daily_pnl_percent)
VALUES (CURRENT_DATE, 25000, 25000, 0, 0)
ON CONFLICT (date) DO NOTHING;

-- Create views
CREATE OR REPLACE VIEW v_open_trades AS
SELECT 
    t.*,
    (SELECT SUM(pnl) FROM trades WHERE status = 'OPEN') as total_open_pnl
FROM trades t
WHERE t.status = 'OPEN'
ORDER BY t.entry_time DESC;

CREATE OR REPLACE VIEW v_today_performance AS
SELECT 
    COUNT(*) as trades_today,
    SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) as wins,
    SUM(CASE WHEN pnl < 0 THEN 1 ELSE 0 END) as losses,
    SUM(pnl) as total_pnl,
    AVG(CASE WHEN pnl > 0 THEN pnl END) as avg_win,
    AVG(CASE WHEN pnl < 0 THEN pnl END) as avg_loss
FROM trades
WHERE DATE(entry_time) = CURRENT_DATE;

COMMENT ON DATABASE trading_bot IS 'Trading Bot Database - MT5 Integration';

DO $$
BEGIN
    RAISE NOTICE 'Database schema initialized successfully!';
END $$;