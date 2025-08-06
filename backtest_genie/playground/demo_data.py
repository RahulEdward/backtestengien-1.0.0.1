# backtest_genie/playground/demo_data.py

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any
import random

class DemoDataGenerator:
    """Generate demo data for playground"""
    
    def __init__(self):
        self.symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'HINDUNILVR', 
                       'ICICIBANK', 'KOTAKBANK', 'BHARTIARTL', 'ITC', 'SBIN']
        self.base_prices = {
            'RELIANCE': 2500, 'TCS': 3200, 'HDFCBANK': 1600, 'INFY': 1400,
            'HINDUNILVR': 2400, 'ICICIBANK': 900, 'KOTAKBANK': 1800,
            'BHARTIARTL': 800, 'ITC': 450, 'SBIN': 550
        }
        
    def generate_price_data(self, symbol: str, days: int = 252) -> pd.DataFrame:
        """Generate realistic price data"""
        np.random.seed(42)
        
        base_price = self.base_prices.get(symbol, 1000)
        dates = pd.date_range(start=datetime.now() - timedelta(days=days), 
                             periods=days, freq='D')
        
        prices = [base_price]
        volumes = []
        
        for i in range(days - 1):
            # Generate realistic returns with some trends
            daily_return = np.random.normal(0.001, 0.02)  # 0.1% mean, 2% volatility
            
            # Add some momentum
            if i > 0:
                prev_return = (prices[-1] - prices[-2]) / prices[-2]
                daily_return += 0.1 * prev_return
            
            new_price = prices[-1] * (1 + daily_return)
            prices.append(max(new_price, 1.0))
            
            # Generate volume
            base_volume = 1000000
            volume_multiplier = 1 + abs(daily_return) * 5
            volume = int(base_volume * volume_multiplier * random.uniform(0.5, 1.5))
            volumes.append(volume)
        
        # Create OHLC data
        prices = np.array(prices)
        opens = np.roll(prices, 1)
        opens[0] = prices[0]
        
        highs = prices * np.random.uniform(1.0, 1.02, len(prices))
        lows = prices * np.random.uniform(0.98, 1.0, len(prices))
        
        # Ensure OHLC consistency
        highs = np.maximum(highs, np.maximum(opens, prices))
        lows = np.minimum(lows, np.minimum(opens, prices))
        
        return pd.DataFrame({
            'Open': opens,
            'High': highs,
            'Low': lows,
            'Close': prices,
            'Volume': [1000000] + volumes
        }, index=dates)
    
    def generate_portfolio_data(self) -> Dict[str, Any]:
        """Generate demo portfolio data"""
        positions = []
        total_value = 0
        
        for symbol in self.symbols[:6]:  # Use first 6 symbols
            quantity = random.randint(10, 100)
            avg_price = self.base_prices[symbol] * random.uniform(0.95, 1.05)
            current_price = self.base_prices[symbol] * random.uniform(0.98, 1.02)
            
            position_value = quantity * current_price
            pnl = quantity * (current_price - avg_price)
            
            positions.append({
                'symbol': symbol,
                'quantity': quantity,
                'avg_price': avg_price,
                'current_price': current_price,
                'position_value': position_value,
                'pnl': pnl,
                'pnl_pct': (pnl / (quantity * avg_price)) * 100
            })
            
            total_value += position_value
        
        return {
            'total_value': total_value,
            'available_cash': 250000,
            'total_pnl': sum(p['pnl'] for p in positions),
            'positions': positions,
            'positions_count': len(positions)
        }
    
    def generate_orders_data(self) -> List[Dict[str, Any]]:
        """Generate demo orders data"""
        orders = []
        statuses = ['COMPLETE', 'PENDING', 'CANCELLED', 'PARTIAL']
        sides = ['BUY', 'SELL']
        
        for i in range(10):
            symbol = random.choice(self.symbols)
            order = {
                'order_id': f'ORD{i+1:03d}',
                'symbol': symbol,
                'side': random.choice(sides),
                'quantity': random.randint(10, 100),
                'price': self.base_prices[symbol] * random.uniform(0.98, 1.02),
                'status': random.choice(statuses),
                'timestamp': (datetime.now() - timedelta(hours=random.randint(0, 24))).isoformat(),
                'filled_quantity': random.randint(0, 100) if random.choice(statuses) == 'PARTIAL' else None
            }
            orders.append(order)
        
        return orders
    
    def generate_risk_metrics(self) -> Dict[str, Any]:
        """Generate demo risk metrics"""
        return {
            'portfolio_var_95': 2.5,
            'portfolio_var_99': 4.2,
            'max_drawdown': -8.5,
            'sharpe_ratio': 1.45,
            'sortino_ratio': 1.82,
            'calmar_ratio': 0.95,
            'beta': 1.12,
            'alpha': 0.08,
            'volatility': 18.5,
            'risk_score': 'MEDIUM'
        }
    
    def generate_market_data(self) -> Dict[str, Any]:
        """Generate demo market data"""
        return {
            'nifty50': {
                'value': 19500 + random.uniform(-200, 200),
                'change': random.uniform(-150, 150),
                'change_pct': random.uniform(-1.5, 1.5)
            },
            'sensex': {
                'value': 65800 + random.uniform(-500, 500),
                'change': random.uniform(-400, 400),
                'change_pct': random.uniform(-1.2, 1.2)
            },
            'top_gainers': [
                {'symbol': 'RELIANCE', 'change_pct': 3.2},
                {'symbol': 'TCS', 'change_pct': 2.8},
                {'symbol': 'HDFCBANK', 'change_pct': 2.1}
            ],
            'top_losers': [
                {'symbol': 'ICICIBANK', 'change_pct': -1.8},
                {'symbol': 'KOTAKBANK', 'change_pct': -1.5},
                {'symbol': 'BHARTIARTL', 'change_pct': -1.2}
            ]
        }