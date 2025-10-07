"""
Database Utilities
Helper functions for database operations
"""

import os
from typing import Dict, List, Optional
from datetime import datetime, date
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from loguru import logger
import pandas as pd


class Database:
    """Database connection and operations"""
    
    def __init__(self):
        """Initialize database connection"""
        self.engine = None
        self.Session = None
        self._connect()
    
    def _connect(self):
        """Establish database connection"""
        try:
            db_host = os.getenv('DB_HOST', 'localhost')
            db_port = os.getenv('DB_PORT', '5432')
            db_name = os.getenv('DB_NAME', 'trading_bot')
            db_user = os.getenv('DB_USER', 'postgres')
            db_password = os.getenv('DB_PASSWORD', '')
            
            connection_string = f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
            
            self.engine = create_engine(
                connection_string,
                pool_size=10,
                max_overflow=20,
                pool_recycle=3600,
                echo=False
            )
            
            self.Session = sessionmaker(bind=self.engine)
            
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            
            logger.info("Database connected successfully")
            
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            raise
    
    def save_trade(self, trade: Dict) -> bool:
        """Save a trade to the database"""
        try:
            with self.engine.connect() as conn:
                sql = text("""
                    INSERT INTO trades (
                        trade_id, symbol, side, entry_price, exit_price,
                        quantity, stop_loss, take_profit, entry_time,
                        exit_time, pnl, pnl_percent, commission, slippage,
                        strategy_name, timeframe, status, notes
                    ) VALUES (
                        :trade_id, :symbol, :side, :entry_price, :exit_price,
                        :quantity, :stop_loss, :take_profit, :entry_time,
                        :exit_time, :pnl, :pnl_percent, :commission, :slippage,
                        :strategy_name, :timeframe, :status, :notes
                    )
                """)
                
                conn.execute(sql, **trade)
                conn.commit()
                
            logger.debug(f"Trade saved: {trade['trade_id']}")
            return True
            
        except Exception as e:
            logger.error(f"Error saving trade: {e}")
            return False
    
    def get_open_trades(self) -> List[Dict]:
        """Get all open trades"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT * FROM trades 
                    WHERE status = 'OPEN'
                    ORDER BY entry_time DESC
                """))
                
                trades = [dict(row._mapping) for row in result]
                return trades
                
        except Exception as e:
            logger.error(f"Error getting open trades: {e}")
            return []
    
    def get_daily_stats(self, target_date: date = None) -> Optional[Dict]:
        """Get daily statistics"""
        if target_date is None:
            target_date = date.today()
        
        try:
            with self.engine.connect() as conn:
                result = conn.execute(
                    text("SELECT * FROM daily_stats WHERE date = :date"),
                    {'date': target_date}
                )
                
                row = result.fetchone()
                if row:
                    return dict(row._mapping)
                return None
                
        except Exception as e:
            logger.error(f"Error getting daily stats: {e}")
            return None
    
    def close(self):
        """Close database connection"""
        if self.engine:
            self.engine.dispose()
            logger.info("Database connection closed")