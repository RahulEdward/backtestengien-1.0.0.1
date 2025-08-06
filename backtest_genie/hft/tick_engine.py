"""
Tick-by-tick data processing engine for HFT backtesting.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union, Deque
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from collections import deque, defaultdict
from enum import Enum
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)


class TickType(Enum):
    """Types of tick data."""
    TRADE = "trade"
    BID = "bid"
    ASK = "ask"
    DEPTH = "depth"
    INDEX = "index"


@dataclass
class TickData:
    """Represents a single tick of market data."""
    symbol: str
    timestamp: datetime
    tick_type: TickType
    price: float
    quantity: int
    bid_price: float = 0.0
    ask_price: float = 0.0
    bid_quantity: int = 0
    ask_quantity: int = 0
    last_trade_price: float = 0.0
    last_trade_quantity: int = 0
    volume: int = 0
    open_interest: int = 0
    
    def __post_init__(self):
        """Validate tick data."""
        if self.price <= 0:
            raise ValueError("Price must be positive")
        if self.quantity < 0:
            raise ValueError("Quantity cannot be negative")


@dataclass
class MarketDepth:
    """Represents market depth (Level 2 data)."""
    symbol: str
    timestamp: datetime
    bids: List[Tuple[float, int]] = field(default_factory=list)  # (price, quantity)
    asks: List[Tuple[float, int]] = field(default_factory=list)  # (price, quantity)
    
    def get_best_bid(self) -> Optional[Tuple[float, int]]:
        """Get best bid price and quantity."""
        return self.bids[0] if self.bids else None
    
    def get_best_ask(self) -> Optional[Tuple[float, int]]:
        """Get best ask price and quantity."""
        return self.asks[0] if self.asks else None
    
    def get_spread(self) -> float:
        """Get bid-ask spread."""
        best_bid = self.get_best_bid()
        best_ask = self.get_best_ask()
        
        if best_bid and best_ask:
            return best_ask[0] - best_bid[0]
        return 0.0
    
    def get_mid_price(self) -> float:
        """Get mid price."""
        best_bid = self.get_best_bid()
        best_ask = self.get_best_ask()
        
        if best_bid and best_ask:
            return (best_bid[0] + best_ask[0]) / 2
        return 0.0


class OrderBook:
    """Order book implementation for market microstructure simulation."""
    
    def __init__(self, symbol: str, max_depth: int = 10):
        self.symbol = symbol
        self.max_depth = max_depth
        self.bids: Dict[float, int] = {}  # price -> quantity
        self.asks: Dict[float, int] = {}  # price -> quantity
        self.last_update: Optional[datetime] = None
        
    def update_bid(self, price: float, quantity: int):
        """Update bid side of order book."""
        if quantity == 0:
            self.bids.pop(price, None)
        else:
            self.bids[price] = quantity
        
        # Keep only top levels
        if len(self.bids) > self.max_depth:
            sorted_bids = sorted(self.bids.keys(), reverse=True)
            for price in sorted_bids[self.max_depth:]:
                del self.bids[price]
    
    def update_ask(self, price: float, quantity: int):
        """Update ask side of order book."""
        if quantity == 0:
            self.asks.pop(price, None)
        else:
            self.asks[price] = quantity
        
        # Keep only top levels
        if len(self.asks) > self.max_depth:
            sorted_asks = sorted(self.asks.keys())
            for price in sorted_asks[self.max_depth:]:
                del self.asks[price]
    
    def get_market_depth(self, timestamp: datetime) -> MarketDepth:
        """Get current market depth."""
        sorted_bids = [(price, qty) for price, qty in 
                      sorted(self.bids.items(), reverse=True)]
        sorted_asks = [(price, qty) for price, qty in 
                      sorted(self.asks.items())]
        
        return MarketDepth(
            symbol=self.symbol,
            timestamp=timestamp,
            bids=sorted_bids,
            asks=sorted_asks
        )
    
    def get_best_prices(self) -> Tuple[Optional[float], Optional[float]]:
        """Get best bid and ask prices."""
        best_bid = max(self.bids.keys()) if self.bids else None
        best_ask = min(self.asks.keys()) if self.asks else None
        return best_bid, best_ask
    
    def get_volume_at_price(self, price: float, side: str) -> int:
        """Get volume available at a specific price level."""
        if side.lower() == 'bid':
            return self.bids.get(price, 0)
        else:
            return self.asks.get(price, 0)


class TickProcessor:
    """Process and aggregate tick data."""
    
    def __init__(self):
        self.tick_buffer: Deque[TickData] = deque(maxlen=10000)
        self.ohlcv_cache: Dict[str, Dict] = defaultdict(dict)
        self.volume_profile: Dict[str, Dict[float, int]] = defaultdict(dict)
        
    def add_tick(self, tick: TickData):
        """Add a tick to the processor."""
        self.tick_buffer.append(tick)
        self._update_ohlcv(tick)
        self._update_volume_profile(tick)
    
    def _update_ohlcv(self, tick: TickData):
        """Update OHLCV data from tick."""
        symbol = tick.symbol
        minute_key = tick.timestamp.replace(second=0, microsecond=0)
        
        if symbol not in self.ohlcv_cache:
            self.ohlcv_cache[symbol] = {}
        
        if minute_key not in self.ohlcv_cache[symbol]:
            self.ohlcv_cache[symbol][minute_key] = {
                'open': tick.price,
                'high': tick.price,
                'low': tick.price,
                'close': tick.price,
                'volume': 0,
                'tick_count': 0
            }
        
        bar = self.ohlcv_cache[symbol][minute_key]
        bar['high'] = max(bar['high'], tick.price)
        bar['low'] = min(bar['low'], tick.price)
        bar['close'] = tick.price
        bar['volume'] += tick.quantity
        bar['tick_count'] += 1
    
    def _update_volume_profile(self, tick: TickData):
        """Update volume profile."""
        symbol = tick.symbol
        price_level = round(tick.price, 2)  # Round to nearest paisa
        
        if symbol not in self.volume_profile:
            self.volume_profile[symbol] = {}
        
        if price_level not in self.volume_profile[symbol]:
            self.volume_profile[symbol][price_level] = 0
        
        self.volume_profile[symbol][price_level] += tick.quantity
    
    def get_ohlcv_dataframe(self, symbol: str, 
                           start_time: datetime = None,
                           end_time: datetime = None) -> pd.DataFrame:
        """Get OHLCV data as DataFrame."""
        if symbol not in self.ohlcv_cache:
            return pd.DataFrame()
        
        data = []
        for timestamp, bar in self.ohlcv_cache[symbol].items():
            if start_time and timestamp < start_time:
                continue
            if end_time and timestamp > end_time:
                continue
            
            data.append({
                'timestamp': timestamp,
                'open': bar['open'],
                'high': bar['high'],
                'low': bar['low'],
                'close': bar['close'],
                'volume': bar['volume'],
                'tick_count': bar['tick_count']
            })
        
        df = pd.DataFrame(data)
        if not df.empty:
            df.set_index('timestamp', inplace=True)
            df.sort_index(inplace=True)
        
        return df
    
    def get_volume_profile(self, symbol: str) -> pd.DataFrame:
        """Get volume profile as DataFrame."""
        if symbol not in self.volume_profile:
            return pd.DataFrame()
        
        data = [{'price': price, 'volume': volume} 
                for price, volume in self.volume_profile[symbol].items()]
        
        df = pd.DataFrame(data)
        if not df.empty:
            df.sort_values('price', inplace=True)
        
        return df
    
    def calculate_vwap(self, symbol: str, 
                      start_time: datetime = None,
                      end_time: datetime = None) -> float:
        """Calculate Volume Weighted Average Price."""
        ticks = [tick for tick in self.tick_buffer 
                if tick.symbol == symbol and tick.tick_type == TickType.TRADE]
        
        if start_time:
            ticks = [tick for tick in ticks if tick.timestamp >= start_time]
        if end_time:
            ticks = [tick for tick in ticks if tick.timestamp <= end_time]
        
        if not ticks:
            return 0.0
        
        total_value = sum(tick.price * tick.quantity for tick in ticks)
        total_volume = sum(tick.quantity for tick in ticks)
        
        return total_value / total_volume if total_volume > 0 else 0.0
    
    def calculate_twap(self, symbol: str,
                      start_time: datetime = None,
                      end_time: datetime = None) -> float:
        """Calculate Time Weighted Average Price."""
        ticks = [tick for tick in self.tick_buffer 
                if tick.symbol == symbol and tick.tick_type == TickType.TRADE]
        
        if start_time:
            ticks = [tick for tick in ticks if tick.timestamp >= start_time]
        if end_time:
            ticks = [tick for tick in ticks if tick.timestamp <= end_time]
        
        if not ticks:
            return 0.0
        
        # Simple TWAP - average of all trade prices
        return sum(tick.price for tick in ticks) / len(ticks)


class TickEngine:
    """Main tick processing engine for HFT backtesting."""
    
    def __init__(self, symbols: List[str]):
        self.symbols = symbols
        self.order_books: Dict[str, OrderBook] = {}
        self.tick_processor = TickProcessor()
        self.current_time: Optional[datetime] = None
        self.is_running = False
        self.tick_callbacks: List = []
        
        # Initialize order books
        for symbol in symbols:
            self.order_books[symbol] = OrderBook(symbol)
    
    def add_tick_callback(self, callback):
        """Add callback function to be called on each tick."""
        self.tick_callbacks.append(callback)
    
    def process_tick(self, tick: TickData):
        """Process a single tick."""
        self.current_time = tick.timestamp
        
        # Update order book
        if tick.symbol in self.order_books:
            order_book = self.order_books[tick.symbol]
            
            if tick.tick_type == TickType.BID and tick.bid_price > 0:
                order_book.update_bid(tick.bid_price, tick.bid_quantity)
            elif tick.tick_type == TickType.ASK and tick.ask_price > 0:
                order_book.update_ask(tick.ask_price, tick.ask_quantity)
        
        # Add to processor
        self.tick_processor.add_tick(tick)
        
        # Call callbacks
        for callback in self.tick_callbacks:
            try:
                callback(tick)
            except Exception as e:
                logger.error(f"Error in tick callback: {e}")
    
    def process_tick_stream(self, tick_stream: List[TickData]):
        """Process a stream of ticks."""
        self.is_running = True
        
        try:
            for tick in sorted(tick_stream, key=lambda x: x.timestamp):
                if not self.is_running:
                    break
                self.process_tick(tick)
        finally:
            self.is_running = False
    
    async def process_tick_stream_async(self, tick_stream: List[TickData]):
        """Process tick stream asynchronously."""
        self.is_running = True
        
        try:
            for tick in sorted(tick_stream, key=lambda x: x.timestamp):
                if not self.is_running:
                    break
                
                self.process_tick(tick)
                await asyncio.sleep(0)  # Yield control
        finally:
            self.is_running = False
    
    def get_order_book(self, symbol: str) -> Optional[OrderBook]:
        """Get order book for a symbol."""
        return self.order_books.get(symbol)
    
    def get_market_depth(self, symbol: str) -> Optional[MarketDepth]:
        """Get current market depth for a symbol."""
        order_book = self.get_order_book(symbol)
        if order_book and self.current_time:
            return order_book.get_market_depth(self.current_time)
        return None
    
    def get_best_prices(self, symbol: str) -> Tuple[Optional[float], Optional[float]]:
        """Get best bid and ask prices."""
        order_book = self.get_order_book(symbol)
        if order_book:
            return order_book.get_best_prices()
        return None, None
    
    def get_ohlcv_data(self, symbol: str, 
                      start_time: datetime = None,
                      end_time: datetime = None) -> pd.DataFrame:
        """Get OHLCV data for a symbol."""
        return self.tick_processor.get_ohlcv_dataframe(symbol, start_time, end_time)
    
    def calculate_indicators(self, symbol: str) -> Dict[str, float]:
        """Calculate real-time indicators."""
        current_time = self.current_time
        if not current_time:
            return {}
        
        # Calculate for last 30 minutes
        start_time = current_time - timedelta(minutes=30)
        
        vwap = self.tick_processor.calculate_vwap(symbol, start_time, current_time)
        twap = self.tick_processor.calculate_twap(symbol, start_time, current_time)
        
        # Get recent ticks for volatility calculation
        recent_ticks = [tick for tick in self.tick_processor.tick_buffer
                       if (tick.symbol == symbol and 
                           tick.timestamp >= start_time and
                           tick.tick_type == TickType.TRADE)]
        
        if len(recent_ticks) > 1:
            prices = [tick.price for tick in recent_ticks]
            returns = np.diff(np.log(prices))
            volatility = np.std(returns) * np.sqrt(len(returns))
        else:
            volatility = 0.0
        
        return {
            'vwap': vwap,
            'twap': twap,
            'volatility': volatility,
            'tick_count': len(recent_ticks)
        }
    
    def stop(self):
        """Stop the tick engine."""
        self.is_running = False


# Utility functions for tick data generation and testing
class TickDataGenerator:
    """Generate synthetic tick data for testing."""
    
    @staticmethod
    def generate_random_ticks(symbol: str, start_time: datetime, 
                            end_time: datetime, initial_price: float = 100.0,
                            tick_frequency: int = 1000) -> List[TickData]:
        """Generate random tick data."""
        ticks = []
        current_time = start_time
        current_price = initial_price
        
        time_delta = timedelta(milliseconds=tick_frequency)
        
        while current_time <= end_time:
            # Random price movement
            price_change = np.random.normal(0, 0.001) * current_price
            current_price = max(current_price + price_change, 0.01)
            
            # Random quantity
            quantity = np.random.randint(1, 1000)
            
            tick = TickData(
                symbol=symbol,
                timestamp=current_time,
                tick_type=TickType.TRADE,
                price=round(current_price, 2),
                quantity=quantity,
                last_trade_price=round(current_price, 2),
                last_trade_quantity=quantity
            )
            
            ticks.append(tick)
            current_time += time_delta
        
        return ticks
    
    @staticmethod
    def generate_order_book_ticks(symbol: str, start_time: datetime,
                                end_time: datetime, initial_price: float = 100.0,
                                spread: float = 0.05) -> List[TickData]:
        """Generate order book update ticks."""
        ticks = []
        current_time = start_time
        current_price = initial_price
        
        time_delta = timedelta(milliseconds=100)
        
        while current_time <= end_time:
            # Generate bid tick
            bid_price = current_price - spread/2
            bid_quantity = np.random.randint(100, 5000)
            
            bid_tick = TickData(
                symbol=symbol,
                timestamp=current_time,
                tick_type=TickType.BID,
                price=bid_price,
                quantity=bid_quantity,
                bid_price=bid_price,
                bid_quantity=bid_quantity
            )
            ticks.append(bid_tick)
            
            # Generate ask tick
            ask_price = current_price + spread/2
            ask_quantity = np.random.randint(100, 5000)
            
            ask_tick = TickData(
                symbol=symbol,
                timestamp=current_time + timedelta(milliseconds=10),
                tick_type=TickType.ASK,
                price=ask_price,
                quantity=ask_quantity,
                ask_price=ask_price,
                ask_quantity=ask_quantity
            )
            ticks.append(ask_tick)
            
            # Small price movement
            current_price += np.random.normal(0, 0.01)
            current_time += time_delta
        
        return ticks


# Example usage and testing
if __name__ == "__main__":
    # Create tick engine
    engine = TickEngine(["RELIANCE", "TCS"])
    
    # Generate sample data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=1)
    
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, end_time, 2500.0)
    
    # Add callback to monitor ticks
    def tick_callback(tick):
        if len(engine.tick_processor.tick_buffer) % 100 == 0:
            indicators = engine.calculate_indicators(tick.symbol)
            print(f"Processed {len(engine.tick_processor.tick_buffer)} ticks")
            print(f"VWAP: {indicators.get('vwap', 0):.2f}")
    
    engine.add_tick_callback(tick_callback)
    
    # Process ticks
    print("Processing tick stream...")
    engine.process_tick_stream(ticks)
    
    # Get OHLCV data
    ohlcv = engine.get_ohlcv_data("RELIANCE")
    print(f"\nGenerated {len(ohlcv)} minute bars")
    print(ohlcv.head())