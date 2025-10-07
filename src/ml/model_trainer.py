"""
Model Trainer - Train ML models on historical data
"""

import numpy as np
import pandas as pd
from typing import Tuple
from pathlib import Path
from loguru import logger
import joblib

try:
    from tensorflow import keras
    from tensorflow.keras import layers
    TENSORFLOW_AVAILABLE = True
except ImportError:
    TENSORFLOW_AVAILABLE = False

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import xgboost as xgb

import sys
sys.path.append('..')
from src.strategies.indicators import Indicators



class ModelTrainer:
    """Train ML models for signal prediction"""
    
    def __init__(self, lookback_period: int = 60, n_features: int = 20):
        """Initialize model trainer"""
        self.lookback_period = lookback_period
        self.n_features = n_features
        self.scaler = StandardScaler()
        
    def prepare_training_data(self, df: pd.DataFrame, forward_bars: int = 10,
                             profit_threshold: float = 0.002) -> Tuple[pd.DataFrame, pd.Series]:
        """Prepare training data with labels"""
        logger.info("Preparing training data...")
        
        df = Indicators.calculate_all(df)
        
        df['future_return'] = df['close'].pct_change(forward_bars).shift(-forward_bars)
        df['label'] = (df['future_return'] > profit_threshold).astype(int)
        
        df = df.dropna()
        
        feature_cols = [
            'close', 'high', 'low', 'tick_volume',
            'sma_20', 'sma_50', 'ema_9', 'ema_21',
            'rsi', 'macd', 'macd_signal', 'macd_hist',
            'bb_upper', 'bb_middle', 'bb_lower', 'atr',
            'stoch_k', 'stoch_d', 'adx'
        ]
        
        available_features = [col for col in feature_cols if col in df.columns]
        
        X = df[available_features].copy()
        y = df['label'].copy()
        
        logger.info(f"Training data prepared: {len(X)} samples, {len(available_features)} features")
        logger.info(f"Class distribution - Profitable: {y.sum()}, Not profitable: {len(y) - y.sum()}")
        
        return X, y
    
    def train_random_forest(self, X: pd.DataFrame, y: pd.Series) -> RandomForestClassifier:
        """Train Random Forest model"""
        logger.info("Training Random Forest model...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        model = RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            min_samples_split=20,
            min_samples_leaf=10,
            random_state=42,
            n_jobs=-1
        )
        
        model.fit(X_train_scaled, y_train)
        
        y_pred = model.predict(X_test_scaled)
        accuracy = accuracy_score(y_test, y_pred)
        precision = precision_score(y_test, y_pred)
        recall = recall_score(y_test, y_pred)
        f1 = f1_score(y_test, y_pred)
        
        logger.info(f"Random Forest Accuracy: {accuracy:.4f}")
        logger.info(f"Random Forest Precision: {precision:.4f}")
        logger.info(f"Random Forest Recall: {recall:.4f}")
        logger.info(f"Random Forest F1: {f1:.4f}")
        
        return model
    
    def train_xgboost(self, X: pd.DataFrame, y: pd.Series) -> xgb.XGBClassifier:
        """Train XGBoost model"""
        logger.info("Training XGBoost model...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            use_label_encoder=False,
            eval_metric='logloss'
        )
        
        model.fit(X_train_scaled, y_train)
        
        y_pred = model.predict(X_test_scaled)
        accuracy = accuracy_score(y_test, y_pred)
        precision = precision_score(y_test, y_pred)
        recall = recall_score(y_test, y_pred)
        f1 = f1_score(y_test, y_pred)
        
        logger.info(f"XGBoost Accuracy: {accuracy:.4f}")
        logger.info(f"XGBoost Precision: {precision:.4f}")
        logger.info(f"XGBoost Recall: {recall:.4f}")
        logger.info(f"XGBoost F1: {f1:.4f}")
        
        return model
    
    def train_all_models(self, df: pd.DataFrame, save_path: str = "models/") -> dict:
        """Train all models"""
        X, y = self.prepare_training_data(df)
        
        models = {}
        
        try:
            models['rf'] = self.train_random_forest(X, y)
        except Exception as e:
            logger.error(f"Failed to train Random Forest: {e}")
        
        try:
            models['xgb'] = self.train_xgboost(X, y)
        except Exception as e:
            logger.error(f"Failed to train XGBoost: {e}")
        
        save_path = Path(save_path)
        save_path.mkdir(parents=True, exist_ok=True)
        
        if 'rf' in models:
            joblib.dump(models['rf'], save_path / "rf_model.pkl")
            logger.info("Random Forest saved")
        
        if 'xgb' in models:
            joblib.dump(models['xgb'], save_path / "xgb_model.pkl")
            logger.info("XGBoost saved")
        
        joblib.dump(self.scaler, save_path / "scaler.pkl")
        logger.info("Scaler saved")
        
        logger.success("All models trained and saved successfully!")
        
        return models