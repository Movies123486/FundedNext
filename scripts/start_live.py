#!/usr/bin/env python3
"""
🚀 START LIVE TRADING
This starts the bot in REAL trading mode
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import os
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Verify live trading mode
paper_trading = os.getenv('PAPER_TRADING', 'true').lower()

print("=" * 70)
print("🚀 ELITE ML TRADING BOT - LIVE MODE")
print("=" * 70)
print()

if paper_trading == 'true':
    print("⚠️  WARNING: PAPER_TRADING is still set to 'true'")
    print("   Set PAPER_TRADING=false in .env file for live trading")
    print()
    response = input("Continue anyway in paper trading mode? (y/n): ")
    if response.lower() != 'y':
        sys.exit(0)
else:
    print("💰 LIVE TRADING MODE ENABLED")
    print("⚠️  REAL MONEY WILL BE USED")
    print()
    response = input("Are you sure you want to start live trading? (yes/no): ")
    if response.lower() != 'yes':
        print("Aborted.")
        sys.exit(0)

print()
print("Starting bot...")
print()

# Import and start bot
from src.core.bot import TradingBot

if __name__ == "__main__":
    bot = TradingBot()
    
    if bot.connect():
        # Send startup notification
        if bot.telegram.enabled:
            bot.telegram.send_message(
                "🚀 **BOT STARTED**\n\n"
                "Elite ML Trading Bot is now monitoring markets.\n"
                "Live trading mode: ACTIVE ✅"
            )
        
        bot.start()
    else:
        print("❌ Failed to start - connection error")
        sys.exit(1)