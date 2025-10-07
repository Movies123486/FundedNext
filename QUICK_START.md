# Trading Bot Architecture - $25K Funded Account

## System Overview
```
┌─────────────────────────────────────────────────────────────┐
│                     TRADING BOT SYSTEM                       │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐ │
│  │   Market     │───▶│   Strategy   │───▶│    Risk      │ │
│  │   Data       │    │   Engine     │    │  Management  │ │
│  │   Layer      │    │              │    │    Layer     │ │
│  └──────────────┘    └──────────────┘    └──────────────┘ │
│         │                    │                    │         │
│         └────────────────────┴────────────────────┘         │
│                              │                               │
│                    ┌──────────────────┐                     │
│                    │  Order Execution │                     │
│                    │     Manager      │                     │
│                    └──────────────────┘                     │
│                              │                               │
│         ┌────────────────────┴────────────────────┐         │
│         │                                          │         │
│  ┌──────────────┐                         ┌──────────────┐ │
│  │   Broker     │                         │  Monitoring  │ │
│  │     API      │                         │  & Logging   │ │
│  └──────────────┘                         └──────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## 1. Core Components

### 1.1 Market Data Layer
**Purpose:** Real-time and historical data acquisition

**Components:**
- **WebSocket Handler:** Real-time price feeds
- **REST API Client:** Historical data, account info
- **Data Normalizer:** Standardize data formats
- **Cache Manager:** Redis/In-memory cache for recent data
- **Data Validator:** Ensure data quality and integrity

**Data Sources:**
- Live price feeds (bid/ask, last, volume)
- Order book data (Level 2)
- Economic calendar events
- Market sentiment indicators

### 1.2 Strategy Engine
**Purpose:** Signal generation and trade logic

**Core Modules:**
```
Strategy Engine
├── Technical Analysis Module
│   ├── Indicators (SMA, EMA, RSI, MACD, BB)
│   ├── Pattern Recognition
│   └── Custom Indicators
│
├── Signal Generator
│   ├── Entry Signals
│   ├── Exit Signals
│   └── Signal Confirmation
│
├── Multi-Timeframe Analyzer
│   ├── Higher Timeframe Trend
│   ├── Lower Timeframe Entry
│   └── Timeframe Confluence
│
└── Backtesting Module
    ├── Historical Simulation
    ├── Performance Metrics
    └── Strategy Optimization
```

### 1.3 Risk Management Layer
**Purpose:** Protect capital and ensure funded account rules compliance

**Critical Features:**
```python
# Risk Parameters for $25K Account
ACCOUNT_SIZE = 25000
MAX_DAILY_LOSS = 1250          # 5% daily drawdown limit
MAX_TOTAL_DRAWDOWN = 2500      # 10% total drawdown limit
MAX_POSITION_SIZE = 1250       # 5% per trade max
MAX_OPEN_POSITIONS = 3         # Concurrent trades
PROFIT_TARGET = 2500           # 10% profit target
```

**Risk Checks (Pre-Trade):**
1. Daily loss limit not exceeded
2. Total drawdown within limits
3. Position size calculation based on stop loss
4. Maximum position count not exceeded
5. Account balance verification
6. Available margin check

**Dynamic Position Sizing:**
```
Position Size = (Account Risk per Trade) / (Entry Price - Stop Loss)
Risk per Trade = Account Size × Risk Percentage (1-2%)
```

### 1.4 Order Execution Manager
**Purpose:** Execute trades and manage orders

**Components:**
- **Order Router:** Send orders to broker API
- **Order Tracker:** Monitor order status
- **Partial Fill Handler:** Manage incomplete fills
- **Slippage Manager:** Monitor and adjust for slippage
- **Order Book:** Internal order state management

**Order Types:**
- Market Orders
- Limit Orders
- Stop Loss Orders
- Take Profit Orders
- Trailing Stops
- OCO (One-Cancels-Other)

### 1.5 Position Manager
**Purpose:** Track and manage open positions

**Features:**
- Real-time P&L calculation
- Breakeven stop adjustment
- Trailing stop management
- Scale-in/scale-out logic
- Position hedging (if allowed)
- Correlation checks between positions

## 2. Risk Management Rules (Funded Account)

### 2.1 Daily Rules
```javascript
DailyRiskManager {
  startOfDayBalance: 25000,
  currentBalance: 25000,
  dailyPnL: 0,
  maxDailyLoss: -1250,
  
  canTrade() {
    return this.dailyPnL > this.maxDailyLoss &&
           this.openPositions < MAX_POSITIONS;
  },
  
  shouldStopTrading() {
    if (this.dailyPnL <= this.maxDailyLoss) {
      this.closeAllPositions();
      this.disableTrading();
      return true;
    }
    return false;
  }
}
```

### 2.2 Position Sizing Algorithm
```
Step 1: Calculate risk amount
  Risk Amount = Account Size × Risk % (typically 1-2%)
  Example: $25,000 × 1% = $250

Step 2: Determine position size
  Position Size = Risk Amount / (Entry - Stop Loss)
  Example: $250 / ($50 - $49) = 250 shares

Step 3: Validate against limits
  - Max position value: $1,250 (5% of account)
  - Ensure leverage within limits
  - Check margin requirements
```

### 2.3 Drawdown Protection
```
Tier 1: -2% daily loss → Reduce position size by 50%
Tier 2: -3% daily loss → Stop opening new positions
Tier 3: -5% daily loss → Close all positions, stop trading
```

## 3. System Architecture

### 3.1 Technology Stack
```
Backend:
├── Language: Python 3.11+
├── Framework: FastAPI / Flask
├── Task Queue: Celery + Redis
├── Database: PostgreSQL (trades, logs)
├── Time-Series DB: TimescaleDB / InfluxDB (market data)
└── Cache: Redis

WebSocket Manager:
└── Libraries: websockets, asyncio

Trading Libraries:
├── TA-Lib (Technical Analysis)
├── Pandas (Data manipulation)
├── NumPy (Calculations)
└── Backtrader / VectorBT (Backtesting)

Broker Integration:
├── CCXT (Crypto)
├── Alpaca API (Stocks)
├── Interactive Brokers TWS API
└── MetaTrader 5 API (Forex)
```

### 3.2 Database Schema
```sql
-- Trades Table
CREATE TABLE trades (
    id SERIAL PRIMARY KEY,
    trade_id VARCHAR(50) UNIQUE,
    symbol VARCHAR(20),
    side VARCHAR(4), -- BUY/SELL
    entry_price DECIMAL(18,8),
    exit_price DECIMAL(18,8),
    quantity DECIMAL(18,8),
    stop_loss DECIMAL(18,8),
    take_profit DECIMAL(18,8),
    entry_time TIMESTAMP,
    exit_time TIMESTAMP,
    pnl DECIMAL(18,2),
    pnl_percent DECIMAL(8,4),
    strategy_name VARCHAR(50),
    status VARCHAR(20)
);

-- Daily Stats Table
CREATE TABLE daily_stats (
    date DATE PRIMARY KEY,
    starting_balance DECIMAL(18,2),
    ending_balance DECIMAL(18,2),
    daily_pnl DECIMAL(18,2),
    trades_count INT,
    winning_trades INT,
    losing_trades INT,
    max_drawdown DECIMAL(8,4)
);

-- Risk Events Table
CREATE TABLE risk_events (
    id SERIAL PRIMARY KEY,
    event_type VARCHAR(50),
    description TEXT,
    severity VARCHAR(20),
    timestamp TIMESTAMP,
    action_taken TEXT
);
```

## 4. Monitoring & Alerting

### 4.1 Real-Time Monitoring Dashboard
- Account balance and equity curve
- Open positions with live P&L
- Daily P&L vs. limit
- Win rate and profit factor
- System health status
- Order execution latency
- API rate limits usage

### 4.2 Alert System
```
Critical Alerts (Immediate Action):
- Daily loss approaching limit (80%)
- Order execution failure
- API connection lost
- Abnormal slippage detected
- System error/crash

Warning Alerts:
- Consecutive losing trades (3+)
- High correlation between positions
- Low available margin
- Unusual market volatility

Info Alerts:
- Trade executed
- Position closed
- Daily target reached
- Weekly performance summary
```

### 4.3 Alert Channels
- Email notifications
- SMS for critical alerts
- Telegram bot for real-time updates
- Discord webhook integration
- Mobile push notifications

## 5. Execution Flow

### 5.1 Trading Loop
```
1. Market Data Update
   └─▶ New candle/tick received

2. Strategy Evaluation
   └─▶ Calculate indicators
   └─▶ Check entry conditions
   └─▶ Generate signals

3. Risk Check
   └─▶ Verify daily loss limit
   └─▶ Check position limits
   └─▶ Calculate position size
   └─▶ Validate trade

4. Order Execution
   └─▶ Place order via broker API
   └─▶ Monitor order status
   └─▶ Confirm execution

5. Position Management
   └─▶ Update position tracker
   └─▶ Set stop loss / take profit
   └─▶ Monitor P&L
   └─▶ Adjust stops if needed

6. Exit Management
   └─▶ Check exit conditions
   └─▶ Execute exit
   └─▶ Log trade results
   └─▶ Update statistics
```

## 6. Configuration Management

### 6.1 Config File Structure
```yaml
# config.yaml
account:
  size: 25000
  broker: "alpaca"
  account_type: "funded"
  
risk:
  max_daily_loss_percent: 5
  max_total_drawdown_percent: 10
  max_position_size_percent: 5
  max_risk_per_trade_percent: 1
  max_open_positions: 3
  
strategy:
  name: "momentum_breakout"
  timeframe: "15m"
  indicators:
    - name: "ema"
      period: 20
    - name: "rsi"
      period: 14
  
execution:
  order_type: "limit"
  slippage_tolerance: 0.1
  retry_attempts: 3
  
monitoring:
  enable_alerts: true
  alert_email: "trader@example.com"
  alert_sms: "+1234567890"
  telegram_bot_token: "YOUR_TOKEN"
```

## 7. Safety Features

### 7.1 Circuit Breakers
```python
class CircuitBreaker:
    def __init__(self):
        self.consecutive_losses = 0
        self.max_consecutive_losses = 3
        self.circuit_open = False
    
    def check_trade_result(self, pnl):
        if pnl < 0:
            self.consecutive_losses += 1
            if self.consecutive_losses >= self.max_consecutive_losses:
                self.circuit_open = True
                self.pause_trading(minutes=60)
        else:
            self.consecutive_losses = 0
```

### 7.2 Kill Switch
- Manual emergency stop via dashboard
- Automatic kill switch on critical errors
- Immediate position closure option
- API credential invalidation capability

## 8. Testing & Validation

### 8.1 Pre-Deployment Testing
1. **Unit Tests:** Each component independently
2. **Integration Tests:** Component interactions
3. **Backtesting:** Historical performance validation
4. **Paper Trading:** Live market without real money
5. **Small Capital Test:** $1K test before full deployment

### 8.2 Performance Metrics
- Win Rate
- Profit Factor
- Sharpe Ratio
- Maximum Drawdown
- Average Win/Loss Ratio
- Expectancy
- Recovery Factor

## 9. Deployment Checklist

- [ ] Broker API credentials configured
- [ ] Risk parameters set correctly
- [ ] Database initialized
- [ ] Monitoring dashboard operational
- [ ] Alert system tested
- [ ] Backtesting completed
- [ ] Paper trading verified (2+ weeks)
- [ ] Kill switch tested
- [ ] Backup systems in place
- [ ] Logging configured
- [ ] Performance tracking active
- [ ] Documentation complete

## 10. Maintenance & Updates

### Daily:
- Review trade logs
- Check system health
- Verify risk compliance
- Monitor performance metrics

### Weekly:
- Analyze strategy performance
- Review alert history
- Check for system updates
- Optimize parameters if needed

### Monthly:
- Comprehensive performance review
- Strategy refinement
- System audit
- Backup verification

---

**Note:** This architecture is designed for a funded trading account with strict risk parameters. Always test thoroughly in paper trading before going live. Adjust risk parameters based on your funded account provider's specific rules.