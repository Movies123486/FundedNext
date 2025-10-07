"""
Momentum Breakout Strategy
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional
from loguru import logger
from .indicators import Indicators


class MomentumBreakoutStrategy:
    """Momentum Breakout Trading Strategy"""
    
    def __init__(self, config: Dict = None):
        """Initialize strategy"""
        self.name = "momentum_breakout"
        
        self.params = {
            'ema_fast': 9,
            'ema_slow': 21,
            'rsi_period': 14,
            'rsi_overbought': 70,
            'rsi_oversold': 30,
            'atr_period': 14,
            'atr_multiplier_sl': 2.0,
            'atr_multiplier_tp': 4.0,
            'volume_ma_period': 20,
            'volume_threshold': 1.2,
            'min_atr_value': 0.0001,
            'trend_sma_period': 20
        }
        
        if config:
            self.params.update(config)
        
        self.last_signal = None
        self.in_position = False
        
    def analyze(self, df: pd.DataFrame, symbol: str = None) -> Dict:
        """Analyze market data and generate signals"""
        if df is None or len(df) < 100:
            return {'signal': 'NONE', 'reason': 'Insufficient data'}
        
        df = self._calculate_indicators(df)
        
        latest = df.iloc[-1]
        previous = df.iloc[-2]
        
        ema_fast = latest['ema_fast']
        ema_slow = latest['ema_slow']
        ema_fast_prev = previous['ema_fast']
        ema_slow_prev = previous['ema_slow']
        
        rsi = latest['rsi']
        atr = latest['atr']
        close = latest['close']
        sma_trend = latest['sma_trend']
        
        volume = latest['tick_volume']
        volume_ma = latest['volume_ma']
        
        if pd.isna(ema_fast) or pd.isna(ema_slow) or pd.isna(rsi) or pd.isna(atr):
            return {'signal': 'NONE', 'reason': 'Invalid indicator values'}
        
        if atr < self.params['min_atr_value']:
            return {'signal': 'NONE', 'reason': 'ATR too small'}
        
        volume_confirmed = volume > (volume_ma * self.params['volume_threshold'])
        
        signal = {
            'signal': 'NONE',
            'symbol': symbol,
            'price': close,
            'timestamp': latest.name if hasattr(latest, 'name') else None,
            'indicators': {
                'ema_fast': ema_fast,
                'ema_slow': ema_slow,
                'rsi': rsi,
                'atr': atr,
                'volume_ratio': volume / volume_ma if volume_ma > 0 else 1.0
            }
        }
        
        # BUY Signal
        buy_crossover = (ema_fast_prev <= ema_slow_prev) and (ema_fast > ema_slow)
        buy_momentum = rsi > 50 and rsi < self.params['rsi_overbought']
        buy_trend = close > sma_trend
        
        if buy_crossover and buy_momentum and buy_trend and volume_confirmed:
            stop_loss = close - (atr * self.params['atr_multiplier_sl'])
            take_profit = close + (atr * self.params['atr_multiplier_tp'])
            risk_reward = (take_profit - close) / (close - stop_loss)
            
            signal.update({
                'signal': 'BUY',
                'entry_price': close,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'risk_reward': risk_reward,
                'reason': 'EMA crossover + RSI bullish + Volume spike',
                'confidence': self._calculate_confidence(df, 'BUY')
            })
            
            logger.info(f"[{symbol}] BUY Signal - Price: {close:.5f}, SL: {stop_loss:.5f}, TP: {take_profit:.5f}")
        
        # SELL Signal
        sell_crossover = (ema_fast_prev >= ema_slow_prev) and (ema_fast < ema_slow)
        sell_momentum = rsi < 50 and rsi > self.params['rsi_oversold']
        sell_trend = close < sma_trend
        
        if sell_crossover and sell_momentum and sell_trend and volume_confirmed:
            stop_loss = close + (atr * self.params['atr_multiplier_sl'])
            take_profit = close - (atr * self.params['atr_multiplier_tp'])
            risk_reward = (close - take_profit) / (stop_loss - close)
            
            signal.update({
                'signal': 'SELL',
                'entry_price': close,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'risk_reward': risk_reward,
                'reason': 'EMA crossover + RSI bearish + Volume spike',
                'confidence': self._calculate_confidence(df, 'SELL')
            })
            
            logger.info(f"[{symbol}] SELL Signal - Price: {close:.5f}, SL: {stop_loss:.5f}, TP: {take_profit:.5f}")
        
        self.last_signal = signal
        return signal
    
    def should_exit(self, df: pd.DataFrame, position: Dict) -> Dict:
        """Check if position should be exited"""
        if df is None or len(df) < 10:
            return {'should_exit': False, 'reason': 'Insufficient data'}
        
        latest = df.iloc[-1]
        current_price = latest['close']
        entry_price = position.get('entry_price', position.get('open_price'))
        position_type = position.get('type', position.get('side'))
        
        if position_type == 'BUY':
            pnl = current_price - entry_price
        else:
            pnl = entry_price - current_price
        
        stop_loss = position.get('sl', position.get('stop_loss'))
        if stop_loss:
            if position_type == 'BUY' and current_price <= stop_loss:
                return {'should_exit': True, 'reason': 'Stop loss hit', 'exit_price': current_price}
            elif position_type == 'SELL' and current_price >= stop_loss:
                return {'should_exit': True, 'reason': 'Stop loss hit', 'exit_price': current_price}
        
        take_profit = position.get('tp', position.get('take_profit'))
        if take_profit:
            if position_type == 'BUY' and current_price >= take_profit:
                return {'should_exit': True, 'reason': 'Take profit hit', 'exit_price': current_price}
            elif position_type == 'SELL' and current_price <= take_profit:
                return {'should_exit': True, 'reason': 'Take profit hit', 'exit_price': current_price}
        
        return {'should_exit': False, 'reason': None}
    
    def update_trailing_stop(self, df: pd.DataFrame, position: Dict) -> Optional[float]:
        """Calculate trailing stop loss"""
        if df is None or len(df) < 10:
            return None
        
        df = self._calculate_indicators(df)
        latest = df.iloc[-1]
        
        current_price = latest['close']
        atr = latest['atr']
        entry_price = position.get('entry_price', position.get('open_price'))
        current_sl = position.get('sl', position.get('stop_loss'))
        position_type = position.get('type', position.get('side'))
        
        if position_type == 'BUY':
            profit = current_price - entry_price
            profit_atr = profit / atr
            
            if profit_atr > 1.5:
                new_sl = current_price - (atr * 1.0)
                if new_sl > current_sl:
                    logger.info(f"Trailing stop updated: {current_sl:.5f} -> {new_sl:.5f}")
                    return new_sl
        else:
            profit = entry_price - current_price
            profit_atr = profit / atr
            
            if profit_atr > 1.5:
                new_sl = current_price + (atr * 1.0)
                if new_sl < current_sl:
                    logger.info(f"Trailing stop updated: {current_sl:.5f} -> {new_sl:.5f}")
                    return new_sl
        
        return None
    
    def _calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Calculate all required indicators"""
        df = df.copy()  # Work on a copy to avoid modifying original
        
        df['ema_fast'] = Indicators.ema(df['close'], self.params['ema_fast'])
        df['ema_slow'] = Indicators.ema(df['close'], self.params['ema_slow'])
        df['rsi'] = Indicators.rsi(df['close'], self.params['rsi_period'])
        
        # ✅ FIX: Pass high, low, close separately instead of df
        df['atr'] = Indicators.atr(
            df['high'], 
            df['low'], 
            df['close'], 
            self.params['atr_period']
        )
        
        df['sma_trend'] = Indicators.sma(df['close'], self.params['trend_sma_period'])
        df['volume_ma'] = Indicators.sma(df['tick_volume'], self.params['volume_ma_period'])
        
        return df  # CRITICAL: Must return the DataFrame!
            
        
    
    def _calculate_confidence(self, df: pd.DataFrame, signal_type: str) -> float:
        """Calculate signal confidence based on multiple factors"""
        latest = df.iloc[-1]
        
        confidence = 50.0  # Base confidence
        
        # RSI confirmation
        rsi = latest['rsi']
        if signal_type == 'BUY' and 50 < rsi < 70:
            confidence += 10
        elif signal_type == 'SELL' and 30 < rsi < 50:
            confidence += 10
        
        # Trend confirmation
        close = latest['close']
        sma = latest['sma_trend']
        if signal_type == 'BUY' and close > sma:
            confidence += 10
        elif signal_type == 'SELL' and close < sma:
            confidence += 10
        
        # Volume confirmation
        volume = latest['tick_volume']
        volume_ma = latest['volume_ma']
        if volume > volume_ma * self.params['volume_threshold']:
            confidence += 15
        
        # EMA separation (stronger trend)
        ema_fast = latest['ema_fast']
        ema_slow = latest['ema_slow']
        ema_diff = abs(ema_fast - ema_slow) / ema_slow * 100
        if ema_diff > 0.5:
            confidence += 10
        
        return min(confidence, 95.0)  # Cap at 95%