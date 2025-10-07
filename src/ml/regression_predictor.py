"""
Regression Predictor - Price Magnitude Prediction
Predicts HOW MUCH the price will move
"""

import numpy as np
import pandas as pd
from typing import Dict, Optional
from pathlib import Path
import joblib
from loguru import logger

from sklearn.ensemble import RandomForestRegressor
import xgboost as xgb
import lightgbm as lgb


class RegressionPredictor:
    """
    Predicts price return magnitude
    Used for dynamic TP/SL and position sizing
    """
    
    def __init__(self, models_path: str = "models/"):
        """Initialize regression predictor"""
        self.models_path = Path(models_path)
        self.models_path.mkdir(parents=True, exist_ok=True)
        
        self.regression_model = None
        self.scaler = None
        
        self._load_models()
        
        logger.info("Regression Predictor initialized")
    
    def _load_models(self):
        """Load regression models"""
        try:
            # Load scaler
            scaler_path = self.models_path / "regression_scaler.pkl"
            if scaler_path.exists():
                self.scaler = joblib.load(scaler_path)
                logger.info("✓ Regression scaler loaded")
            
            # Load regression model
            model_path = self.models_path / "regression_model.pkl"
            if model_path.exists():
                self.regression_model = joblib.load(model_path)
                logger.info("✓ Regression model loaded")
            
        except Exception as e:
            logger.warning(f"Could not load regression models: {e}")
    
    def predict_return(self, features: np.ndarray, 
                      current_price: float,
                      horizon_bars: int = 10) -> Dict:
        """
        Predict expected price return
        
        Args:
            features: Feature array
            current_price: Current price
            horizon_bars: Prediction horizon
        
        Returns:
            Dict with predicted return and target price
        """
        if self.regression_model is None:
            return {
                'predicted_return': 0.0,
                'predicted_price': current_price,
                'confidence': 0.0
            }
        
        try:
            # Predict return percentage
            features_scaled = self.scaler.transform(features.reshape(1, -1))
            predicted_return = self.regression_model.predict(features_scaled)[0]
            
            # Calculate target price
            predicted_price = current_price * (1 + predicted_return)
            
            # Estimate confidence based on model internals
            # (For tree-based models, we can use variance of trees)
            if hasattr(self.regression_model, 'estimators_'):
                # Get predictions from all trees
                tree_predictions = np.array([
                    tree.predict(features_scaled)[0]
                    for tree in self.regression_model.estimators_
                ])
                
                # Low variance = high confidence
                variance = np.var(tree_predictions)
                confidence = max(0, min(100, 100 - (variance * 1000)))
            else:
                confidence = 50.0
            
            logger.debug(f"Predicted return: {predicted_return*100:.2f}% | " +
                        f"Target price: {predicted_price:.5f} | " +
                        f"Confidence: {confidence:.1f}%")
            
            return {
                'predicted_return': predicted_return,
                'predicted_price': predicted_price,
                'confidence': confidence,
                'horizon_bars': horizon_bars
            }
            
        except Exception as e:
            logger.error(f"Error in regression prediction: {e}")
            return {
                'predicted_return': 0.0,
                'predicted_price': current_price,
                'confidence': 0.0
            }
    
    def calculate_dynamic_tp_sl(self, 
                                entry_price: float,
                                predicted_return: float,
                                side: str,
                                atr: float,
                                min_rr: float = 1.5) -> Dict:
        """
        Calculate dynamic TP/SL based on predicted magnitude
        
        Args:
            entry_price: Entry price
            predicted_return: Predicted return from regression
            side: BUY or SELL
            atr: Current ATR
            min_rr: Minimum risk-reward ratio
        
        Returns:
            Dict with TP and SL
        """
        # Use prediction for TP, ATR for SL
        if side == 'BUY':
            # Take profit based on prediction
            if predicted_return > 0:
                tp = entry_price * (1 + abs(predicted_return))
            else:
                tp = entry_price + (atr * 3)  # Fallback
            
            # Stop loss based on ATR
            sl = entry_price - (atr * 2)
            
        else:  # SELL
            if predicted_return < 0:
                tp = entry_price * (1 - abs(predicted_return))
            else:
                tp = entry_price - (atr * 3)
            
            sl = entry_price + (atr * 2)
        
        # Ensure minimum risk-reward
        risk = abs(entry_price - sl)
        reward = abs(tp - entry_price)
        rr_ratio = reward / risk if risk > 0 else 0
        
        if rr_ratio < min_rr:
            # Adjust TP to meet min RR
            if side == 'BUY':
                tp = entry_price + (risk * min_rr)
            else:
                tp = entry_price - (risk * min_rr)
        
        return {
            'take_profit': tp,
            'stop_loss': sl,
            'risk_reward': abs(tp - entry_price) / abs(entry_price - sl)
        }
    
    def is_available(self) -> bool:
        """Check if regression predictor is available"""
        return self.regression_model is not None