"""
Enhanced Model Trainer - Trains ALL models including ensemble
Trains: Random Forest, XGBoost, LightGBM, CatBoost, LSTM, and Regression
"""

import numpy as np
import pandas as pd
from typing import Tuple, Dict
from pathlib import Path
from loguru import logger
import joblib

try:
    from tensorflow import keras
    from tensorflow.keras import layers
    TENSORFLOW_AVAILABLE = True
except ImportError:
    TENSORFLOW_AVAILABLE = False
    logger.warning("TensorFlow not available - LSTM training disabled")

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, mean_squared_error, r2_score
import xgboost as xgb
import lightgbm as lgb
import catboost as cb

import sys
sys.path.append('..')
from strategies.indicators import Indicators


class EnhancedModelTrainer:
    """Train all ML models including ensemble and regression"""
    
    def __init__(self, lookback_period: int = 60, n_features: int = 20):
        """Initialize enhanced trainer"""
        self.lookback_period = lookback_period
        self.n_features = n_features
        self.scaler = StandardScaler()
        self.regression_scaler = StandardScaler()
        
        logger.info("Enhanced Model Trainer initialized")
    
    def prepare_classification_data(self, df: pd.DataFrame, 
                                    forward_bars: int = 10,
                                    profit_threshold: float = 0.002) -> Tuple[pd.DataFrame, pd.Series]:
        """Prepare data for classification (BUY/SELL prediction)"""
        logger.info("Preparing classification data...")
        
        df = Indicators.calculate_all(df)
        
        # Create labels
        df['future_return'] = df['close'].pct_change(forward_bars).shift(-forward_bars)
        df['label'] = (df['future_return'] > profit_threshold).astype(int)
        
        df = df.dropna()
        
        # Extract features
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
        
        logger.info(f"Classification data: {len(X)} samples, {len(available_features)} features")
        logger.info(f"Class distribution - Profitable: {y.sum()}, Not profitable: {len(y) - y.sum()}")
        
        return X, y
    
    def prepare_regression_data(self, df: pd.DataFrame, 
                                forward_bars: int = 10) -> Tuple[pd.DataFrame, pd.Series]:
        """Prepare data for regression (price return prediction)"""
        logger.info("Preparing regression data...")
        
        df = Indicators.calculate_all(df)
        
        # Target: future return percentage
        df['target_return'] = df['close'].pct_change(forward_bars).shift(-forward_bars)
        
        df = df.dropna()
        
        # Same features as classification
        feature_cols = [
            'close', 'high', 'low', 'tick_volume',
            'sma_20', 'sma_50', 'ema_9', 'ema_21',
            'rsi', 'macd', 'macd_signal', 'macd_hist',
            'bb_upper', 'bb_middle', 'bb_lower', 'atr',
            'stoch_k', 'stoch_d', 'adx'
        ]
        
        available_features = [col for col in feature_cols if col in df.columns]
        
        X = df[available_features].copy()
        y = df['target_return'].copy()
        
        logger.info(f"Regression data: {len(X)} samples")
        logger.info(f"Target stats - Mean: {y.mean():.4f}, Std: {y.std():.4f}")
        
        return X, y
    
    def train_random_forest(self, X: pd.DataFrame, y: pd.Series) -> RandomForestClassifier:
        """Train Random Forest classifier"""
        logger.info("Training Random Forest...")
        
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
        self._log_classification_metrics("Random Forest", y_test, y_pred)
        
        return model
    
    def train_xgboost(self, X: pd.DataFrame, y: pd.Series) -> xgb.XGBClassifier:
        """Train XGBoost classifier"""
        logger.info("Training XGBoost...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.scaler.transform(X_train)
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
        self._log_classification_metrics("XGBoost", y_test, y_pred)
        
        return model
    
    def train_lightgbm(self, X: pd.DataFrame, y: pd.Series) -> lgb.LGBMClassifier:
        """Train LightGBM classifier"""
        logger.info("Training LightGBM...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.scaler.transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        model = lgb.LGBMClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            verbosity=-1
        )
        
        model.fit(X_train_scaled, y_train)
        
        y_pred = model.predict(X_test_scaled)
        self._log_classification_metrics("LightGBM", y_test, y_pred)
        
        return model
    
    def train_catboost(self, X: pd.DataFrame, y: pd.Series) -> cb.CatBoostClassifier:
        """Train CatBoost classifier"""
        logger.info("Training CatBoost...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.scaler.transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        model = cb.CatBoostClassifier(
            iterations=200,
            depth=6,
            learning_rate=0.1,
            random_seed=42,
            verbose=False
        )
        
        model.fit(X_train_scaled, y_train)
        
        y_pred = model.predict(X_test_scaled)
        self._log_classification_metrics("CatBoost", y_test, y_pred)
        
        return model
    
    def train_lstm(self, X: pd.DataFrame, y: pd.Series, epochs: int = 50) -> keras.Model:
        """Train LSTM classifier"""
        if not TENSORFLOW_AVAILABLE:
            logger.error("TensorFlow not available - cannot train LSTM")
            return None
        
        logger.info("Training LSTM...")
        
        # Create sequences
        X_seq, y_seq = self._create_lstm_sequences(X, y)
        
        X_train, X_test, y_train, y_test = train_test_split(
            X_seq, y_seq, test_size=0.2, random_state=42
        )
        
        # Build LSTM model
        input_shape = (X_seq.shape[1], X_seq.shape[2])
        model = self._build_lstm_model(input_shape)
        
        # Callbacks
        early_stop = keras.callbacks.EarlyStopping(
            monitor='val_loss',
            patience=10,
            restore_best_weights=True
        )
        
        # Train
        history = model.fit(
            X_train, y_train,
            validation_data=(X_test, y_test),
            epochs=epochs,
            batch_size=32,
            callbacks=[early_stop],
            verbose=1
        )
        
        # Evaluate
        test_loss, test_acc, test_prec, test_rec = model.evaluate(X_test, y_test, verbose=0)
        logger.info(f"LSTM Test Accuracy: {test_acc:.4f}")
        logger.info(f"LSTM Test Precision: {test_prec:.4f}")
        logger.info(f"LSTM Test Recall: {test_rec:.4f}")
        
        return model
    
    def train_regression_model(self, X: pd.DataFrame, y: pd.Series) -> RandomForestRegressor:
        """Train regression model for price return prediction"""
        logger.info("Training Regression Model...")
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        
        X_train_scaled = self.regression_scaler.fit_transform(X_train)
        X_test_scaled = self.regression_scaler.transform(X_test)
        
        model = RandomForestRegressor(
            n_estimators=200,
            max_depth=10,
            min_samples_split=20,
            min_samples_leaf=10,
            random_state=42,
            n_jobs=-1
        )
        
        model.fit(X_train_scaled, y_train)
        
        y_pred = model.predict(X_test_scaled)
        
        mse = mean_squared_error(y_test, y_pred)
        rmse = np.sqrt(mse)
        r2 = r2_score(y_test, y_pred)
        
        logger.info(f"Regression RMSE: {rmse:.6f}")
        logger.info(f"Regression R²: {r2:.4f}")
        logger.info(f"Mean Predicted Return: {y_pred.mean():.4f}")
        
        return model
    
    def train_all_models(self, df: pd.DataFrame, save_path: str = "models/") -> Dict:
        """Train all models (classification + regression)"""
        logger.info("=" * 70)
        logger.info("TRAINING ALL MODELS (ENSEMBLE + REGRESSION)")
        logger.info("=" * 70)
        
        models = {}
        
        # Prepare classification data
        X_class, y_class = self.prepare_classification_data(df)
        
        # Train classification models
        try:
            models['rf'] = self.train_random_forest(X_class, y_class)
        except Exception as e:
            logger.error(f"Failed to train Random Forest: {e}")
        
        try:
            models['xgb'] = self.train_xgboost(X_class, y_class)
        except Exception as e:
            logger.error(f"Failed to train XGBoost: {e}")
        
        try:
            models['lgb'] = self.train_lightgbm(X_class, y_class)
        except Exception as e:
            logger.error(f"Failed to train LightGBM: {e}")
        
        try:
            models['catb'] = self.train_catboost(X_class, y_class)
        except Exception as e:
            logger.error(f"Failed to train CatBoost: {e}")
        
        if TENSORFLOW_AVAILABLE:
            try:
                models['lstm'] = self.train_lstm(X_class, y_class)
            except Exception as e:
                logger.error(f"Failed to train LSTM: {e}")
        
        # Prepare regression data
        X_reg, y_reg = self.prepare_regression_data(df)
        
        try:
            models['regression'] = self.train_regression_model(X_reg, y_reg)
        except Exception as e:
            logger.error(f"Failed to train Regression: {e}")
        
        # Save all models
        save_path = Path(save_path)
        save_path.mkdir(parents=True, exist_ok=True)
        
        if 'rf' in models:
            joblib.dump(models['rf'], save_path / "rf_model.pkl")
            logger.info("✓ Random Forest saved")
        
        if 'xgb' in models:
            joblib.dump(models['xgb'], save_path / "xgb_model.pkl")
            logger.info("✓ XGBoost saved")
        
        if 'lgb' in models:
            joblib.dump(models['lgb'], save_path / "lgb_model.pkl")
            logger.info("✓ LightGBM saved")
        
        if 'catb' in models:
            joblib.dump(models['catb'], save_path / "catb_model.pkl")
            logger.info("✓ CatBoost saved")
        
        if 'lstm' in models:
            models['lstm'].save(save_path / "lstm_model.h5")
            logger.info("✓ LSTM saved")
        
        if 'regression' in models:
            joblib.dump(models['regression'], save_path / "regression_model.pkl")
            logger.info("✓ Regression Model saved")
        
        # Save scalers
        joblib.dump(self.scaler, save_path / "scaler.pkl")
        logger.info("✓ Classification Scaler saved")
        
        joblib.dump(self.regression_scaler, save_path / "regression_scaler.pkl")
        logger.info("✓ Regression Scaler saved")
        
        logger.success("\n" + "=" * 70)
        logger.success("ALL MODELS TRAINED AND SAVED!")
        logger.success("=" * 70)
        
        return models
    
    def _create_lstm_sequences(self, X: pd.DataFrame, y: pd.Series) -> Tuple[np.ndarray, np.ndarray]:
        """Create sequences for LSTM"""
        scaled_data = self.scaler.fit_transform(X.values)
        
        X_sequences = []
        y_sequences = []
        
        for i in range(self.lookback_period, len(scaled_data)):
            X_sequences.append(scaled_data[i-self.lookback_period:i])
            y_sequences.append(y.iloc[i])
        
        return np.array(X_sequences), np.array(y_sequences)
    
    def _build_lstm_model(self, input_shape: Tuple) -> keras.Model:
        """Build LSTM architecture"""
        model = keras.Sequential([
            layers.LSTM(128, return_sequences=True, input_shape=input_shape),
            layers.Dropout(0.2),
            layers.LSTM(64, return_sequences=False),
            layers.Dropout(0.2),
            layers.Dense(32, activation='relu'),
            layers.Dropout(0.2),
            layers.Dense(1, activation='sigmoid')
        ])
        
        model.compile(
            optimizer=keras.optimizers.Adam(learning_rate=0.001),
            loss='binary_crossentropy',
            metrics=['accuracy', keras.metrics.Precision(), keras.metrics.Recall()]
        )
        
        return model
    
    def _log_classification_metrics(self, name: str, y_true, y_pred):
        """Log classification metrics"""
        accuracy = accuracy_score(y_true, y_pred)
        precision = precision_score(y_true, y_pred, zero_division=0)
        recall = recall_score(y_true, y_pred, zero_division=0)
        f1 = f1_score(y_true, y_pred, zero_division=0)
        
        logger.info(f"{name} Accuracy: {accuracy:.4f}")
        logger.info(f"{name} Precision: {precision:.4f}")
        logger.info(f"{name} Recall: {recall:.4f}")
        logger.info(f"{name} F1: {f1:.4f}")