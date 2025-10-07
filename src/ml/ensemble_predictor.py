"""
Ensemble Predictor - Meta Model Selector
Combines multiple ML models with weighted voting
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import joblib
from loguru import logger

try:
    from tensorflow import keras
    TENSORFLOW_AVAILABLE = True
except ImportError:
    TENSORFLOW_AVAILABLE = False
    logger.warning("TensorFlow not available")

from sklearn.ensemble import RandomForestClassifier
import xgboost as xgb
import lightgbm as lgb
import catboost as cb


class EnsemblePredictor:
    """
    Meta Model Selector with Ensemble Voting
    Combines predictions from multiple models
    """
    
    def __init__(self, models_path: str = "models/"):
        """Initialize ensemble predictor"""
        self.models_path = Path(models_path)
        self.models_path.mkdir(parents=True, exist_ok=True)
        
        # Model storage
        self.models = {
            'rf': None,
            'xgb': None,
            'lgb': None,
            'catb': None,
            'lstm': None
        }
        
        # Default weights (can be optimized)
        self.weights = {
            'rf': 0.20,      # Random Forest
            'xgb': 0.25,     # XGBoost
            'lgb': 0.20,     # LightGBM
            'catb': 0.25,    # CatBoost (often best)
            'lstm': 0.10     # LSTM (sequence learning)
        }
        
        self.scaler = None
        self.lookback_period = 60 
        
        self._load_models()
        
        logger.info("Ensemble Predictor initialized")
    
    def _load_models(self):
        """Load all available models"""
        try:
            # Load scaler
            scaler_path = self.models_path / "scaler.pkl"
            if scaler_path.exists():
                self.scaler = joblib.load(scaler_path)
                logger.info("✓ Scaler loaded")
            
            # Load Random Forest
            rf_path = self.models_path / "rf_model.pkl"
            if rf_path.exists():
                self.models['rf'] = joblib.load(rf_path)
                logger.info("✓ Random Forest loaded")
            
            # Load XGBoost
            xgb_path = self.models_path / "xgb_model.pkl"
            if xgb_path.exists():
                self.models['xgb'] = joblib.load(xgb_path)
                logger.info("✓ XGBoost loaded")
            
            # Load LightGBM
            lgb_path = self.models_path / "lgb_model.pkl"
            if lgb_path.exists():
                self.models['lgb'] = joblib.load(lgb_path)
                logger.info("✓ LightGBM loaded")
            
            # Load CatBoost
            catb_path = self.models_path / "catb_model.pkl"
            if catb_path.exists():
                self.models['catb'] = joblib.load(catb_path)
                logger.info("✓ CatBoost loaded")
            
            # Load LSTM
            if TENSORFLOW_AVAILABLE:
                lstm_path = self.models_path / "lstm_model.h5"
                if lstm_path.exists():
                    self.models['lstm'] = keras.models.load_model(lstm_path)
                    logger.info("✓ LSTM loaded")
            
            # Count loaded models
            loaded = sum(1 for m in self.models.values() if m is not None)
            logger.success(f"Loaded {loaded}/5 models")
            
        except Exception as e:
            logger.warning(f"Could not load some models: {e}")
    
    def prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """Prepare features for prediction"""
        try:
            from ..strategies.indicators import Indicators
            
            # Calculate all required indicators
            df = df.copy()
            df['ema_fast'] = Indicators.ema(df['close'], 9)
            df['ema_slow'] = Indicators.ema(df['close'], 21)
            df['rsi'] = Indicators.rsi(df['close'], 14)
            df['atr'] = Indicators.atr(df['high'], df['low'], df['close'], 14)
            df['sma'] = Indicators.sma(df['close'], 20)
            df['volume_ma'] = Indicators.sma(df['tick_volume'], 20)
            
            # Drop NaN
            df = df.dropna()
            
            if len(df) == 0:
                logger.warning("No data after dropping NaN")
                return None
            
            # Get latest values
            latest = df.iloc[-1]
            
            # Create feature array (same as training)
            features = np.array([
                latest['ema_fast'],
                latest['ema_slow'],
                latest['rsi'],
                latest['atr'],
                latest['close'],
                latest['high'],
                latest['low'],
                latest['tick_volume'],
                latest['volume_ma'],
                latest['sma'],
                latest['ema_fast'] - latest['ema_slow'],  # EMA difference
                latest['close'] - latest['sma'],  # Price vs SMA
                latest['high'] - latest['low'],  # Range
                latest['close'] - latest['open'],  # Candle body
                latest['tick_volume'] / latest['volume_ma'] if latest['volume_ma'] > 0 else 1.0,  # Volume ratio
                (latest['rsi'] - 50) / 50,  # Normalized RSI
                latest['atr'] / latest['close'] if latest['close'] > 0 else 0.01,  # Normalized ATR
                1.0 if latest['close'] > latest['open'] else 0.0,  # Bullish candle
                1.0 if latest['ema_fast'] > latest['ema_slow'] else 0.0,  # EMA trend
            ]).reshape(1, -1)
            
            # Scale features if scaler available
            if self.scaler is not None:
                features_scaled = self.scaler.transform(features)
                return features_scaled
            else:
                return features
            
        except Exception as e:
            logger.error(f"Error preparing features: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return None

    def prepare_lstm_sequence(self, df: pd.DataFrame, sequence_length: int = 60) -> np.ndarray:
        """Prepare LSTM sequence from dataframe"""
        try:
            from ..strategies.indicators import Indicators
            
            # Calculate indicators
            df = df.copy()
            df['ema_fast'] = Indicators.ema(df['close'], 9)
            df['ema_slow'] = Indicators.ema(df['close'], 21)
            df['rsi'] = Indicators.rsi(df['close'], 14)
            df['atr'] = Indicators.atr(df['high'], df['low'], df['close'], 14)
            df['sma'] = Indicators.sma(df['close'], 20)
            df['volume_ma'] = Indicators.sma(df['tick_volume'], 20)
            
            # Drop NaN values
            df = df.dropna()
            
            if len(df) < sequence_length:
                logger.warning(f"Insufficient data for LSTM: {len(df)} < {sequence_length}")
                return None
            
            # Get last sequence_length rows
            sequence_df = df.tail(sequence_length)
            
            # Create feature matrix
            features = []
            for _, row in sequence_df.iterrows():
                features.append([
                    row['ema_fast'],
                    row['ema_slow'],
                    row['rsi'],
                    row['atr'],
                    row['close'],
                    row['high'],
                    row['low'],
                    row['tick_volume'],
                    row['volume_ma'],
                    row['sma'],
                    row['ema_fast'] - row['ema_slow'],
                    row['close'] - row['sma'],
                    row['high'] - row['low'],
                    row['close'] - row['open'] if 'open' in row else 0,
                    row['tick_volume'] / row['volume_ma'] if row['volume_ma'] > 0 else 1.0,
                    (row['rsi'] - 50) / 50,
                    row['atr'] / row['close'] if row['close'] > 0 else 0.01,
                    1.0 if row['close'] > row.get('open', row['close']) else 0.0,
                    1.0 if row['ema_fast'] > row['ema_slow'] else 0.0,
                ])
            
            sequence = np.array(features).reshape(1, sequence_length, -1)
            
            # Scale the sequence if scaler available
            if self.scaler is not None:
                sequence_2d = sequence.reshape(-1, sequence.shape[2])
                sequence_scaled_2d = self.scaler.transform(sequence_2d)
                sequence_scaled = sequence_scaled_2d.reshape(1, sequence_length, -1)
                return sequence_scaled
            else:
                return sequence
            
        except Exception as e:
            logger.error(f"Error preparing LSTM sequence: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return None
    
    def predict_ensemble(self, features: np.ndarray, 
                        lstm_sequence: np.ndarray = None,
                        signal_type: str = 'BUY') -> Dict:
        """
        Ensemble prediction with voting
        
        Args:
            features: Feature array for tree-based models
            lstm_sequence: Sequence data for LSTM
            signal_type: BUY or SELL
        
        Returns:
            Dict with individual votes and final confidence
        """
        if not any(self.models.values()):
            return {
                'confidence': 50.0,
                'votes': {},
                'method': 'no_models'
            }
        
        if features is None:
            return {
                'confidence': 50.0,
                'votes': {},
                'method': 'no_features'
            }
        
        votes = {}
        active_weights = {}
        
        # Get prediction class (1 for BUY, 0 for SELL in binary classification)
        pred_class = 1 if signal_type == 'BUY' else 0
        
        try:
            # Random Forest
            if self.models['rf']:
                prob = self.models['rf'].predict_proba(features.reshape(1, -1))[0]
                votes['rf'] = prob[pred_class] * 100
                active_weights['rf'] = self.weights['rf']
            
            # XGBoost
            if self.models['xgb']:
                prob = self.models['xgb'].predict_proba(features.reshape(1, -1))[0]
                votes['xgb'] = prob[pred_class] * 100
                active_weights['xgb'] = self.weights['xgb']
            
            # LightGBM
            if self.models['lgb']:
                prob = self.models['lgb'].predict_proba(features.reshape(1, -1))[0]
                votes['lgb'] = prob[pred_class] * 100
                active_weights['lgb'] = self.weights['lgb']
            
            # CatBoost
            if self.models['catb']:
                prob = self.models['catb'].predict_proba(features.reshape(1, -1))[0]
                votes['catb'] = prob[pred_class] * 100
                active_weights['catb'] = self.weights['catb']
            
            # LSTM
            if self.models['lstm'] and lstm_sequence is not None:
                prob = self.models['lstm'].predict(lstm_sequence, verbose=0)[0]
                # LSTM outputs single probability, interpret based on signal
                if signal_type == 'BUY':
                    votes['lstm'] = float(prob[0]) * 100
                else:
                    votes['lstm'] = (1 - float(prob[0])) * 100
                active_weights['lstm'] = self.weights['lstm']
            
            # Normalize weights
            total_weight = sum(active_weights.values())
            if total_weight > 0:
                normalized_weights = {k: v/total_weight for k, v in active_weights.items()}
            else:
                normalized_weights = active_weights
            
            # Calculate weighted average
            final_confidence = sum(
                votes[model] * normalized_weights[model] 
                for model in votes.keys()
            )
            
            logger.debug(f"Ensemble votes: {votes}")
            logger.debug(f"Final confidence: {final_confidence:.2f}%")
            
            return {
                'confidence': final_confidence,
                'votes': votes,
                'weights': normalized_weights,
                'method': 'ensemble'
            }
            
        except Exception as e:
            logger.error(f"Error in ensemble prediction: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return {
                'confidence': 50.0,
                'votes': votes,
                'method': 'error'
            }
    
    def get_model_agreement(self, votes: Dict) -> float:
        """
        Calculate agreement between models
        
        Returns:
            Agreement score (0-100)
        """
        if len(votes) < 2:
            return 100.0
        
        vote_values = list(votes.values())
        mean = np.mean(vote_values)
        std = np.std(vote_values)
        
        # Low std = high agreement
        agreement = 100 - min(std, 100)
        
        return agreement
    
    def update_weights(self, performance: Dict):
        """
        Update model weights based on performance
        
        Args:
            performance: Dict with accuracy per model
        """
        total_accuracy = sum(performance.values())
        
        if total_accuracy > 0:
            for model in performance:
                self.weights[model] = performance[model] / total_accuracy
        
        logger.info(f"Updated weights: {self.weights}")
    
    def is_available(self) -> bool:
        """Check if ensemble is available"""
        return any(self.models.values())
    
    def get_status(self) -> Dict:
        """Get ensemble status"""
        return {
            'models_loaded': {k: v is not None for k, v in self.models.items()},
            'weights': self.weights,
            'total_models': sum(1 for m in self.models.values() if m is not None)
        }