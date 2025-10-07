#!/usr/bin/env python3
"""
🚀 LIVE TRADING BOT - No Training!
This script starts the bot in real trading mode (PAPER_TRADING=false)
"""
import os
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Ensure models exist before starting
models_dir = Path("models")
required_models = [
    "rf_model.pkl",
    "xgb_model.pkl",
    "scaler.pkl"
]

print("✅ Checking for required models...")
missing_models = []
for model_file in required_models:
    if not (models_dir / model_file).exists():
        missing_models.append(model_file)

if missing_models:
    print(f"❌ Missing models: {missing_models}")
    print("💡 Run `python scripts/train_models.py` first.")
    exit(1)

print("✅ All models found. Starting live trading bot...")

# Set environment variables
os.environ["PAPER_TRADING"] = "false"

# Import and run the bot
from src.core.bot import TradingBot

if __name__ == "__main__":
    bot = TradingBot()
    bot.connect()  # Connect first
    bot.start()    # Start trading loop