"""
MT5 Connector - MetaTrader 5 API Integration
Handles all communication with MT5 platform
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from loguru import logger
import time


class MT5Connector:
    """MetaTrader 5 API Connector"""
    
    def __init__(self, login: int, password: str, server: str, path: str = None):
        """Initialize MT5 connection"""
        self.login = login
        self.password = password
        self.server = server
        self.path = path
        self.connected = False
        self.account_info = None
        
    def connect(self) -> bool:
        """Establish connection to MT5"""
        try:
            if self.path:
                if not mt5.initialize(path=self.path):
                    logger.error(f"MT5 initialize failed: {mt5.last_error()}")
                    return False
            else:
                if not mt5.initialize():
                    logger.error(f"MT5 initialize failed: {mt5.last_error()}")
                    return False
            
            authorized = mt5.login(
                login=self.login,
                password=self.password,
                server=self.server
            )
            
            if not authorized:
                logger.error(f"MT5 login failed: {mt5.last_error()}")
                mt5.shutdown()
                return False
            
            self.connected = True
            self.account_info = self.get_account_info()
            
            logger.info(f"Connected to MT5 - Account: {self.login}, Server: {self.server}")
            logger.info(f"Balance: ${self.account_info['balance']:.2f}, Equity: ${self.account_info['equity']:.2f}")
            
            return True
            
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    def disconnect(self):
        """Close MT5 connection"""
        if self.connected:
            mt5.shutdown()
            self.connected = False
            logger.info("Disconnected from MT5")


    
    def is_connected(self) -> bool:
        """Check if connected to MT5"""
        return self.connected and mt5.terminal_info() is not None
    
    def get_account_info(self) -> Dict:
        """Get account information"""
        if not self.is_connected():
            return None
        
        account = mt5.account_info()
        if account is None:
            logger.error(f"Failed to get account info: {mt5.last_error()}")
            return None
        
        return {
            'login': account.login,
            'balance': account.balance,
            'equity': account.equity,
            'profit': account.profit,
            'margin': account.margin,
            'margin_free': account.margin_free,
            'margin_level': account.margin_level if account.margin > 0 else 0,
            'currency': account.currency,
            'leverage': account.leverage,
            'server': account.server,
            'company': account.company
        }
    
    def get_symbol_info(self, symbol: str) -> Dict:
        """Get symbol information"""
        if not self.is_connected():
            return None
        
        info = mt5.symbol_info(symbol)
        if info is None:
            logger.warning(f"Symbol {symbol} not found")
            return None
        
        return {
            'symbol': info.name,
            'description': info.description,
            'point': info.point,
            'digits': info.digits,
            'spread': info.spread,
            'trade_contract_size': info.trade_contract_size,
            'trade_tick_value': info.trade_tick_value,
            'trade_tick_size': info.trade_tick_size,
            'volume_min': info.volume_min,
            'volume_max': info.volume_max,
            'volume_step': info.volume_step,
            'currency_base': info.currency_base,
            'currency_profit': info.currency_profit,
            'currency_margin': info.currency_margin,
            'bid': info.bid,
            'ask': info.ask,
            'last': info.last,
            'trade_mode': info.trade_mode
        }
    
    def get_bars(self, symbol: str, timeframe: str, count: int = 500) -> pd.DataFrame:
        """Get historical price bars"""
        if not self.is_connected():
            return None
        
        timeframe_map = {
            'M1': mt5.TIMEFRAME_M1,
            'M5': mt5.TIMEFRAME_M5,
            'M15': mt5.TIMEFRAME_M15,
            'M30': mt5.TIMEFRAME_M30,
            'H1': mt5.TIMEFRAME_H1,
            'H4': mt5.TIMEFRAME_H4,
            'D1': mt5.TIMEFRAME_D1,
            'W1': mt5.TIMEFRAME_W1,
            'MN1': mt5.TIMEFRAME_MN1
        }
        
        tf = timeframe_map.get(timeframe)
        if tf is None:
            logger.error(f"Invalid timeframe: {timeframe}")
            return None
        
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        
        if rates is None or len(rates) == 0:
            logger.warning(f"No data for {symbol} {timeframe}")
            return None
        
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        df.columns = ['open', 'high', 'low', 'close', 'tick_volume', 'spread', 'real_volume']
        
        return df
    
    def place_order(self, symbol: str, order_type: str, volume: float,
                   price: float = None, sl: float = None, tp: float = None,
                   deviation: int = 10, magic: int = 234000,
                   comment: str = "Trading Bot") -> Dict:
        """Place a trading order"""
        if not self.is_connected():
            return {'success': False, 'error': 'Not connected'}
        
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            return {'success': False, 'error': f'Symbol {symbol} not found'}
        
        if not symbol_info.visible:
            if not mt5.symbol_select(symbol, True):
                return {'success': False, 'error': f'Failed to select {symbol}'}
        
        if order_type.upper() == 'BUY':
            trade_type = mt5.ORDER_TYPE_BUY
            price = price if price else mt5.symbol_info_tick(symbol).ask
        elif order_type.upper() == 'SELL':
            trade_type = mt5.ORDER_TYPE_SELL
            price = price if price else mt5.symbol_info_tick(symbol).bid
        else:
            return {'success': False, 'error': 'Invalid order type'}
        
        volume = self._round_volume(symbol, volume)
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": trade_type,
            "price": price,
            "deviation": deviation,
            "magic": magic,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        if sl:
            request["sl"] = sl
        if tp:
            request["tp"] = tp
        
        result = mt5.order_send(request)
        
        if result is None:
            return {'success': False, 'error': 'Order send failed'}
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return {
                'success': False,
                'error': f'Order failed: {result.comment}',
                'retcode': result.retcode
            }
        
        logger.info(f"Order placed: {order_type} {volume} {symbol} @ {result.price}")
        
        return {
            'success': True,
            'ticket': result.order,
            'volume': result.volume,
            'price': result.price,
            'symbol': symbol,
            'type': order_type,
            'comment': result.comment
        }
    
    def close_position(self, ticket: int) -> Dict:
        """Close a position by ticket"""
        if not self.is_connected():
            return {'success': False, 'error': 'Not connected'}
        
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return {'success': False, 'error': 'Position not found'}
        
        position = position[0]
        
        if position.type == mt5.ORDER_TYPE_BUY:
            close_type = mt5.ORDER_TYPE_SELL
            price = mt5.symbol_info_tick(position.symbol).bid
        else:
            close_type = mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(position.symbol).ask
        
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": position.volume,
            "type": close_type,
            "position": ticket,
            "price": price,
            "deviation": 10,
            "magic": position.magic,
            "comment": "Close by bot",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        result = mt5.order_send(request)
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return {
                'success': False,
                'error': f'Close failed: {result.comment}',
                'retcode': result.retcode
            }
        
        logger.info(f"Position closed: Ticket {ticket}, Profit: {position.profit}")
        
        return {
            'success': True,
            'ticket': ticket,
            'profit': position.profit,
            'close_price': result.price
        }
    
    def modify_position(self, ticket: int, sl: float = None, tp: float = None) -> Dict:
        """Modify position SL/TP"""
        if not self.is_connected():
            return {'success': False, 'error': 'Not connected'}
        
        position = mt5.positions_get(ticket=ticket)
        if not position:
            return {'success': False, 'error': 'Position not found'}
        
        position = position[0]
        
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": position.symbol,
            "position": ticket,
        }
        
        if sl is not None:
            request["sl"] = sl
        if tp is not None:
            request["tp"] = tp
        
        result = mt5.order_send(request)
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return {'success': False, 'error': f'Modify failed: {result.comment}'}
        
        logger.info(f"Position modified: Ticket {ticket}, SL: {sl}, TP: {tp}")
        
        return {'success': True, 'ticket': ticket}
    
    def get_positions(self, symbol: str = None) -> List[Dict]:
        """Get open positions"""
        if not self.is_connected():
            return []
        
        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()
        
        if positions is None or len(positions) == 0:
            return []
        
        return [{
            'ticket': pos.ticket,
            'symbol': pos.symbol,
            'type': 'BUY' if pos.type == mt5.ORDER_TYPE_BUY else 'SELL',
            'volume': pos.volume,
            'open_price': pos.price_open,
            'current_price': pos.price_current,
            'sl': pos.sl,
            'tp': pos.tp,
            'profit': pos.profit,
            'swap': pos.swap,
            'commission': pos.commission,
            'magic': pos.magic,
            'comment': pos.comment,
            'time': datetime.fromtimestamp(pos.time)
        } for pos in positions]
    
    def _round_volume(self, symbol: str, volume: float) -> float:
        """Round volume to symbol's volume step"""
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            return volume
        
        volume_step = symbol_info.volume_step
        volume = round(volume / volume_step) * volume_step
        volume = max(symbol_info.volume_min, min(volume, symbol_info.volume_max))
        
        return round(volume, 2)
    
    def calculate_lot_size(self, symbol: str, risk_amount: float,
                          entry_price: float, stop_loss: float) -> float:
        """Calculate lot size based on risk"""
        symbol_info = self.get_symbol_info(symbol)
        if not symbol_info:
            return 0.0
        
        point = symbol_info['point']
        risk_points = abs(entry_price - stop_loss) / point
        tick_value = symbol_info['trade_tick_value']
        contract_size = symbol_info['trade_contract_size']
        
        lot_size = risk_amount / (risk_points * tick_value * contract_size)
        
        return self._round_volume(symbol, lot_size)