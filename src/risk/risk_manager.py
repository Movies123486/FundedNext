"""
Risk Manager
Critical component for funded account compliance
"""

from typing import Dict, List, Optional
from datetime import datetime, date
from loguru import logger
import pandas as pd


class RiskManager:
    """Manages all risk parameters and validates trades"""
    
    def __init__(self, config: Dict):
        """Initialize risk manager"""
        self.account_size = config.get('account_size', 25000)
        self.max_daily_loss = config.get('max_daily_loss_amount', 1250)
        self.max_daily_loss_percent = config.get('max_daily_loss_percent', 5.0)
        self.max_total_drawdown = config.get('max_total_drawdown_amount', 2500)
        self.max_total_drawdown_percent = config.get('max_total_drawdown_percent', 10.0)
        self.max_position_size_percent = config.get('max_position_size_percent', 5.0)
        self.max_risk_per_trade_percent = config.get('max_risk_per_trade_percent', 1.0)
        self.max_open_positions = config.get('max_open_positions', 3)
        self.min_risk_reward_ratio = config.get('min_risk_reward_ratio', 1.5)
        
        self.enable_circuit_breaker = config.get('enable_circuit_breaker', True)
        self.max_consecutive_losses = config.get('max_consecutive_losses', 3)
        
        self.starting_balance = self.account_size
        self.current_balance = self.account_size
        self.daily_pnl = 0.0
        self.total_pnl = 0.0
        self.today = date.today()
        self.consecutive_losses = 0
        self.circuit_breaker_active = False
        self.trading_enabled = True
        
        self.daily_trades = []
        self.trade_history = []
        
        logger.info(f"Risk Manager initialized - Account: ${self.account_size:,.2f}")
        logger.info(f"Max Daily Loss: ${self.max_daily_loss:,.2f} ({self.max_daily_loss_percent}%)")
        logger.info(f"Max Total Drawdown: ${self.max_total_drawdown:,.2f} ({self.max_total_drawdown_percent}%)")
    
    def update_account_info(self, balance: float, equity: float, profit: float):
        """Update account information"""
        current_date = date.today()
        if current_date != self.today:
            self._reset_daily_tracking()
            self.today = current_date
        
        prev_balance = self.current_balance
        self.current_balance = balance
        
        balance_change = balance - prev_balance
        self.daily_pnl += balance_change
        self.total_pnl = balance - self.starting_balance
        
        logger.debug(f"Account updated - Balance: ${balance:,.2f}, Daily P&L: ${self.daily_pnl:,.2f}")
    
    def can_trade(self) -> Dict:
        """Check if trading is allowed"""
        if not self.trading_enabled:
            return {'allowed': False, 'reason': 'Trading manually disabled'}
        
        if self.daily_pnl <= -self.max_daily_loss:
            return {
                'allowed': False,
                'reason': f'Daily loss limit reached: ${abs(self.daily_pnl):,.2f} / ${self.max_daily_loss:,.2f}',
                'severity': 'CRITICAL'
            }
        
        if self.daily_pnl <= -(self.max_daily_loss * 0.8):
            logger.warning(f"⚠️ WARNING: Daily loss at {abs(self.daily_pnl/self.max_daily_loss)*100:.1f}% of limit")
        
        drawdown = self.starting_balance - self.current_balance
        if drawdown >= self.max_total_drawdown:
            return {
                'allowed': False,
                'reason': f'Total drawdown limit reached: ${drawdown:,.2f} / ${self.max_total_drawdown:,.2f}',
                'severity': 'CRITICAL'
            }
        
        if self.circuit_breaker_active:
            return {
                'allowed': False,
                'reason': f'Circuit breaker active: {self.consecutive_losses} consecutive losses',
                'severity': 'WARNING'
            }
        
        return {'allowed': True, 'reason': None}
    
    def validate_trade(self, symbol: str, side: str, entry_price: float,
                      stop_loss: float, take_profit: float, open_positions: int = 0) -> Dict:
        """Validate if a trade meets all risk criteria"""
        can_trade = self.can_trade()
        if not can_trade['allowed']:
            return {
                'valid': False,
                'reason': can_trade['reason'],
                'severity': can_trade.get('severity', 'ERROR')
            }
        
        if open_positions >= self.max_open_positions:
            return {
                'valid': False,
                'reason': f'Maximum open positions ({self.max_open_positions}) reached'
            }
        
        if not stop_loss or stop_loss == 0:
            return {'valid': False, 'reason': 'Stop loss is required'}
        
        if side == 'BUY' and stop_loss >= entry_price:
            return {'valid': False, 'reason': 'Stop loss must be below entry for BUY orders'}
        
        if side == 'SELL' and stop_loss <= entry_price:
            return {'valid': False, 'reason': 'Stop loss must be above entry for SELL orders'}
        
        if take_profit:
            if side == 'BUY':
                risk = entry_price - stop_loss
                reward = take_profit - entry_price
            else:
                risk = stop_loss - entry_price
                reward = entry_price - take_profit
            
            rr_ratio = reward / risk if risk > 0 else 0
            
            if rr_ratio < self.min_risk_reward_ratio:
                return {
                    'valid': False,
                    'reason': f'Risk-reward ratio {rr_ratio:.2f} below minimum {self.min_risk_reward_ratio}'
                }
        
        return {'valid': True, 'reason': 'Trade validated successfully'}
    
    def calculate_position_size(self, symbol: str, entry_price: float,
                               stop_loss: float, symbol_info: Dict = None) -> float:
        """Calculate position size based on risk parameters"""
        risk_amount = self.current_balance * (self.max_risk_per_trade_percent / 100)
        risk_points = abs(entry_price - stop_loss)
        
        if risk_points == 0:
            logger.error("Stop loss equals entry price")
            return 0.0
        
        if symbol_info:
            point = symbol_info.get('point', 0.0001)
            tick_value = symbol_info.get('trade_tick_value', 1.0)
            contract_size = symbol_info.get('trade_contract_size', 100000)
            
            risk_in_points = risk_points / point
            position_size = risk_amount / (risk_in_points * tick_value)
        else:
            position_size = risk_amount / risk_points
        
        max_position_value = self.current_balance * (self.max_position_size_percent / 100)
        max_lots = max_position_value / (entry_price * 100000)
        
        position_size = min(position_size, max_lots)
        
        logger.info(f"Position size calculated: {position_size:.2f} lots (Risk: ${risk_amount:.2f})")
        
        return round(position_size, 2)
    
    def record_trade(self, trade: Dict):
        """Record a closed trade"""
        pnl = trade.get('pnl', 0)
        
        self.daily_pnl += pnl
        self.total_pnl += pnl
        
        if pnl < 0:
            self.consecutive_losses += 1
            logger.warning(f"Loss recorded - Consecutive losses: {self.consecutive_losses}")
            
            if self.enable_circuit_breaker and self.consecutive_losses >= self.max_consecutive_losses:
                self._activate_circuit_breaker()
        else:
            if self.consecutive_losses > 0:
                logger.info(f"Win recorded - Resetting consecutive losses from {self.consecutive_losses}")
            self.consecutive_losses = 0
            
            if self.circuit_breaker_active:
                self._deactivate_circuit_breaker()
        
        trade['timestamp'] = datetime.now()
        trade['daily_pnl_after'] = self.daily_pnl
        self.daily_trades.append(trade)
        self.trade_history.append(trade)
        
        self._check_daily_limits()
        
        logger.info(f"Trade recorded - P&L: ${pnl:,.2f}, Daily P&L: ${self.daily_pnl:,.2f}")
    
    def get_risk_status(self) -> Dict:
        """Get current risk status and metrics"""
        daily_loss_used = abs(self.daily_pnl / self.max_daily_loss * 100) if self.daily_pnl < 0 else 0
        total_drawdown = self.starting_balance - self.current_balance
        drawdown_used = abs(total_drawdown / self.max_total_drawdown * 100) if total_drawdown > 0 else 0
        
        return {
            'trading_enabled': self.trading_enabled,
            'circuit_breaker_active': self.circuit_breaker_active,
            'consecutive_losses': self.consecutive_losses,
            'current_balance': self.current_balance,
            'starting_balance': self.starting_balance,
            'daily_pnl': self.daily_pnl,
            'daily_loss_limit': self.max_daily_loss,
            'daily_loss_used_percent': daily_loss_used,
            'total_pnl': self.total_pnl,
            'total_drawdown': total_drawdown,
            'max_drawdown': self.max_total_drawdown,
            'drawdown_used_percent': drawdown_used,
            'daily_trades_count': len(self.daily_trades),
            'can_trade': self.can_trade()
        }
    
    def _reset_daily_tracking(self):
        """Reset daily tracking at start of new day"""
        logger.info(f"New trading day - Resetting daily metrics. Yesterday's P&L: ${self.daily_pnl:,.2f}")
        
        self.daily_pnl = 0.0
        self.daily_trades = []
        
        if self.circuit_breaker_active:
            self._deactivate_circuit_breaker()
    
    def _check_daily_limits(self):
        """Check if daily limits have been reached"""
        if self.daily_pnl <= -self.max_daily_loss:
            logger.critical(f"🚨 DAILY LOSS LIMIT REACHED: ${abs(self.daily_pnl):,.2f}")
            self.disable_trading("Daily loss limit reached")
    
    def _activate_circuit_breaker(self):
        """Activate circuit breaker after consecutive losses"""
        self.circuit_breaker_active = True
        logger.critical(f"🔴 CIRCUIT BREAKER ACTIVATED - {self.consecutive_losses} consecutive losses")
        logger.info("Trading paused for cooldown period")
    
    def _deactivate_circuit_breaker(self):
        """Deactivate circuit breaker"""
        if self.circuit_breaker_active:
            self.circuit_breaker_active = False
            self.consecutive_losses = 0
            logger.info("✅ Circuit breaker deactivated - Trading resumed")
    
    def disable_trading(self, reason: str = None):
        """Disable trading (emergency stop)"""
        self.trading_enabled = False
        logger.critical(f"🛑 TRADING DISABLED{': ' + reason if reason else ''}")
    
    def enable_trading(self):
        """Re-enable trading"""
        self.trading_enabled = True
        logger.info("✅ Trading enabled")
    
    def get_daily_summary(self) -> Dict:
        """Get summary of today's trading"""
        if not self.daily_trades:
            return {
                'trades_count': 0,
                'winners': 0,
                'losers': 0,
                'total_pnl': 0.0
            }
        
        winners = [t for t in self.daily_trades if t.get('pnl', 0) > 0]
        losers = [t for t in self.daily_trades if t.get('pnl', 0) < 0]
        
        return {
            'date': self.today,
            'trades_count': len(self.daily_trades),
            'winners': len(winners),
            'losers': len(losers),
            'win_rate': len(winners) / len(self.daily_trades) * 100 if self.daily_trades else 0,
            'total_pnl': self.daily_pnl,
            'avg_win': sum(t['pnl'] for t in winners) / len(winners) if winners else 0,
            'avg_loss': sum(t['pnl'] for t in losers) / len(losers) if losers else 0,
            'largest_win': max((t['pnl'] for t in winners), default=0),
            'largest_loss': min((t['pnl'] for t in losers), default=0)
        }