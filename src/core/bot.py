# src/core/bot.py

"""
Trading Bot Core - Updated for Hybrid Strategy
Main orchestrator with ML integration
"""

import time
from datetime import datetime, timedelta
from typing import Dict, List
from loguru import logger
import yaml
import os
from pathlib import Path
import signal
import sys

from ..connectors.mt5_connector import MT5Connector
from ..risk.risk_manager import RiskManager
from ..execution.order_manager import OrderManager
from ..strategies.elite_hybrid_strategy import EliteHybridStrategy
from ..utils.telegram_notifier import TelegramNotifier


class TradingBot:
    """Main trading bot orchestrator with ML support"""
    
    def __init__(self, config_path: str = "config/settings_elite.yaml"):
        """Initialize trading bot"""
        logger.info("=" * 60)
        logger.info("MT5 TRADING BOT - HYBRID ML SYSTEM")
        logger.info("=" * 60)
        
        self.config = self._load_config(config_path)
        self.telegram = TelegramNotifier()
        
        self.connector = None
        self.risk_manager = None
        self.order_manager = None
        self.strategy = None
        
        self.running = False
        self.symbols = []
        self.market_data = {}
        self.last_update = {}
        
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
        logger.info("Bot initialized successfully")
    
    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file"""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            logger.info(f"Configuration loaded from {config_path}")
            return config
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            sys.exit(1)
    
    def connect(self) -> bool:
        """Connect to MT5 and initialize all components"""
        try:
            # ✅ Read from YAML config instead of environment variables
            mt5_config = self.config.get('mt5', {})
            mt5_login = int(mt5_config.get('login'))
            mt5_password = mt5_config.get('password')
            mt5_server = mt5_config.get('server')
            mt5_path = mt5_config.get('path')
            
            logger.info("Connecting to MT5...")
            self.connector = MT5Connector(
                login=mt5_login,
                password=mt5_password,
                server=mt5_server,
                path=mt5_path if mt5_path else None
            )
            
            if not self.connector.connect():
                logger.error("Failed to connect to MT5")
                return False
            
            account_info = self.connector.get_account_info()
            account_size = account_info['balance']
            
            logger.info("Initializing Risk Manager...")
            risk_config = self.config['risk'].copy()
            risk_config['account_size'] = account_size
            self.risk_manager = RiskManager(risk_config)
            
            self.risk_manager.update_account_info(
                balance=account_info['balance'],
                equity=account_info['equity'],
                profit=account_info['profit']
            )
            
            logger.info("Initializing Order Manager...")
            self.order_manager = OrderManager(
                connector=self.connector,
                risk_manager=self.risk_manager,
                config=self.config['execution']
            )
            
            logger.info("Initializing Hybrid Strategy (Rule-Based + ML)...")
            strategy_config = self.config['strategy'].get('active_strategies', [{}])[0]
            min_ml_confidence = self.config['strategy'].get('min_ml_confidence', 60.0)
            
            self.strategy = EliteHybridStrategy(
                config=strategy_config,
                min_ml_confidence=min_ml_confidence
            )
            
            ml_stats = self.strategy.get_ml_statistics()
            if ml_stats['ml_enabled']:
                logger.success("✅ ML models loaded successfully")
                logger.info(f"   Min ML Confidence: {ml_stats['min_confidence']}%")
                logger.info(f"   Models: LSTM={ml_stats['models_loaded']['lstm']}, " +
                           f"RF={ml_stats['models_loaded']['random_forest']}, " +
                           f"XGB={ml_stats['models_loaded']['xgboost']}")
            else:
                logger.warning("⚠️ ML models not available - using rule-based only")
                logger.info("   Run 'python scripts/train_models.py' to train ML models")
            
            self._load_symbols()
            
            logger.success("✅ All components initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False
    
    def _load_symbols(self):
        """Load and validate trading symbols"""
        symbol_config = self.config.get('symbols', {})
        
        all_symbols = []
        for symbol_type in ['forex', 'indices', 'commodities', 'crypto']:
            symbols = symbol_config.get(symbol_type, [])
            all_symbols.extend(symbols)
        
        valid_symbols = []
        for symbol in all_symbols:
            info = self.connector.get_symbol_info(symbol)
            if info:
                valid_symbols.append(symbol)
                logger.info(f"✓ Symbol validated: {symbol}")
            else:
                logger.warning(f"✗ Symbol not available: {symbol}")
        
        self.symbols = valid_symbols
        logger.info(f"Trading {len(self.symbols)} symbols: {', '.join(self.symbols)}")
    
    def start(self):
        """Start the trading bot"""
        if not self.connector or not self.connector.is_connected():
            logger.error("Not connected to MT5. Call connect() first.")
            return
        
        logger.info("=" * 60)
        logger.info("HYBRID TRADING BOT STARTED")
        logger.info("=" * 60)
        
        self.running = True
        
        paper_trading = os.getenv('PAPER_TRADING', 'true').lower() == 'true'
        if paper_trading:
            logger.warning("⚠️ PAPER TRADING MODE - No real orders")
        
        try:
            self._main_loop()
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            self.stop()
        except Exception as e:
            logger.critical(f"Critical error: {e}")
            self.stop()
    
    def _main_loop(self):
        """Main trading loop"""
        update_interval = self.config['data']['update_interval_seconds']
        
        while self.running:
            try:
                loop_start = time.time()
                
                self._update_account()
                
                can_trade = self.risk_manager.can_trade()
                if not can_trade['allowed']:
                    logger.warning(f"Trading not allowed: {can_trade['reason']}")
                    time.sleep(update_interval)
                    continue
                
                self._update_market_data()
                self.order_manager.update_positions(self.market_data)
                self.order_manager.check_position_exits(self.market_data)
                self._scan_for_signals()
                self._log_status()
                
                loop_duration = time.time() - loop_start
                sleep_time = max(0, update_interval - loop_duration)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                
            except Exception as e:
                logger.error(f"Error in main loop: {e}")
                time.sleep(update_interval)
    
    def _update_account(self):
        """Update account information"""
        account_info = self.connector.get_account_info()
        if account_info:
            self.risk_manager.update_account_info(
                balance=account_info['balance'],
                equity=account_info['equity'],
                profit=account_info['profit']
            )
    
    def _update_market_data(self):
        """Update market data for all symbols"""
        timeframe = self.config['data']['timeframes']['primary']
        lookback = self.config['data']['lookback_periods']
        
        for symbol in self.symbols:
            try:
                df = self.connector.get_bars(symbol, timeframe, lookback)
                
                if df is not None and len(df) > 0:
                    self.market_data[symbol] = df
                    self.last_update[symbol] = datetime.now()
                    logger.debug(f"Updated {symbol}: {len(df)} bars")
                else:
                    logger.warning(f"No data returned for {symbol} on {timeframe}")
                    
            except Exception as e:
                logger.error(f"Error updating data for {symbol}: {e}")
                import traceback
                logger.debug(traceback.format_exc())
    
    def _scan_for_signals(self):
        """Scan symbols for trading signals using hybrid strategy"""
        open_positions_count = len(self.order_manager.open_positions)
        max_positions = self.risk_manager.max_open_positions
        
        if open_positions_count >= max_positions:
            return
        
        logger.debug(f"Scanning {len(self.symbols)} symbols, market_data has {len(self.market_data)} keys")
        
        for symbol in self.symbols:
            # Check if key exists
            if symbol not in self.market_data:
                logger.warning(f"Symbol {symbol} not in market_data keys: {list(self.market_data.keys())}")
                continue
                
            # Get the dataframe
            df = self.market_data[symbol]
            
            # Debug: Check what we got
            logger.debug(f"{symbol}: df type={type(df)}, is None={df is None}")
            
            if df is None:
                logger.warning(f"DataFrame is None for {symbol}")
                continue
                
            logger.debug(f"{symbol}: df length={len(df)}, columns={list(df.columns) if hasattr(df, 'columns') else 'N/A'}")
            
            if len(df) == 0:
                logger.warning(f"Empty DataFrame for {symbol}")
                continue
            
            # Check if already has position
            if any(p['symbol'] == symbol for p in self.order_manager.open_positions.values()):
                continue
            
            try:
                logger.debug(f"Calling strategy.analyze() for {symbol} with df shape: {df.shape}")
                signal = self.strategy.analyze(df, symbol)
                
                if signal['signal'] in ['BUY', 'SELL']:
                    ml_conf = signal.get('ml_confidence', 'N/A')
                    logger.info(f"📊 Hybrid Signal: {signal['signal']} {symbol} " +
                               (f"(ML: {ml_conf}%)" if isinstance(ml_conf, (int, float)) else ""))
                    
                    paper_trading = os.getenv('PAPER_TRADING', 'true').lower() == 'true'
                    
                    if not paper_trading:
                        result = self.order_manager.execute_trade(signal)
                        
                        if result['success']:
                            logger.success(f"✅ Trade executed")
                        else:
                            logger.error(f"❌ Failed: {result.get('reason')}")
                    else:
                        logger.info(f"📝 PAPER: {signal['signal']} {symbol} @ {signal['entry_price']}")
                
            except Exception as e:
                logger.error(f"Error scanning {symbol}: {e}")
                import traceback
                logger.debug(traceback.format_exc())
    
    def _log_status(self):
        """Log current status"""
        if not hasattr(self, '_last_status_log'):
            self._last_status_log = datetime.now()
        
        if (datetime.now() - self._last_status_log).seconds < 60:
            return
        
        self._last_status_log = datetime.now()
        
        risk_status = self.risk_manager.get_risk_status()
        position_summary = self.order_manager.get_position_summary()
        ml_stats = self.strategy.get_ml_statistics()
        
        logger.info("=" * 60)
        logger.info(f"STATUS - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Balance: ${risk_status['current_balance']:,.2f} | " +
                   f"Equity: ${risk_status['current_balance'] + position_summary['total_profit']:,.2f}")
        logger.info(f"Daily P&L: ${risk_status['daily_pnl']:,.2f} | " +
                   f"Open: {position_summary['count']}")
        logger.info(f"ML: {'Enabled' if ml_stats['ml_enabled'] else 'Disabled'} | " +
                   f"Threshold: {ml_stats.get('min_confidence', 'N/A')}%")
        logger.info("=" * 60)
    
    def stop(self):
        """Stop the bot"""
        logger.info("=" * 60)
        logger.info("STOPPING HYBRID TRADING BOT")
        logger.info("=" * 60)
        
        self.running = False
        
        if self.config.get('safety', {}).get('close_positions_on_shutdown', False):
            logger.warning("Closing all positions...")
            self.order_manager.close_all_positions("Bot shutdown")
        
        self._print_summary()
        
        if self.connector:
            self.connector.disconnect()
        
        logger.info("Bot stopped successfully")
    
    def _print_summary(self):
        """Print session summary"""
        logger.info("=" * 60)
        logger.info("SESSION SUMMARY")
        logger.info("=" * 60)
        
        risk_status = self.risk_manager.get_risk_status()
        logger.info(f"Final Balance: ${risk_status['current_balance']:,.2f}")
        logger.info(f"Daily P&L: ${risk_status['daily_pnl']:,.2f}")
        
        daily_summary = self.risk_manager.get_daily_summary()
        logger.info(f"Trades: {daily_summary['trades_count']}")
        logger.info(f"W/L: {daily_summary['winners']}/{daily_summary['losers']}")
        
        logger.info("=" * 60)
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        logger.warning(f"Signal {signum} received")
        self.stop()
        sys.exit(0)


def run_bot(config_path: str = "config/settings_elite.yaml"):
    """Run the trading bot"""
    bot = TradingBot(config_path)
    
    if bot.connect():
        bot.start()
    else:
        logger.error("Failed to start - connection error")
        sys.exit(1)
