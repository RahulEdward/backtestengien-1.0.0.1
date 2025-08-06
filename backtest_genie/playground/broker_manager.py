# backtest_genie/playground/broker_manager.py

import asyncio
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

class BrokerStatus(Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    ERROR = "error"

@dataclass
class BrokerConfig:
    name: str
    api_key: str
    api_secret: str
    base_url: str
    is_live: bool = False
    timeout: int = 30

@dataclass
class MarketData:
    symbol: str
    last_price: float
    bid_price: float
    ask_price: float
    volume: int
    change: float
    change_pct: float
    timestamp: datetime

class ProfessionalBrokerManager:
    """Professional-grade broker connection manager"""
    
    def __init__(self):
        self.brokers = {}
        self.connections = {}
        self.market_data = {}
        self.is_live_mode = False
        self.data_feeds = {}
        
    async def initialize_brokers(self):
        """Initialize all broker connections"""
        broker_configs = [
            BrokerConfig("Zerodha", "demo_key", "demo_secret", "https://api.kite.trade"),
            BrokerConfig("Upstox", "demo_key", "demo_secret", "https://api.upstox.com"),
            BrokerConfig("Angel Broking", "demo_key", "demo_secret", "https://apiconnect.angelbroking.com"),
            BrokerConfig("IIFL", "demo_key", "demo_secret", "https://ttblaze.iifl.com"),
            BrokerConfig("Interactive Brokers", "demo_key", "demo_secret", "https://api.ibkr.com")
        ]
        
        for config in broker_configs:
            try:
                await self.connect_broker(config)
                logger.info(f"✅ {config.name} connection established")
            except Exception as e:
                logger.error(f"❌ Failed to connect to {config.name}: {e}")
    
    async def connect_broker(self, config: BrokerConfig):
        """Connect to a specific broker"""
        self.connections[config.name] = {
            'status': BrokerStatus.CONNECTING,
            'config': config,
            'last_ping': datetime.now(),
            'orders_today': 0,
            'positions': [],
            'balance': 1000000.0  # Demo balance
        }
        
        # Simulate connection delay
        await asyncio.sleep(1)
        
        # In real implementation, this would establish actual broker connection
        self.connections[config.name]['status'] = BrokerStatus.CONNECTED
        
        # Start market data feed
        asyncio.create_task(self.start_market_feed(config.name))
    
    async def start_market_feed(self, broker_name: str):
        """Start real-time market data feed"""
        symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'ICICIBANK', 
                  'HINDUNILVR', 'KOTAKBANK', 'BHARTIARTL', 'ITC', 'SBIN']
        
        base_prices = {
            'RELIANCE': 2500, 'TCS': 3200, 'HDFCBANK': 1600, 'INFY': 1400,
            'HINDUNILVR': 2400, 'ICICIBANK': 900, 'KOTAKBANK': 1800,
            'BHARTIARTL': 800, 'ITC': 450, 'SBIN': 550
        }
        
        while self.connections.get(broker_name, {}).get('status') == BrokerStatus.CONNECTED:
            for symbol in symbols:
                # Simulate real-time price movement
                base_price = base_prices[symbol]
                price_change = np.random.normal(0, 0.01)  # 1% volatility
                new_price = base_price * (1 + price_change)
                
                market_data = MarketData(
                    symbol=symbol,
                    last_price=round(new_price, 2),
                    bid_price=round(new_price * 0.999, 2),
                    ask_price=round(new_price * 1.001, 2),
                    volume=np.random.randint(10000, 100000),
                    change=round((new_price - base_price), 2),
                    change_pct=round(price_change * 100, 2),
                    timestamp=datetime.now()
                )
                
                if broker_name not in self.market_data:
                    self.market_data[broker_name] = {}
                
                self.market_data[broker_name][symbol] = market_data
                base_prices[symbol] = new_price  # Update base for next iteration
            
            await asyncio.sleep(1)  # Update every second
    
    def get_broker_status(self) -> Dict[str, Any]:
        """Get status of all broker connections"""
        status = {}
        for name, conn in self.connections.items():
            status[name] = {
                'status': conn['status'].value,
                'last_ping': conn['last_ping'].isoformat(),
                'orders_today': conn['orders_today'],
                'positions_count': len(conn['positions']),
                'balance': conn['balance']
            }
        return status
    
    def get_market_data(self, broker_name: str = None) -> Dict[str, Any]:
        """Get latest market data"""
        if broker_name:
            return self.market_data.get(broker_name, {})
        
        # Return data from first available broker
        for broker, data in self.market_data.items():
            if data:
                return data
        return {}
    
    async def place_order(self, broker_name: str, symbol: str, side: str, 
                         quantity: int, order_type: str = "MARKET", 
                         price: float = None) -> Dict[str, Any]:
        """Place an order through specified broker"""
        
        if broker_name not in self.connections:
            raise ValueError(f"Broker {broker_name} not connected")
        
        if self.connections[broker_name]['status'] != BrokerStatus.CONNECTED:
            raise ValueError(f"Broker {broker_name} not available")
        
        # Generate order ID
        order_id = f"{broker_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{np.random.randint(1000, 9999)}"
        
        # Simulate order placement
        order = {
            'order_id': order_id,
            'broker': broker_name,
            'symbol': symbol,
            'side': side,
            'quantity': quantity,
            'order_type': order_type,
            'price': price,
            'status': 'PLACED',
            'timestamp': datetime.now().isoformat(),
            'filled_quantity': 0
        }
        
        # Update broker stats
        self.connections[broker_name]['orders_today'] += 1
        
        # Simulate order execution after delay
        asyncio.create_task(self.simulate_order_execution(order))
        
        logger.info(f"📋 Order placed: {order_id} - {side} {quantity} {symbol}")
        return order
    
    async def simulate_order_execution(self, order: Dict[str, Any]):
        """Simulate order execution"""
        await asyncio.sleep(np.random.uniform(0.1, 2.0))  # Random execution delay
        
        # Simulate partial or full fill
        fill_probability = 0.95
        if np.random.random() < fill_probability:
            order['status'] = 'EXECUTED'
            order['filled_quantity'] = order['quantity']
            order['execution_time'] = datetime.now().isoformat()
            
            # Get current market price
            market_data = self.get_market_data(order['broker'])
            if order['symbol'] in market_data:
                order['execution_price'] = market_data[order['symbol']].last_price
            
            logger.info(f"✅ Order executed: {order['order_id']}")
        else:
            order['status'] = 'REJECTED'
            order['rejection_reason'] = 'Insufficient liquidity'
            logger.warning(f"❌ Order rejected: {order['order_id']}")
    
    def get_portfolio_summary(self, broker_name: str = None) -> Dict[str, Any]:
        """Get portfolio summary"""
        if broker_name and broker_name in self.connections:
            conn = self.connections[broker_name]
            return {
                'broker': broker_name,
                'balance': conn['balance'],
                'positions': len(conn['positions']),
                'orders_today': conn['orders_today'],
                'pnl': np.random.uniform(-5000, 15000),  # Simulated P&L
                'margin_used': conn['balance'] * 0.3
            }
        
        # Aggregate across all brokers
        total_balance = sum(conn['balance'] for conn in self.connections.values())
        total_positions = sum(len(conn['positions']) for conn in self.connections.values())
        total_orders = sum(conn['orders_today'] for conn in self.connections.values())
        
        return {
            'total_balance': total_balance,
            'total_positions': total_positions,
            'total_orders_today': total_orders,
            'total_pnl': np.random.uniform(-10000, 30000),
            'brokers_connected': len([c for c in self.connections.values() 
                                    if c['status'] == BrokerStatus.CONNECTED])
        }
    
    def set_live_mode(self, is_live: bool):
        """Switch between demo and live trading mode"""
        self.is_live_mode = is_live
        
        for broker_name, conn in self.connections.items():
            conn['config'].is_live = is_live
            
        mode_text = "LIVE TRADING" if is_live else "DEMO"
        logger.warning(f"🔄 Switched to {mode_text} mode")
    
    async def health_check(self):
        """Perform health check on all connections"""
        for broker_name, conn in self.connections.items():
            try:
                # Simulate ping
                await asyncio.sleep(0.1)
                conn['last_ping'] = datetime.now()
                
                # Check if connection is stale
                if datetime.now() - conn['last_ping'] > timedelta(minutes=5):
                    conn['status'] = BrokerStatus.ERROR
                    logger.error(f"❌ {broker_name} connection timeout")
                
            except Exception as e:
                conn['status'] = BrokerStatus.ERROR
                logger.error(f"❌ {broker_name} health check failed: {e}")

# Global broker manager instance
broker_manager = ProfessionalBrokerManager()