"""
Hybrid Strategy - Rule-Based + ML Confidence Filter
Combines technical analysis signals with ML validation
"""

import pandas as pd
from typing import Dict, Optional
from loguru import logger

from .momentum_breakout import MomentumBreakoutStrategy
from ..ml.predictor import MLPredictor


class HybridStrategy:
    """Hybrid trading strategy combining rule-based and ML approaches"""
    
    def __init__(self, config: Dict = None, min_ml_confidence: float = 60.0):
        """Initialize hybrid strategy"""
        self.name = "hybrid_momentum_ml"
        
        self.rule_strategy = MomentumBreakoutStrategy(config)
        self.ml_predictor = MLPredictor()
        
        self.min_ml_confidence = min_ml_confidence
        self.use_ml = self.ml_predictor.is_available()
        
        if self.use_ml:
            logger.info(f"Hybrid Strategy initialized with ML confidence threshold: {min_ml_confidence}%")
        else:
            logger.warning("ML models not available - using rule-based only")
    
    def analyze(self, df: pd.DataFrame, symbol: str = None) -> Dict:
        """Analyze market data using hybrid approach"""
        rule_signal = self.rule_strategy.analyze(df, symbol)
        
        if rule_signal['signal'] == 'NONE':
            return rule_signal
        
        if self.use_ml:
            validated_signal = self.ml_predictor.validate_signal(
                df=df,
                signal=rule_signal,
                min_confidence=self.min_ml_confidence
            )
            
            if not validated_signal.get('ml_validated', False):
                logger.info(f"❌ ML rejected {validated_signal['signal']} signal: " +
                           f"{validated_signal.get('validation_reason', 'Unknown')}")
                
                validated_signal['signal'] = 'NONE'
                validated_signal['reason'] = f"ML confidence too low: {validated_signal.get('ml_confidence', 0):.1f}%"
            else:
                logger.success(f"✅ Hybrid signal confirmed: {validated_signal['signal']} " +
                              f"(Rule + ML {validated_signal.get('ml_confidence', 0):.1f}%)")
            
            return validated_signal
        else:
            rule_signal['ml_validated'] = None
            rule_signal['ml_confidence'] = None
            rule_signal['confidence_multiplier'] = 1.0
            return rule_signal
    
    def should_exit(self, df: pd.DataFrame, position: Dict) -> Dict:
        """Check if position should be exited"""
        return self.rule_strategy.should_exit(df, position)
    
    def update_trailing_stop(self, df: pd.DataFrame, position: Dict) -> Optional[float]:
        """Calculate trailing stop loss"""
        return self.rule_strategy.update_trailing_stop(df, position)
    
    def get_ml_statistics(self) -> Dict:
        """Get ML model statistics"""
        if not self.use_ml:
            return {'ml_enabled': False}
        
        return {
            'ml_enabled': True,
            'min_confidence': self.min_ml_confidence,
            'models_loaded': {
                'lstm': self.ml_predictor.lstm_model is not None,
                'random_forest': self.ml_predictor.rf_model is not None,
                'xgboost': self.ml_predictor.xgb_model is not None
            },
            'model_weights': self.ml_predictor.model_weights
        }
    
    def adjust_position_size(self, base_size: float, signal: Dict) -> float:
        """Adjust position size based on ML confidence"""
        if not self.use_ml or 'confidence_multiplier' not in signal:
            return base_size
        
        multiplier = signal['confidence_multiplier']
        adjusted_size = base_size * multiplier
        
        logger.info(f"Position size adjusted: {base_size:.2f} → {adjusted_size:.2f} " +
                   f"(ML confidence multiplier: {multiplier:.2f})")
        
        return adjusted_size
    
    def get_parameters(self) -> Dict:
        """Get current strategy parameters"""
        params = self.rule_strategy.get_parameters()
        params['hybrid'] = {
            'min_ml_confidence': self.min_ml_confidence,
            'ml_enabled': self.use_ml
        }
        return params
    
    def set_ml_threshold(self, threshold: float):
        """Update ML confidence threshold"""
        self.min_ml_confidence = max(0, min(100, threshold))
        logger.info(f"ML confidence threshold updated to {self.min_ml_confidence}%")