"""
Elite Hybrid Strategy - Rule-Based + Ensemble ML + Regression
The ultimate trading strategy combining all techniques
"""

import pandas as pd
from typing import Dict, Optional
from loguru import logger

from .momentum_breakout import MomentumBreakoutStrategy
from ..ml.ensemble_predictor import EnsemblePredictor
from ..ml.regression_predictor import RegressionPredictor


class EliteHybridStrategy:
    """
    Elite hybrid strategy with:
    1. Rule-based signal generation
    2. Ensemble ML confidence validation
    3. Regression for dynamic TP/SL
    """
    
    def __init__(self, config: Dict = None, min_ml_confidence: float = 60.0):
        """Initialize elite hybrid strategy"""
        self.name = "elite_hybrid_ml"
        
        # Rule-based strategy
        self.rule_strategy = MomentumBreakoutStrategy(config)
        
        # Ensemble predictor
        self.ensemble = EnsemblePredictor()
        self.ensemble_predictor = self.ensemble  # Alias for compatibility
        
        # Regression predictor
        self.regression_predictor = RegressionPredictor()
        
        self.min_ml_confidence = min_ml_confidence
        self.ml_enabled = self.ensemble.is_available()
        self.use_ensemble = self.ml_enabled
        self.regression_enabled = self.regression_predictor.is_available()
        self.use_regression = self.regression_enabled
        
        if self.ml_enabled:
            logger.success(f"✅ Elite Strategy initialized with Ensemble ML (threshold: {min_ml_confidence}%)")
            status = self.ensemble.get_status()
            logger.info(f"   Loaded {status['total_models']}/5 models")
        else:
            logger.warning("⚠️ Ensemble ML not available - using rule-based only")
        
        if self.regression_enabled:
            logger.success("✅ Regression predictor enabled - Dynamic TP/SL active")
        else:
            logger.info("   Regression predictor not available - Using standard TP/SL")
    
    def analyze(self, df: pd.DataFrame, symbol: str = None) -> Dict:
        """Analyze market using elite hybrid approach"""
        # Step 1: Get rule-based signal
        rule_signal = self.rule_strategy.analyze(df, symbol)
        
        if rule_signal['signal'] == 'NONE':
            return rule_signal
        
        # Step 2: Ensemble ML validation
        if self.use_ensemble:
            validated_signal = self._validate_with_ensemble(df, rule_signal)
            
            if not validated_signal.get('ml_validated', False):
                logger.info(f"❌ Ensemble rejected {validated_signal['signal']}: " +
                           f"{validated_signal.get('ml_confidence', 0):.1f}%")
                
                validated_signal['signal'] = 'NONE'
                validated_signal['reason'] = f"Ensemble confidence too low"
                return validated_signal
        else:
            validated_signal = rule_signal
            validated_signal['ml_validated'] = None
            validated_signal['ml_confidence'] = None
        
        # Step 3: Regression for dynamic TP/SL
        if self.use_regression:
            validated_signal = self._enhance_with_regression(df, validated_signal)
        
        # Log final signal
        if validated_signal['signal'] in ['BUY', 'SELL']:
            ml_conf = validated_signal.get('ml_confidence', 'N/A')
            pred_return = validated_signal.get('predicted_return', 'N/A')
            
            logger.success(f"✅ ELITE Signal: {validated_signal['signal']} {symbol}")
            logger.info(f"   Ensemble Confidence: {ml_conf}%")
            logger.info(f"   Predicted Return: {pred_return}")
            logger.info(f"   Entry: {validated_signal['entry_price']:.5f}")
            logger.info(f"   SL: {validated_signal['stop_loss']:.5f}")
            logger.info(f"   TP: {validated_signal['take_profit']:.5f}")
            logger.info(f"   R:R: {validated_signal['risk_reward']:.2f}")
        
        return validated_signal
    
    def _validate_with_ensemble(self, df: pd.DataFrame, signal: Dict) -> Dict:
        """Validate signal with ensemble predictor"""
        # Prepare features
        features = self.ensemble.prepare_features(df)
        lstm_sequence = self.ensemble.prepare_lstm_sequence(df)
        
        # Get ensemble prediction
        ensemble_result = self.ensemble.predict_ensemble(
            features=features,
            lstm_sequence=lstm_sequence,
            signal_type=signal['signal']
        )
        
        ml_confidence = ensemble_result['confidence']
        votes = ensemble_result.get('votes', {})
        
        # Add to signal
        signal['ml_confidence'] = ml_confidence
        signal['ml_votes'] = votes
        signal['ml_agreement'] = self.ensemble.get_model_agreement(votes)
        
        # Validate
        if ml_confidence >= self.min_ml_confidence:
            signal['ml_validated'] = True
            signal['validation_reason'] = f"Ensemble: {ml_confidence:.1f}% >= {self.min_ml_confidence}%"
        else:
            signal['ml_validated'] = False
            signal['validation_reason'] = f"Ensemble: {ml_confidence:.1f}% < {self.min_ml_confidence}%"
        
        # Adjust position size based on confidence
        if ml_confidence > 75:
            signal['confidence_multiplier'] = 1.0
        elif ml_confidence > 65:
            signal['confidence_multiplier'] = 0.85
        elif ml_confidence > 60:
            signal['confidence_multiplier'] = 0.7
        else:
            signal['confidence_multiplier'] = 0.5
        
        return signal
    
    def _enhance_with_regression(self, df: pd.DataFrame, signal: Dict) -> Dict:
        """Enhance signal with regression prediction"""
        # Prepare features
        features = self.ensemble.prepare_features(df)
        
        # Get price prediction
        regression_result = self.regression_predictor.predict_return(
            features=features,
            current_price=signal['entry_price'],
            horizon_bars=10
        )
        
        predicted_return = regression_result['predicted_return']
        predicted_price = regression_result['predicted_price']
        
        # Add to signal
        signal['predicted_return'] = f"{predicted_return*100:.2f}%"
        signal['predicted_price'] = predicted_price
        signal['regression_confidence'] = regression_result['confidence']
        
        # Calculate dynamic TP/SL
        latest = df.iloc[-1]
        atr = latest.get('atr', signal['entry_price'] * 0.01)
        
        dynamic_levels = self.regression_predictor.calculate_dynamic_tp_sl(
            entry_price=signal['entry_price'],
            predicted_return=predicted_return,
            side=signal['signal'],
            atr=atr,
            min_rr=1.5
        )
        
        # Update signal with dynamic levels
        signal['stop_loss'] = dynamic_levels['stop_loss']
        signal['take_profit'] = dynamic_levels['take_profit']
        signal['risk_reward'] = dynamic_levels['risk_reward']
        signal['tp_sl_method'] = 'regression_dynamic'
        
        return signal
    
    def should_exit(self, df: pd.DataFrame, position: Dict) -> Dict:
        """Check if position should be exited"""
        return self.rule_strategy.should_exit(df, position)
    
    def update_trailing_stop(self, df: pd.DataFrame, position: Dict) -> Optional[float]:
        """Calculate trailing stop"""
        return self.rule_strategy.update_trailing_stop(df, position)
    
    def get_ml_statistics(self) -> Dict:
        """Get ML model statistics - Required by bot.py"""
        if not self.ml_enabled:
            return {
                'ml_enabled': False,
                'min_confidence': None,
                'models_loaded': {
                    'lstm': False,
                    'random_forest': False,
                    'xgboost': False,
                    'lightgbm': False,
                    'catboost': False
                }
            }
        
        # Get model status from ensemble predictor
        models_loaded = {
            'lstm': self.ensemble.models.get('lstm') is not None,
            'random_forest': self.ensemble.models.get('rf') is not None,
            'xgboost': self.ensemble.models.get('xgb') is not None,
            'lightgbm': self.ensemble.models.get('lgb') is not None,
            'catboost': self.ensemble.models.get('catb') is not None
        }
        
        return {
            'ml_enabled': True,
            'min_confidence': self.min_ml_confidence,
            'models_loaded': models_loaded,
            'ensemble_enabled': True,
            'regression_enabled': self.regression_enabled
        }
    
    def get_statistics(self) -> Dict:
        """Get strategy statistics"""
        stats = {
            'strategy': 'elite_hybrid_ml',
            'ensemble_enabled': self.use_ensemble,
            'regression_enabled': self.use_regression,
            'min_confidence': self.min_ml_confidence
        }
        
        if self.use_ensemble:
            stats['ensemble_status'] = self.ensemble.get_status()
        
        return stats
    
    def adjust_position_size(self, base_size: float, signal: Dict) -> float:
        """Adjust position size based on ML confidence"""
        if not self.use_ensemble or 'confidence_multiplier' not in signal:
            return base_size
        
        multiplier = signal['confidence_multiplier']
        adjusted_size = base_size * multiplier
        
        logger.info(f"Position size: {base_size:.2f} → {adjusted_size:.2f} " +
                   f"(multiplier: {multiplier:.2f})")
        
        return adjusted_size