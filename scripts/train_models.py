#!/usr/bin/env python3
"""
Train ML Models Script
Downloads historical data and trains all ML models
"""

import os
from dotenv import load_dotenv
import sys
from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from loguru import logger
from src.connectors.mt5_connector import MT5Connector
from src.ml.model_trainer import ModelTrainer

# Configure logger
logger.remove()
logger.add(sys.stdout, level="INFO")


def download_training_data(connector: MT5Connector, 
                          symbols: list, 
                          timeframe: str = 'H1',
                          days: int = 365) -> pd.DataFrame:
    """
    Download historical data for training
    
    Args:
        connector: MT5 connector
        symbols: List of symbols to download
        timeframe: Timeframe
        days: Number of days of history
    
    Returns:
        Combined DataFrame
    """
    logger.info(f"Downloading {days} days of {timeframe} data for {len(symbols)} symbols...")
    
    all_data = []
    
    for symbol in symbols:
        logger.info(f"Downloading {symbol}...")
        
        # Calculate number of bars
        if timeframe == 'M15':
            bars = days * 24 * 4  # 4 bars per hour
        elif timeframe == 'H1':
            bars = days * 24
        elif timeframe == 'H4':
            bars = days * 6
        else:
            bars = days
        
        # Get data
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
    
    # Combine all data
    combined_df = pd.concat(all_data, ignore_index=True)
    logger.success(f"Total data: {len(combined_df)} bars from {len(all_data)} symbols")
    
    return combined_df


def main():
    """Main training script"""
    logger.info("=" * 70)
    logger.info("ML MODEL TRAINING SCRIPT")
    logger.info("=" * 70)
    
    # Configuration
    symbols = [
        'EURUSDm', 'GBPUSDm', 'USDJPYm', 'AUDUSDm',  # Forex
        'XAUUSDm', 'XAGUSDm',  # Metals
        # Add more symbols as needed
    ]
    
    timeframe = 'H1'  # Hourly data
    training_days = 365  # 1 year of data
    
    # Connect to MT5
    logger.info("\nStep 1: Connecting to MT5...")
    
    try:
        mt5_login = int(os.getenv('MT5_LOGIN'))
        mt5_password = os.getenv('MT5_PASSWORD')
        mt5_server = os.getenv('MT5_SERVER')
        mt5_path = os.getenv('MT5_PATH')
    except (TypeError, ValueError) as e:
        logger.error(f"Missing or invalid MT5 credentials in .env file: {e}")
        logger.error("Please ensure MT5_LOGIN, MT5_PASSWORD, and MT5_SERVER are set")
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
    
    # Download training data
    logger.info(f"\nStep 2: Downloading {training_days} days of training data...")
    
    training_data = download_training_data(
        connector=connector,
        symbols=symbols,
        timeframe=timeframe,
        days=training_days
    )
    
    if training_data is None or len(training_data) < 1000:
        logger.error("Insufficient training data")
        connector.disconnect()
        return
    
    # Save raw data
    data_dir = Path('data')
    data_dir.mkdir(exist_ok=True)
    training_data.to_csv(data_dir / 'training_data.csv', index=False)
    logger.info(f"Training data saved to {data_dir / 'training_data.csv'}")
    
    # Train models
    logger.info("\nStep 3: Training ML models...")
    logger.info("This may take 10-30 minutes depending on data size...")
    
    trainer = ModelTrainer(lookback_period=60, n_features=20)
    
    try:
        models = trainer.train_all_models(training_data, save_path='models/')
        
        logger.success("\n" + "=" * 70)
        logger.success("MODEL TRAINING COMPLETED SUCCESSFULLY!")
        logger.success("=" * 70)
        
        # Display summary
        logger.info("\nTrained Models:")
        for model_name in models:
            logger.info(f"  ✓ {model_name.upper()}")
        
        logger.info("\nModels saved to: models/")
        logger.info("  - rf_model.pkl (Random Forest)")
        logger.info("  - xgb_model.pkl (XGBoost)")
        logger.info("  - scaler.pkl (Feature Scaler)")
        
        logger.info("\nNext Steps:")
        logger.info("1. Update config/settings.yaml to use hybrid_momentum_ml")
        logger.info("2. Set min_ml_confidence threshold (recommended: 60-70)")
        logger.info("3. Restart the bot to use ML predictions")
        
        logger.info("\nExample config change:")
        logger.info("  strategy:")
        logger.info("    active_strategies:")
        logger.info("      - name: hybrid_momentum_ml")
        logger.info("    min_ml_confidence: 60.0")
        
    except Exception as e:
        logger.error(f"Training failed: {e}")
        import traceback
        traceback.print_exc()
    
    # Cleanup
    connector.disconnect()
    logger.info("\nDone!")


if __name__ == "__main__":
    main()