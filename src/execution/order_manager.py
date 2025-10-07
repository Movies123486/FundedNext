"""
Order Manager
Handles order execution, tracking, and position management
"""

from typing import Dict, List, Optional
from datetime import datetime
from loguru import logger
import time
from enum import Enum


class OrderStatus(Enum):
    """Order status enumeration"""
    PENDING = "PENDING"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class OrderManager:
    """Manages order execution and position tracking"""
    
    def __init__(self, connector, risk_manager, config: Dict):
        """Initialize order manager"""
        self.connector = connector
        self.risk_manager = risk_manager
        self.config = config
        
        self.active_orders = {}
        self.open_positions = {}
        self.closed_trades = []
        
        self.slippage_tolerance = config.get('slippage_tolerance', 3)
        self.max_retry_attempts = config.get('max_retry_attempts', 3)
        self.retry_delay = config.get('retry_delay_seconds', 2)
        self.enable_trailing_stop = config.get('enable_trailing_stop', True)
        
        logger.info("Order Manager initialized")
    
    def execute_trade(self, signal: Dict) -> Dict:
        """Execute a trade based on strategy signal"""
        symbol = signal['symbol']
        side = signal['signal']
        entry_price = signal['entry_price']
        stop_loss = signal['stop_loss']
        take_profit = signal['take_profit']
        
        logger.info(f"Executing {side} order for {symbol} @ {entry_price}")
        
        open_positions_count = len(self.open_positions)
        validation = self.risk_manager.validate_trade(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            open_positions=open_positions_count
        )
        
        if not validation['valid']:
            logger.warning(f"Trade validation failed: {validation['reason']}")
            return {'success': False, 'reason': validation['reason']}
        
        symbol_info = self.connector.get_symbol_info(symbol)
        if not symbol_info:
            logger.error(f"Could not get symbol info for {symbol}")
            return {'success': False, 'reason': 'Symbol info unavailable'}
        
        volume = self.risk_manager.calculate_position_size(
            symbol=symbol,
            entry_price=entry_price,
            stop_loss=stop_loss,
            symbol_info=symbol_info
        )
        
        if volume <= 0:
            logger.error("Position size calculation resulted in 0 volume")
            return {'success': False, 'reason': 'Invalid position size'}
        
        logger.info(f"Position size: {volume} lots")
        
        result = self._execute_with_retry(
            symbol=symbol,
            side=side,
            volume=volume,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit
        )
        
        if result['success']:
            self._track_position(result, signal)
            logger.success(f"✅ {side} order executed: {symbol} {volume} lots @ {result['price']}")
        else:
            logger.error(f"❌ Order execution failed: {result.get('error')}")
        
        return result
    
    def _execute_with_retry(self, symbol: str, side: str, volume: float,
                           entry_price: float, stop_loss: float, take_profit: float) -> Dict:
        """Execute order with retry logic"""
        
        for attempt in range(self.max_retry_attempts):
            try:
                result = self.connector.place_order(
                    symbol=symbol,
                    order_type=side,
                    volume=volume,
                    price=entry_price,
                    sl=stop_loss,
                    tp=take_profit,
                    deviation=self.slippage_tolerance,
                    comment=f"Bot-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                )
                
                if result['success']:
                    return result
                
                logger.warning(f"Order attempt {attempt + 1} failed: {result.get('error')}")
                
                if attempt < self.max_retry_attempts - 1:
                    time.sleep(self.retry_delay)
                    
            except Exception as e:
                logger.error(f"Order execution error on attempt {attempt + 1}: {e}")
                
                if attempt < self.max_retry_attempts - 1:
                    time.sleep(self.retry_delay)
        
        return {'success': False, 'error': 'Max retry attempts reached'}
    
    def _track_position(self, order_result: Dict, signal: Dict):
        """Track opened position"""
        ticket = order_result['ticket']
        
        position = {
            'ticket': ticket,
            'symbol': order_result['symbol'],
            'type': order_result['type'],
            'volume': order_result['volume'],
            'entry_price': order_result['price'],
            'stop_loss': signal['stop_loss'],
            'take_profit': signal['take_profit'],
            'entry_time': datetime.now(),
            'strategy': signal.get('strategy', 'unknown'),
            'risk_reward': signal.get('risk_reward', 0),
            'initial_sl': signal['stop_loss'],
            'initial_tp': signal['take_profit']
        }
        
        self.open_positions[ticket] = position
        logger.info(f"Position tracked: Ticket {ticket}")
    
    def update_positions(self, market_data: Dict = None):
        """Update all open positions"""
        if not self.open_positions:
            return
        
        mt5_positions = self.connector.get_positions()
        mt5_tickets = {pos['ticket'] for pos in mt5_positions}
        
        closed_tickets = []
        for ticket in list(self.open_positions.keys()):
            if ticket not in mt5_tickets:
                self._handle_closed_position(ticket)
                closed_tickets.append(ticket)
        
        for ticket in closed_tickets:
            del self.open_positions[ticket]
        
        for ticket, position in self.open_positions.items():
            mt5_pos = next((p for p in mt5_positions if p['ticket'] == ticket), None)
            
            if mt5_pos:
                position['current_price'] = mt5_pos['current_price']
                position['profit'] = mt5_pos['profit']
                
                if self.enable_trailing_stop and market_data:
                    symbol = position['symbol']
                    if symbol in market_data:
                        self._update_trailing_stop(ticket, position, market_data[symbol])
    
    def _update_trailing_stop(self, ticket: int, position: Dict, df):
        """Update trailing stop for a position"""
        try:
            from ..strategies.momentum_breakout import MomentumBreakoutStrategy
            
            strategy = MomentumBreakoutStrategy()
            new_sl = strategy.update_trailing_stop(df, position)
            
            if new_sl and new_sl != position['stop_loss']:
                result = self.connector.modify_position(ticket, sl=new_sl)
                
                if result['success']:
                    position['stop_loss'] = new_sl
                    logger.info(f"Trailing stop updated for ticket {ticket}: {new_sl}")
                    
        except Exception as e:
            logger.error(f"Error updating trailing stop for ticket {ticket}: {e}")
    
    def _handle_closed_position(self, ticket: int):
        """Handle a position that was closed"""
        position = self.open_positions.get(ticket)
        
        if not position:
            return
        
        exit_time = datetime.now()
        entry_price = position['entry_price']
        pnl = position.get('profit', 0)
        
        trade_record = {
            'ticket': ticket,
            'symbol': position['symbol'],
            'type': position['type'],
            'volume': position['volume'],
            'entry_price': entry_price,
            'entry_time': position['entry_time'],
            'exit_time': exit_time,
            'pnl': pnl,
            'strategy': position['strategy']
        }
        
        self.risk_manager.record_trade(trade_record)
        self.closed_trades.append(trade_record)
        
        logger.info(f"Position closed: Ticket {ticket}, P&L: ${pnl:.2f}")
    
    def close_position(self, ticket: int, reason: str = "Manual close") -> Dict:
        """Close a specific position"""
        if ticket not in self.open_positions:
            return {'success': False, 'error': 'Position not found in tracking'}
        
        logger.info(f"Closing position {ticket}: {reason}")
        
        result = self.connector.close_position(ticket)
        
        if result['success']:
            self._handle_closed_position(ticket)
            del self.open_positions[ticket]
            logger.success(f"✅ Position {ticket} closed successfully")
        else:
            logger.error(f"Failed to close position {ticket}: {result.get('error')}")
        
        return result
    
    def close_all_positions(self, reason: str = "Close all"):
        """Close all open positions"""
        logger.warning(f"Closing all positions: {reason}")
        
        tickets = list(self.open_positions.keys())
        
        for ticket in tickets:
            self.close_position(ticket, reason)
        
        logger.info(f"Closed {len(tickets)} positions")
    
    def check_position_exits(self, market_data: Dict):
        """Check if any positions should be exited based on strategy rules"""
        from ..strategies.momentum_breakout import MomentumBreakoutStrategy
        
        strategy = MomentumBreakoutStrategy()
        
        for ticket, position in list(self.open_positions.items()):
            symbol = position['symbol']
            
            if symbol not in market_data:
                continue
            
            df = market_data[symbol]
            exit_decision = strategy.should_exit(df, position)
            
            if exit_decision['should_exit']:
                logger.info(f"Exit signal for {symbol}: {exit_decision['reason']}")
                self.close_position(ticket, exit_decision['reason'])
    
    def get_position_summary(self) -> Dict:
        """Get summary of all open positions"""
        if not self.open_positions:
            return {
                'count': 0,
                'total_volume': 0,
                'total_profit': 0,
                'positions': []
            }
        
        total_profit = sum(pos.get('profit', 0) for pos in self.open_positions.values())
        total_volume = sum(pos['volume'] for pos in self.open_positions.values())
        
        return {
            'count': len(self.open_positions),
            'total_volume': total_volume,
            'total_profit': total_profit,
            'positions': list(self.open_positions.values())
        }
    
    def get_daily_trades(self) -> List[Dict]:
        """Get all trades executed today"""
        today = datetime.now().date()
        
        daily_trades = [
            trade for trade in self.closed_trades
            if trade['exit_time'].date() == today
        ]
        
        return daily_trades
    
    def emergency_close_all(self):
        """Emergency function to close all positions immediately"""
        logger.critical("🚨 EMERGENCY CLOSE ALL POSITIONS")
        
        try:
            positions = self.connector.get_positions()
            
            for position in positions:
                ticket = position['ticket']
                result = self.connector.close_position(ticket)
                
                if result['success']:
                    logger.info(f"Emergency closed: Ticket {ticket}")
                else:
                    logger.error(f"Failed to emergency close: Ticket {ticket}")
            
            self.open_positions.clear()
            
            logger.warning("All positions emergency closed")
            
        except Exception as e:
            logger.critical(f"Error during emergency close: {e}")
    
    def get_performance_metrics(self) -> Dict:
        """Calculate performance metrics for closed trades"""
        if not self.closed_trades:
            return {
                'total_trades': 0,
                'win_rate': 0,
                'profit_factor': 0,
                'total_pnl': 0
            }
        
        winners = [t for t in self.closed_trades if t['pnl'] > 0]
        losers = [t for t in self.closed_trades if t['pnl'] < 0]
        
        total_wins = sum(t['pnl'] for t in winners) if winners else 0
        total_losses = abs(sum(t['pnl'] for t in losers)) if losers else 0
        
        return {
            'total_trades': len(self.closed_trades),
            'winners': len(winners),
            'losers': len(losers),
            'win_rate': len(winners) / len(self.closed_trades) * 100,
            'profit_factor': total_wins / total_losses if total_losses > 0 else 0,
            'total_pnl': sum(t['pnl'] for t in self.closed_trades),
            'avg_win': total_wins / len(winners) if winners else 0,
            'avg_loss': -total_losses / len(losers) if losers else 0,
            'largest_win': max((t['pnl'] for t in winners), default=0),
            'largest_loss': min((t['pnl'] for t in losers), default=0)
        }