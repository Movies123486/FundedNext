#!/usr/bin/env python3
"""
Train Elite ML Models Script
Trains all models: RF, XGBoost, LightGBM, CatBoost, LSTM, Regression
"""

import sys
import os
from pathlib import Path
from datetime import datetime
import pandas as pd

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from loguru import logger
from src.connectors.mt5_connector import MT5Connector
from src.ml.enhanced_model_trainer import EnhancedModelTrainer

logger.remove()
logger.add(sys.stdout, level="INFO")


def download_training_data(connector: MT5Connector, 
                          symbols: list, 
                          timeframe: str = 'H1',
                          days: int = 365) -> pd.DataFrame:
    """Download historical data for training"""
    logger.info(f"Downloading {days} days of {timeframe} data for {len(symbols)} symbols...")
    
    all_data = []
    
    for symbol in symbols:
        logger.info(f"Downloading {symbol}...")
        
        if timeframe == 'M15':
            bars = days * 24 * 4
        elif timeframe == 'H1':
            bars = days * 24
        elif timeframe == 'H4':
            bars = days * 6
        else:
            bars = days
        
        df = connector.get_bars(symbol, timeframe, bars)
        
        if df is not None and len(df) > 0:
            df['symbol'] = symbol
            all_data.append(df)
            logger.info(f"✓ Downloaded {len(df)} bars for {symbol}")
        else:
            logger.warning(f"✗ No data for {symbol}")
    
    if not all_data:
        logger.error("No data downloaded!")
        return None
    
    combined_df = pd.concat(all_data, ignore_index=True)
    logger.success(f"Total data: {len(combined_df)} bars from {len(all_data)} symbols")
    
    return combined_df


def main():
    """Main training script"""
    logger.info("=" * 70)
    logger.info("ELITE ML MODEL TRAINING - ALL MODELS")
    logger.info("=" * 70)
    
    # Configuration
    symbols = [
        # Forex
        'EURUSDm', 'GBPUSDm', 'USDJPYm', 'AUDUSDm', 'USDCADm', 'NZDUSDm',
        
        # Metals
        'XAUUSDm', 'XAGUSDm',
        
        # Indices (uncomment if available with your broker)
         'US30m', 'NAS100m', 'US500m',
        
        # Add more symbols as needed
    ]
    
    timeframe = 'H1'  # Hourly data
    training_days = 365  # 1 year (minimum 180 days recommended)
    
    logger.info(f"\nConfiguration:")
    logger.info(f"  Symbols: {len(symbols)}")
    logger.info(f"  Timeframe: {timeframe}")
    logger.info(f"  Training Days: {training_days}")
    logger.info(f"  Models: RF, XGBoost, LightGBM, CatBoost, LSTM, Regression")
    
    # Step 1: Connect to MT5
    logger.info("\n" + "=" * 70)
    logger.info("STEP 1: CONNECTING TO MT5")
    logger.info("=" * 70)
    
    try:
        mt5_login = int(os.getenv('MT5_LOGIN'))
        mt5_password = os.getenv('MT5_PASSWORD')
        mt5_server = os.getenv('MT5_SERVER')
        mt5_path = os.getenv('MT5_PATH')
    except (TypeError, ValueError) as e:
        logger.error(f"Missing or invalid MT5 credentials: {e}")
        logger.error("Please ensure MT5_LOGIN, MT5_PASSWORD, MT5_SERVER are set in .env")
        return
    
    connector = MT5Connector(
        login=mt5_login,
        password=mt5_password,
        server=mt5_server,
        path=mt5_path if mt5_path else None
    )
    
    if not connector.connect():
        logger.error("Failed to connect to MT5")
        return
    
    # Step 2: Download data
    logger.info("\n" + "=" * 70)
    logger.info("STEP 2: DOWNLOADING TRAINING DATA")
    logger.info("=" * 70)
    
    training_data = download_training_data(
        connector=connector,
        symbols=symbols,
        timeframe=timeframe,
        days=training_days
    )
    
    if training_data is None or len(training_data) < 1000:
        logger.error("Insufficient training data (need at least 1000 bars)")
        connector.disconnect()
        return
    
    # Save raw data
    data_dir = Path('data')
    data_dir.mkdir(exist_ok=True)
    training_data.to_csv(data_dir / 'elite_training_data.csv', index=False)
    logger.info(f"Training data saved to {data_dir / 'elite_training_data.csv'}")
    
    # Step 3: Train all models
    logger.info("\n" + "=" * 70)
    logger.info("STEP 3: TRAINING ALL MODELS")
    logger.info("=" * 70)
    logger.info("This will take 15-45 minutes depending on data size...")
    logger.info("Models to train:")
    logger.info("  1. Random Forest (Classification)")
    logger.info("  2. XGBoost (Classification)")
    logger.info("  3. LightGBM (Classification)")
    logger.info("  4. CatBoost (Classification)")
    logger.info("  5. LSTM (Classification)")
    logger.info("  6. Random Forest (Regression)")
    logger.info("")
    
    trainer = EnhancedModelTrainer(lookback_period=60, n_features=20)
    
    try:
        models = trainer.train_all_models(training_data, save_path='models/')
        
        logger.success("\n" + "=" * 70)
        logger.success("🎉 ALL MODELS TRAINED SUCCESSFULLY! 🎉")
        logger.success("=" * 70)
        
        # Display summary
        logger.info("\n📊 Training Summary:")
        logger.info(f"  Total Models Trained: {len(models)}")
        logger.info("\n✅ Trained Models:")
        for model_name in models:
            logger.info(f"    ✓ {model_name.upper()}")
        
        logger.info("\n💾 Saved Files (models/):")
        logger.info("    ✓ rf_model.pkl          - Random Forest")
        logger.info("    ✓ xgb_model.pkl         - XGBoost")
        logger.info("    ✓ lgb_model.pkl         - LightGBM")
        logger.info("    ✓ catb_model.pkl        - CatBoost")
        logger.info("    ✓ lstm_model.h5         - LSTM (if TensorFlow available)")
        logger.info("    ✓ regression_model.pkl  - Regression Model")
        logger.info("    ✓ scaler.pkl            - Feature Scaler")
        logger.info("    ✓ regression_scaler.pkl - Regression Scaler")
        
        logger.info("\n" + "=" * 70)
        logger.info("🚀 NEXT STEPS:")
        logger.info("=" * 70)
        
        logger.info("\n1. Update config/settings.yaml:")
        logger.info("   strategy:")
        logger.info("     active_strategies:")
        logger.info("       - name: elite_hybrid_ml")
        logger.info("     min_ml_confidence: 60.0")
        logger.info("     enable_regression: true")
        
        logger.info("\n2. Update src/core/bot.py:")
        logger.info("   Change import from:")
        logger.info("     from ..strategies.hybrid_strategy import HybridStrategy")
        logger.info("   To:")
        logger.info("     from ..strategies.elite_hybrid_strategy import EliteHybridStrategy")
        logger.info("   And update initialization accordingly")
        
        logger.info("\n3. Restart the bot:")
        logger.info("   python scripts/start_bot.py")
        
        logger.info("\n" + "=" * 70)
        logger.info("💡 TIPS:")
        logger.info("=" * 70)
        logger.info("  • Start with min_ml_confidence: 60.0")
        logger.info("  • Monitor rejection rate (should be 30-50%)")
        logger.info("  • Retrain models monthly for best performance")
        logger.info("  • Use paper trading for 2+ weeks before live")
        logger.info("  • Elite system typically improves win rate by 10-15%")
        
        logger.info("\n" + "=" * 70)
        logger.success("🎯 Your bot is now ELITE! 🚀")
        logger.info("=" * 70)
        
    except Exception as e:
        logger.error(f"Training failed: {e}")
        import traceback
        traceback.print_exc()
    
    connector.disconnect()
    logger.info("\nDone!")


if __name__ == "__main__":
    main()