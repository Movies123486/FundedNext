"""
ML Predictor - Machine Learning Confidence Filter
Validates rule-based signals with ML predictions
"""

import numpy as np
import pandas as pd
from typing import Dict, Tuple, Optional
from pathlib import Path
import joblib
from loguru import logger

try:
    from tensorflow import keras
    TENSORFLOW_AVAILABLE = True
except ImportError:
    TENSORFLOW_AVAILABLE = False
    logger.warning("TensorFlow not available - ML predictions disabled")

from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
import xgboost as xgb


class MLPredictor:
    """Machine Learning predictor for signal confidence"""
    
    def __init__(self, models_path: str = "models/"):
        """Initialize ML predictor"""
        self.models_path = Path(models_path)
        self.models_path.mkdir(parents=True, exist_ok=True)
        
        self.lstm_model = None
        self.rf_model = None
        self.xgb_model = None
        self.scaler = None
        
        self.model_weights = {
            'lstm': 0.4,
            'rf': 0.3,
            'xgb': 0.3
        }
        
        self.lookback_period = 60
        self.n_features = 20
        
        self._load_models()
        
        logger.info("ML Predictor initialized")
    
    def _load_models(self):
        """Load pre-trained models"""
        try:
            scaler_path = self.models_path / "scaler.pkl"
            if scaler_path.exists():
                self.scaler = joblib.load(scaler_path)
                logger.info("Scaler loaded")
            
            if TENSORFLOW_AVAILABLE:
                lstm_path = self.models_path / "lstm_model.h5"
                if lstm_path.exists():
                    self.lstm_model = keras.models.load_model(lstm_path)
                    logger.info("LSTM model loaded")
            
            rf_path = self.models_path / "rf_model.pkl"
            if rf_path.exists():
                self.rf_model = joblib.load(rf_path)
                logger.info("Random Forest model loaded")
            
            xgb_path = self.models_path / "xgb_model.pkl"
            if xgb_path.exists():
                self.xgb_model = joblib.load(xgb_path)
                logger.info("XGBoost model loaded")
            
        except Exception as e:
            logger.warning(f"Could not load models: {e}")
            logger.info("Models will need to be trained first")
    
    def prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """Prepare features for ML models"""
        features = []
        
        features.append(df['close'].pct_change().fillna(0).values[-1])
        features.append(df['high'].pct_change().fillna(0).values[-1])
        features.append(df['low'].pct_change().fillna(0).values[-1])
        features.append(df['tick_volume'].pct_change().fillna(0).values[-1])
        
        indicator_cols = ['ema_fast', 'ema_slow', 'rsi', 'macd', 'macd_signal', 
                         'bb_upper', 'bb_lower', 'atr', 'adx']
        
        for col in indicator_cols:
            if col in df.columns:
                features.append(df[col].fillna(0).values[-1])
        
        if 'close' in df.columns and 'ema_slow' in df.columns:
            features.append((df['close'].values[-1] - df['ema_slow'].values[-1]) / df['ema_slow'].values[-1])
        
        if len(df) >= 20:
            features.append(df['close'].pct_change().rolling(20).std().fillna(0).values[-1])
            features.append(df['high'].rolling(20).max().values[-1] / df['close'].values[-1] - 1)
            features.append(df['low'].rolling(20).min().values[-1] / df['close'].values[-1] - 1)
        
        if len(df) >= 10:
            features.append(df['close'].values[-1] / df['close'].values[-10] - 1)
            features.append(df['close'].values[-1] / df['close'].values[-5] - 1)
        
        if 'tick_volume' in df.columns and len(df) >= 20:
            vol_ma = df['tick_volume'].rolling(20).mean().values[-1]
            features.append(df['tick_volume'].values[-1] / vol_ma if vol_ma > 0 else 1)
        
        while len(features) < self.n_features:
            features.append(0.0)
        
        return np.array(features[:self.n_features])
    
    def prepare_lstm_sequence(self, df: pd.DataFrame) -> np.ndarray:
        """Prepare sequence data for LSTM"""
        if len(df) < self.lookback_period:
            return None
        
        data = df.tail(self.lookback_period).copy()
        
        feature_cols = ['close', 'high', 'low', 'tick_volume']
        
        if 'rsi' in data.columns:
            feature_cols.extend(['rsi', 'macd', 'atr'])
        
        sequence = data[feature_cols].values
        
        if self.scaler:
            sequence = self.scaler.transform(sequence)
        
        return sequence.reshape(1, self.lookback_period, len(feature_cols))
    
    def predict_confidence(self, df: pd.DataFrame, signal: Dict) -> float:
        """Predict confidence score for a trading signal"""
        if signal['signal'] not in ['BUY', 'SELL']:
            return 0.0
        
        if not any([self.lstm_model, self.rf_model, self.xgb_model]):
            logger.debug("No ML models available - returning default confidence")
            return 50.0
        
        try:
            predictions = []
            weights = []
            
            features = self.prepare_features(df)
            
            if self.lstm_model and TENSORFLOW_AVAILABLE:
                lstm_seq = self.prepare_lstm_sequence(df)
                if lstm_seq is not None:
                    lstm_pred = self.lstm_model.predict(lstm_seq, verbose=0)[0][0]
                    predictions.append(lstm_pred)
                    weights.append(self.model_weights['lstm'])
            
            if self.rf_model:
                features_2d = features.reshape(1, -1)
                rf_pred = self.rf_model.predict_proba(features_2d)[0]
                pred_class = 1 if signal['signal'] == 'BUY' else 0
                predictions.append(rf_pred[pred_class])
                weights.append(self.model_weights['rf'])
            
            if self.xgb_model:
                features_2d = features.reshape(1, -1)
                xgb_pred = self.xgb_model.predict_proba(features_2d)[0]
                pred_class = 1 if signal['signal'] == 'BUY' else 0
                predictions.append(xgb_pred[pred_class])
                weights.append(self.model_weights['xgb'])
            
            if predictions:
                confidence = np.average(predictions, weights=weights) * 100
                logger.debug(f"ML Confidence: {confidence:.1f}% for {signal['signal']} signal")
                return float(confidence)
            
            return 50.0
            
        except Exception as e:
            logger.error(f"Error in ML prediction: {e}")
            return 50.0
    
    def validate_signal(self, df: pd.DataFrame, signal: Dict, min_confidence: float = 60.0) -> Dict:
        """Validate a trading signal using ML confidence"""
        ml_confidence = self.predict_confidence(df, signal)
        
        signal['ml_confidence'] = ml_confidence
        
        if ml_confidence >= min_confidence:
            signal['ml_validated'] = True
            signal['validation_reason'] = f"ML confidence {ml_confidence:.1f}% >= threshold {min_confidence}%"
            logger.info(f"✅ ML validated {signal['signal']} signal: {ml_confidence:.1f}% confidence")
        else:
            signal['ml_validated'] = False
            signal['validation_reason'] = f"ML confidence {ml_confidence:.1f}% < threshold {min_confidence}%"
            logger.warning(f"❌ ML rejected {signal['signal']} signal: {ml_confidence:.1f}% confidence")
        
        if ml_confidence > 70:
            signal['confidence_multiplier'] = 1.0
        elif ml_confidence > 60:
            signal['confidence_multiplier'] = 0.75
        else:
            signal['confidence_multiplier'] = 0.5
        
        return signal
    
    def is_available(self) -> bool:
        """Check if ML predictor is available"""
        return any([self.lstm_model, self.rf_model, self.xgb_model])