#!/usr/bin/env python3
"""Test Telegram notifications"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import os
from dotenv import load_dotenv
import requests

# Load environment variables
load_dotenv()

def test_telegram():
    """Test Telegram bot connectivity"""
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    
    print("=" * 60)
    print("TELEGRAM BOT TEST")
    print("=" * 60)
    
    if not bot_token or not chat_id:
        print("❌ Telegram credentials missing in .env file")
        print(f"   BOT_TOKEN: {'SET' if bot_token else 'MISSING'}")
        print(f"   CHAT_ID: {'SET' if chat_id else 'MISSING'}")
        return False
    
    print(f"✅ Bot Token: {bot_token[:20]}...")
    print(f"✅ Chat ID: {chat_id}")
    
    # Test message
    message = """
🧪 **SMOKE TEST**

This is a test message from your Elite ML Trading Bot!

✅ Telegram integration is working correctly.
✅ Bot can send notifications.
✅ Ready for live trading alerts!

Status: All systems operational 🚀
    """
    
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'Markdown'
        }
        
        print("\n📤 Sending test message...")
        response = requests.post(url, json=payload)
        
        if response.status_code == 200:
            print("✅ Message sent successfully!")
            print(f"   Response: {response.json()}")
            return True
        else:
            print(f"❌ Failed to send message")
            print(f"   Status Code: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    success = test_telegram()
    sys.exit(0 if success else 1)