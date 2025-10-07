"""
Telegram Notification System
"""
import os
import requests
from loguru import logger
from typing import Dict, Optional

class TelegramNotifier:
    """Send trading notifications via Telegram"""
    
    def __init__(self):
        self.bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
        self.chat_id = os.getenv('TELEGRAM_CHAT_ID')
        self.enabled = bool(self.bot_token and self.chat_id)
        
        if self.enabled:
            logger.info("✅ Telegram notifications enabled")
        else:
            logger.warning("⚠️  Telegram notifications disabled (credentials missing)")
    
    def send_message(self, message: str, parse_mode: str = 'Markdown') -> bool:
        """Send a message to Telegram"""
        if not self.enabled:
            return False
        
        try:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': parse_mode
            }
            
            response = requests.post(url, json=payload, timeout=10)
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Telegram error: {e}")
            return False
    
    def notify_signal(self, signal: Dict) -> bool:
        """Notify about a new trading signal"""
        symbol = signal.get('symbol', 'Unknown')
        signal_type = signal.get('signal', 'UNKNOWN')
        entry = signal.get('entry_price', 0)
        sl = signal.get('stop_loss', 0)
        tp = signal.get('take_profit', 0)
        ml_conf = signal.get('ml_confidence', 'N/A')
        rr = signal.get('risk_reward', 0)
        
        message = f"""
🚨 **NEW SIGNAL DETECTED**

**{signal_type} {symbol}**

📊 **ML Confidence:** {ml_conf}%
💰 **Entry:** {entry:.5f}
🛑 **Stop Loss:** {sl:.5f}
🎯 **Take Profit:** {tp:.5f}
📈 **Risk:Reward:** {rr:.2f}

⏰ Time: {signal.get('timestamp', 'Now')}
"""
        return self.send_message(message)
    
    def notify_trade_open(self, trade: Dict) -> bool:
        """Notify about opened trade"""
        message = f"""
✅ **TRADE OPENED**

**{trade.get('type')} {trade.get('symbol')}**

🎫 Ticket: #{trade.get('ticket')}
💰 Entry: {trade.get('entry_price', 0):.5f}
📊 Volume: {trade.get('volume', 0)} lots
🛑 SL: {trade.get('sl', 0):.5f}
🎯 TP: {trade.get('tp', 0):.5f}
"""
        return self.send_message(message)
    
    def notify_trade_close(self, trade: Dict) -> bool:
        """Notify about closed trade"""
        profit = trade.get('profit', 0)
        emoji = "💰" if profit > 0 else "📉"
        
        message = f"""
{emoji} **TRADE CLOSED**

**{trade.get('type')} {trade.get('symbol')}**

🎫 Ticket: #{trade.get('ticket')}
💵 P&L: ${profit:.2f}
📊 Exit: {trade.get('close_price', 0):.5f}
⏱️ Duration: {trade.get('duration', 'N/A')}
"""
        return self.send_message(message)
    
    def notify_daily_summary(self, summary: Dict) -> bool:
        """Send daily trading summary"""
        message = f"""
📊 **DAILY SUMMARY**

💰 Balance: ${summary.get('balance', 0):,.2f}
📈 Daily P&L: ${summary.get('daily_pnl', 0):.2f}
📊 Trades: {summary.get('total_trades', 0)}
✅ Winners: {summary.get('winners', 0)}
❌ Losers: {summary.get('losers', 0)}
📈 Win Rate: {summary.get('win_rate', 0):.1f}%

🤖 ML Signals: {summary.get('ml_signals', 0)}
"""
        return self.send_message(message)
    
    def notify_risk_alert(self, alert: str) -> bool:
        """Send risk management alert"""
        message = f"""
⚠️ **RISK ALERT**

{alert}

🛑 Trading may be paused for safety.
"""
        return self.send_message(message)