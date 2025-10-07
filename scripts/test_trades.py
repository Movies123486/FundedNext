#!/usr/bin/env python3
"""
Test Trading Script
Places small test trades on all symbols and monitors them
"""
import sys
from pathlib import Path
import time
from datetime import datetime

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import yaml
from loguru import logger
from src.connectors.mt5_connector import MT5Connector
import MetaTrader5 as mt5

def load_config():
    """Load configuration"""
    with open('config/settings_elite.yaml', 'r') as f:
        return yaml.safe_load(f)

def test_all_symbols():
    """Test trade on all symbols"""
    print("\n" + "=" * 70)
    print("🧪 TEST TRADING - ALL SYMBOLS")
    print("=" * 70)
    
    config = load_config()
    
    # Initialize MT5 connector
    mt5_config = config.get('mt5', {})
    connector = MT5Connector(
        login=mt5_config.get('login'),
        password=mt5_config.get('password'),
        server=mt5_config.get('server'),
        path=mt5_config.get('path')
    )
    
    if not connector.connect():
        print("❌ Failed to connect to MT5")
        return
    
    print(f"✅ Connected to MT5")
    account_info = connector.get_account_info()
    print(f"   Account: {account_info.get('login')}")
    print(f"   Balance: ${account_info.get('balance'):,.2f}\n")
    
    # Get all symbols
    symbol_config = config.get('symbols', {})
    all_symbols = []
    for symbol_type in ['forex', 'indices', 'commodities', 'crypto']:
        symbols = symbol_config.get(symbol_type, [])
        all_symbols.extend(symbols)
    
    # Filter valid symbols
    valid_symbols = []
    for symbol in all_symbols:
        info = connector.get_symbol_info(symbol)
        if info:
            valid_symbols.append(symbol)
    
    print(f"📊 Testing {len(valid_symbols)} symbols:")
    for symbol in valid_symbols:
        print(f"   • {symbol}")
    
    print("\n" + "=" * 70)
    print("STEP 1: PLACING TEST TRADES")
    print("=" * 70 + "\n")
    
    # Store positions before placing orders
    positions_before = mt5.positions_get()
    tickets_before = {pos.ticket for pos in positions_before} if positions_before else set()
    
    # Place test trades
    test_trades = {}
    
    for symbol in valid_symbols:
        try:
            # Get current price using MT5 directly
            tick = mt5.symbol_info_tick(symbol)
            if not tick:
                print(f"❌ {symbol}: Cannot get tick data")
                continue
            
            current_price = tick.ask
            
            # Calculate tiny lot size (0.01 = micro lot)
            volume = 0.01
            
            # Calculate SL/TP for ~$1 profit target
            symbol_info = connector.get_symbol_info(symbol)
            point = symbol_info.get('point', 0.0001)
            
            # Set conservative targets
            if 'JPY' in symbol:
                pip_distance = 10 * point
            elif any(x in symbol for x in ['XAU', 'XAG', 'BTC', 'ETH']):
                pip_distance = current_price * 0.002
            elif any(x in symbol for x in ['US30', 'US500', 'NAS']):
                pip_distance = current_price * 0.001
            else:
                pip_distance = 10 * point
            
            # Place BUY order
            stop_loss = current_price - (pip_distance * 2)
            take_profit = current_price + pip_distance
            
            print(f"📈 {symbol}: Placing BUY order")
            print(f"   Volume: {volume}")
            print(f"   Entry: {current_price:.5f}")
            print(f"   SL: {stop_loss:.5f}")
            print(f"   TP: {take_profit:.5f}")
            
            result = connector.place_order(
                symbol=symbol,
                order_type='BUY',
                volume=volume,
                price=current_price,
                sl=stop_loss,
                tp=take_profit,
                comment="TEST_TRADE"
            )
            
            if result['success']:
                # Get the new position ticket by comparing positions
                time.sleep(0.5)  # Small delay for position to appear
                positions_after = mt5.positions_get(symbol=symbol)
                
                if positions_after:
                    # Find the newest position
                    new_position = None
                    for pos in positions_after:
                        if pos.ticket not in tickets_before:
                            new_position = pos
                            break
                    
                    if new_position:
                        ticket = new_position.ticket
                        test_trades[symbol] = {
                            'ticket': ticket,
                            'entry_price': current_price,
                            'target_profit': 1.0,
                            'start_time': datetime.now()
                        }
                        tickets_before.add(ticket)
                        print(f"   ✅ Order placed: Ticket #{ticket}\n")
                    else:
                        print(f"   ⚠️  Order placed but ticket not found\n")
                else:
                    print(f"   ⚠️  Order placed but position not found\n")
            else:
                print(f"   ❌ Order failed: {result.get('error')}\n")
            
            # Small delay between orders
            time.sleep(1)
            
        except Exception as e:
            print(f"❌ {symbol}: Error - {e}")
            import traceback
            traceback.print_exc()
            print()
    
    if not test_trades:
        print("❌ No trades were placed successfully")
        connector.disconnect()
        return
    
    print("\n" + "=" * 70)
    print(f"STEP 2: MONITORING {len(test_trades)} POSITIONS")
    print("=" * 70 + "\n")
    print("Waiting for each position to reach $1 profit...")
    print("Press Ctrl+C to stop monitoring\n")
    
    # Monitor positions
    try:
        closed_count = 0
        check_count = 0
        
        while test_trades:
            # Get positions directly from MT5
            all_positions = mt5.positions_get()
            
            for symbol in list(test_trades.keys()):
                trade_info = test_trades[symbol]
                ticket = trade_info['ticket']
                
                # Find position
                position = None
                if all_positions:
                    for pos in all_positions:
                        if pos.ticket == ticket:
                            position = pos
                            break
                
                if not position:
                    # Position already closed (TP/SL hit)
                    print(f"✅ {symbol}: Position closed automatically (TP/SL hit)")
                    closed_count += 1
                    del test_trades[symbol]
                    continue
                
                # Check profit
                profit = position.profit
                
                if profit >= trade_info['target_profit']:
                    print(f"💰 {symbol}: Profit target reached (${profit:.2f})")
                    print(f"   Closing position...")
                    
                    close_result = connector.close_position(ticket)
                    
                    if close_result['success']:
                        print(f"   ✅ Position closed successfully\n")
                        closed_count += 1
                    else:
                        print(f"   ❌ Failed to close: {close_result.get('error')}\n")
                    
                    del test_trades[symbol]
                else:
                    # Show status every 6 checks (30 seconds)
                    if check_count % 6 == 0:
                        print(f"⏳ {symbol}: ${profit:.2f} / ${trade_info['target_profit']:.2f}")
            
            if test_trades:
                check_count += 1
                time.sleep(5)  # Check every 5 seconds
            
    except KeyboardInterrupt:
        print("\n\n⚠️  Monitoring stopped by user")
        print("Closing remaining positions...")
        
        # Close all remaining positions
        for symbol, trade_info in test_trades.items():
            ticket = trade_info['ticket']
            result = connector.close_position(ticket)
            if result['success']:
                print(f"✅ {symbol}: Position closed")
            else:
                print(f"❌ {symbol}: Failed to close")
    
    # Final summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    
    final_account = connector.get_account_info()
    final_balance = final_account.get('balance')
    initial_balance = account_info.get('balance')
    
    print(f"Initial Balance: ${initial_balance:,.2f}")
    print(f"Final Balance: ${final_balance:,.2f}")
    print(f"Change: ${final_balance - initial_balance:,.2f}")
    print(f"Closed Positions: {closed_count}/{len(valid_symbols)}")
    
    # Check remaining open positions
    all_positions = mt5.positions_get()
    test_positions = []
    if all_positions:
        test_positions = [p for p in all_positions if p.comment == 'TEST_TRADE']
    
    if test_positions:
        print(f"\n⚠️  Warning: {len(test_positions)} test positions still open")
        print("   Tickets:", [p.ticket for p in test_positions])
        print("   Close them manually or wait for TP/SL")
    else:
        print("\n✅ All test positions closed")
    
    connector.disconnect()
    print("\n🎉 Test trading complete!")

if __name__ == "__main__":
    test_all_symbols()