#!/usr/bin/env python3
"""
Complete Smoke Test for Trading Bot
Tests all components without live trading
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import os
from dotenv import load_dotenv
import yaml
from loguru import logger

# Load environment
load_dotenv()

def test_configuration():
    """Test configuration files"""
    print("\n" + "=" * 60)
    print("TEST 1: CONFIGURATION FILES")
    print("=" * 60)
    
    config_path = "config/settings_elite.yaml"
    if not Path(config_path).exists():
        print(f"❌ Config file not found: {config_path}")
        return False
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        print(f"✅ Config loaded successfully")
        print(f"   MT5 login: {config.get('mt5', {}).get('login')}")
        print(f"   Trading symbols: {len(config.get('symbols', {}).get('forex', []))} forex pairs")
        print(f"   ML threshold: {config.get('strategy', {}).get('ensemble', {}).get('min_ml_confidence')}%")
        return True
    except Exception as e:
        print(f"❌ Config error: {e}")
        return False

def test_models():
    """Test ML models"""
    print("\n" + "=" * 60)
    print("TEST 2: ML MODELS")
    print("=" * 60)
    
    models_dir = Path("models")
    required_models = [
        "rf_model.pkl",
        "xgb_model.pkl",
        "lgb_model.pkl",
        "catb_model.pkl",
        "lstm_model.h5",
        "regression_model.pkl",
        "scaler.pkl",
        "regression_scaler.pkl"
    ]
    
    all_exist = True
    for model in required_models:
        path = models_dir / model
        if path.exists():
            size_mb = path.stat().st_size / (1024 * 1024)
            print(f"✅ {model} ({size_mb:.2f} MB)")
        else:
            print(f"❌ {model} - MISSING")
            all_exist = False
    
    return all_exist

def test_mt5_connection():
    """Test MT5 connection"""
    print("\n" + "=" * 60)
    print("TEST 3: MT5 CONNECTION")
    print("=" * 60)
    
    try:
        from src.connectors.mt5_connector import MT5Connector
        
        # Load config
        with open("config/settings_elite.yaml", 'r') as f:
            config = yaml.safe_load(f)
        
        mt5_config = config.get('mt5', {})
        
        connector = MT5Connector(
            login=mt5_config.get('login'),
            password=mt5_config.get('password'),
            server=mt5_config.get('server'),
            path=mt5_config.get('path')
        )
        
        if connector.connect():
            account_info = connector.get_account_info()
            print(f"✅ MT5 connected successfully")
            print(f"   Account: {account_info.get('login', 'N/A')}")  # ✅ Changed from 'account' to 'login'
            print(f"   Balance: ${account_info.get('balance', 0):,.2f}")
            print(f"   Server: {account_info.get('server', 'N/A')}")
            connector.disconnect()
            return True
        else:
            print("❌ MT5 connection failed")
            return False
            
    except Exception as e:
        print(f"❌ MT5 error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_strategy():
    """Test strategy initialization"""
    print("\n" + "=" * 60)
    print("TEST 4: STRATEGY INITIALIZATION")
    print("=" * 60)
    
    try:
        from src.strategies.elite_hybrid_strategy import EliteHybridStrategy
        
        strategy = EliteHybridStrategy(min_ml_confidence=30.0)
        
        print(f"✅ Strategy initialized")
        print(f"   ML Enabled: {strategy.ml_enabled}")
        print(f"   Regression Enabled: {strategy.regression_enabled}")
        
        stats = strategy.get_ml_statistics()
        print(f"   Models loaded: {sum(stats['models_loaded'].values())}/5")
        
        return True
    except Exception as e:
        print(f"❌ Strategy error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_telegram():
    """Test Telegram notifications"""
    print("\n" + "=" * 60)
    print("TEST 5: TELEGRAM NOTIFICATIONS")
    print("=" * 60)
    
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    
    if not bot_token or not chat_id:
        print("⚠️  Telegram not configured (optional)")
        return True  # Not critical
    
    try:
        import requests
        
        message = "🧪 Smoke Test: Your trading bot can send notifications!"
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {'chat_id': chat_id, 'text': message}
        
        response = requests.post(url, json=payload, timeout=5)
        
        if response.status_code == 200:
            print("✅ Telegram notification sent")
            print("   Check your Telegram app!")
            return True
        else:
            print(f"❌ Telegram failed: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Telegram error: {e}")
        return False

def test_risk_manager():
    """Test risk manager"""
    print("\n" + "=" * 60)
    print("TEST 6: RISK MANAGER")
    print("=" * 60)
    
    try:
        from src.risk.risk_manager import RiskManager
        
        risk_config = {
            'account_size': 25000,
            'max_daily_loss_percent': 5.0,
            'max_position_size_percent': 5.0,
            'max_risk_per_trade_percent': 1.0,
            'max_open_positions': 3
        }
        
        risk_manager = RiskManager(risk_config)
        
        print("✅ Risk Manager initialized")
        print(f"   Max Daily Loss: ${risk_config['account_size'] * risk_config['max_daily_loss_percent'] / 100:,.2f}")
        print(f"   Max Positions: {risk_config['max_open_positions']}")
        
        can_trade = risk_manager.can_trade()
        print(f"   Can Trade: {can_trade['allowed']}")
        
        return True
    except Exception as e:
        print(f"❌ Risk Manager error: {e}")
        return False

def run_all_tests():
    """Run all smoke tests"""
    print("\n")
    print("🧪" * 30)
    print("ELITE ML TRADING BOT - SMOKE TEST")
    print("🧪" * 30)
    
    tests = [
        ("Configuration", test_configuration),
        ("ML Models", test_models),
        ("MT5 Connection", test_mt5_connection),
        ("Strategy", test_strategy),
        ("Risk Manager", test_risk_manager),
        ("Telegram", test_telegram),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"❌ {name} crashed: {e}")
            results.append((name, False))
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {name}")
    
    print("\n" + "=" * 60)
    print(f"RESULT: {passed}/{total} tests passed")
    print("=" * 60)
    
    if passed == total:
        print("\n🎉 ALL TESTS PASSED! Bot is ready for trading!")
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Fix issues before trading.")
        return False

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)