"""
Trading session handler for pre-market, regular, and post-market sessions.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, date
from enum import Enum
import logging
import pytz

logger = logging.getLogger(__name__)


class SessionType(Enum):
    """Trading session types."""
    PRE_MARKET = "pre_market"
    REGULAR = "regular"
    POST_MARKET = "post_market"
    CLOSED = "closed"


class MarketStatus(Enum):
    """Market status."""
    OPEN = "open"
    CLOSED = "closed"
    PRE_OPEN = "pre_open"
    CLOSING = "closing"


@dataclass
class MarketHours:
    """Market hours configuration."""
    pre_market_start: time
    pre_market_end: time
    regular_start: time
    regular_end: time
    post_market_start: time
    post_market_end: time
    timezone: str = "Asia/Kolkata"
    
    def __post_init__(self):
        self.tz = pytz.timezone(self.timezone)


@dataclass
class SessionStats:
    """Statistics for a trading session."""
    session_type: SessionType
    start_time: datetime
    end_time: datetime
    volume: int = 0
    trades: int = 0
    high: float = 0.0
    low: float = float('inf')
    open_price: float = 0.0
    close_price: float = 0.0
    vwap: float = 0.0
    
    def update_stats(self, price: float, quantity: int):
        """Update session statistics with new trade."""
        if self.open_price == 0.0:
            self.open_price = price
        
        self.close_price = price
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.volume += quantity
        self.trades += 1
        
        # Update VWAP
        total_value = self.vwap * (self.volume - quantity) + price * quantity
        self.vwap = total_value / self.volume if self.volume > 0 else price


class TradingSessionHandler:
    """Main handler for trading sessions."""
    
    # NSE market hours
    NSE_HOURS = MarketHours(
        pre_market_start=time(9, 0),    # 9:00 AM
        pre_market_end=time(9, 15),     # 9:15 AM
        regular_start=time(9, 15),      # 9:15 AM
        regular_end=time(15, 30),       # 3:30 PM
        post_market_start=time(15, 40), # 3:40 PM
        post_market_end=time(16, 0),    # 4:00 PM
        timezone="Asia/Kolkata"
    )
    
    # BSE market hours (similar to NSE)
    BSE_HOURS = MarketHours(
        pre_market_start=time(9, 0),
        pre_market_end=time(9, 15),
        regular_start=time(9, 15),
        regular_end=time(15, 30),
        post_market_start=time(15, 40),
        post_market_end=time(16, 0),
        timezone="Asia/Kolkata"
    )
    
    def __init__(self, market_hours: MarketHours = None):
        self.market_hours = market_hours or self.NSE_HOURS
        self.session_stats: Dict[str, Dict[SessionType, SessionStats]] = {}
        self.current_session: Optional[SessionType] = None
        self.market_status = MarketStatus.CLOSED
        
        # Holiday calendar (simplified - in practice would use actual calendar)
        self.holidays = set()
        
    def get_session_type(self, timestamp: datetime) -> SessionType:
        """Get session type for a given timestamp."""
        
        # Convert to market timezone
        if timestamp.tzinfo is None:
            timestamp = self.market_hours.tz.localize(timestamp)
        else:
            timestamp = timestamp.astimezone(self.market_hours.tz)
        
        # Check if it's a holiday or weekend
        if self._is_market_closed_day(timestamp.date()):
            return SessionType.CLOSED
        
        current_time = timestamp.time()
        
        if (self.market_hours.pre_market_start <= current_time < 
            self.market_hours.pre_market_end):
            return SessionType.PRE_MARKET
        elif (self.market_hours.regular_start <= current_time < 
              self.market_hours.regular_end):
            return SessionType.REGULAR
        elif (self.market_hours.post_market_start <= current_time < 
              self.market_hours.post_market_end):
            return SessionType.POST_MARKET
        else:
            return SessionType.CLOSED
    
    def _is_market_closed_day(self, check_date: date) -> bool:
        """Check if market is closed on a given date."""
        
        # Weekend check
        if check_date.weekday() >= 5:  # Saturday = 5, Sunday = 6
            return True
        
        # Holiday check
        if check_date in self.holidays:
            return True
        
        return False
    
    def is_market_open(self, timestamp: datetime) -> bool:
        """Check if market is open at given timestamp."""
        session = self.get_session_type(timestamp)
        return session in [SessionType.PRE_MARKET, SessionType.REGULAR, 
                          SessionType.POST_MARKET]
    
    def get_next_market_open(self, timestamp: datetime) -> datetime:
        """Get next market open time."""
        
        current_date = timestamp.date()
        
        # Try today first
        if not self._is_market_closed_day(current_date):
            market_open = datetime.combine(
                current_date, self.market_hours.pre_market_start
            )
            market_open = self.market_hours.tz.localize(market_open)
            
            if timestamp < market_open:
                return market_open
        
        # Try next business day
        next_date = current_date + timedelta(days=1)
        while self._is_market_closed_day(next_date):
            next_date += timedelta(days=1)
        
        next_open = datetime.combine(next_date, self.market_hours.pre_market_start)
        return self.market_hours.tz.localize(next_open)
    
    def get_session_stats(self, symbol: str, 
                         session_type: SessionType) -> Optional[SessionStats]:
        """Get statistics for a specific session."""
        
        if symbol in self.session_stats:
            return self.session_stats[symbol].get(session_type)
        
        return None
    
    def update_session_stats(self, symbol: str, timestamp: datetime,
                           price: float, quantity: int):
        """Update session statistics with new trade data."""
        
        session_type = self.get_session_type(timestamp)
        
        if session_type == SessionType.CLOSED:
            return
        
        if symbol not in self.session_stats:
            self.session_stats[symbol] = {}
        
        if session_type not in self.session_stats[symbol]:
            # Create new session stats
            session_start = self._get_session_start_time(timestamp, session_type)
            session_end = self._get_session_end_time(timestamp, session_type)
            
            self.session_stats[symbol][session_type] = SessionStats(
                session_type=session_type,
                start_time=session_start,
                end_time=session_end
            )
        
        # Update stats
        self.session_stats[symbol][session_type].update_stats(price, quantity)
    
    def _get_session_start_time(self, timestamp: datetime, 
                              session_type: SessionType) -> datetime:
        """Get session start time."""
        
        date_part = timestamp.date()
        
        if session_type == SessionType.PRE_MARKET:
            time_part = self.market_hours.pre_market_start
        elif session_type == SessionType.REGULAR:
            time_part = self.market_hours.regular_start
        elif session_type == SessionType.POST_MARKET:
            time_part = self.market_hours.post_market_start
        else:
            time_part = time(0, 0)
        
        session_start = datetime.combine(date_part, time_part)
        return self.market_hours.tz.localize(session_start)
    
    def _get_session_end_time(self, timestamp: datetime, 
                            session_type: SessionType) -> datetime:
        """Get session end time."""
        
        date_part = timestamp.date()
        
        if session_type == SessionType.PRE_MARKET:
            time_part = self.market_hours.pre_market_end
        elif session_type == SessionType.REGULAR:
            time_part = self.market_hours.regular_end
        elif session_type == SessionType.POST_MARKET:
            time_part = self.market_hours.post_market_end
        else:
            time_part = time(23, 59)
        
        session_end = datetime.combine(date_part, time_part)
        return self.market_hours.tz.localize(session_end)
    
    def get_session_summary(self, symbol: str, date: date) -> Dict[SessionType, Dict]:
        """Get summary of all sessions for a symbol on a given date."""
        
        summary = {}
        
        if symbol in self.session_stats:
            for session_type, stats in self.session_stats[symbol].items():
                if stats.start_time.date() == date:
                    summary[session_type] = {
                        'open': stats.open_price,
                        'high': stats.high,
                        'low': stats.low,
                        'close': stats.close_price,
                        'volume': stats.volume,
                        'trades': stats.trades,
                        'vwap': stats.vwap
                    }
        
        return summary
    
    def add_holiday(self, holiday_date: date):
        """Add a holiday to the calendar."""
        self.holidays.add(holiday_date)
    
    def remove_holiday(self, holiday_date: date):
        """Remove a holiday from the calendar."""
        self.holidays.discard(holiday_date)


class PreMarketHandler:
    """Handler for pre-market session specifics."""
    
    def __init__(self, session_handler: TradingSessionHandler):
        self.session_handler = session_handler
        self.opening_range_data: Dict[str, Dict] = {}
    
    def process_pre_market_tick(self, symbol: str, timestamp: datetime,
                              price: float, quantity: int):
        """Process pre-market tick data."""
        
        if symbol not in self.opening_range_data:
            self.opening_range_data[symbol] = {
                'high': price,
                'low': price,
                'volume': 0,
                'trades': 0,
                'first_price': price,
                'last_price': price
            }
        
        data = self.opening_range_data[symbol]
        data['high'] = max(data['high'], price)
        data['low'] = min(data['low'], price)
        data['volume'] += quantity
        data['trades'] += 1
        data['last_price'] = price
        
        # Update session stats
        self.session_handler.update_session_stats(symbol, timestamp, price, quantity)
    
    def get_opening_range(self, symbol: str) -> Optional[Dict]:
        """Get opening range data for a symbol."""
        return self.opening_range_data.get(symbol)
    
    def calculate_opening_indicators(self, symbol: str) -> Dict[str, float]:
        """Calculate opening indicators from pre-market data."""
        
        if symbol not in self.opening_range_data:
            return {}
        
        data = self.opening_range_data[symbol]
        
        # Opening range
        opening_range = data['high'] - data['low']
        range_percentage = (opening_range / data['first_price']) * 100 if data['first_price'] > 0 else 0
        
        # Gap from previous close (would need previous close data)
        # gap = data['first_price'] - previous_close
        
        # Volume indicators
        avg_trade_size = data['volume'] / max(data['trades'], 1)
        
        return {
            'opening_range': opening_range,
            'range_percentage': range_percentage,
            'pre_market_high': data['high'],
            'pre_market_low': data['low'],
            'pre_market_volume': data['volume'],
            'avg_trade_size': avg_trade_size,
            'opening_price': data['first_price'],
            'pre_market_close': data['last_price']
        }


class PostMarketHandler:
    """Handler for post-market session specifics."""
    
    def __init__(self, session_handler: TradingSessionHandler):
        self.session_handler = session_handler
        self.closing_auction_data: Dict[str, Dict] = {}
    
    def process_post_market_tick(self, symbol: str, timestamp: datetime,
                               price: float, quantity: int):
        """Process post-market tick data."""
        
        if symbol not in self.closing_auction_data:
            self.closing_auction_data[symbol] = {
                'closing_price': price,
                'total_volume': 0,
                'total_trades': 0,
                'price_changes': []
            }
        
        data = self.closing_auction_data[symbol]
        
        # Track price changes
        if data['price_changes']:
            last_price = data['price_changes'][-1]
            price_change = price - last_price
            data['price_changes'].append(price)
        else:
            data['price_changes'].append(price)
        
        data['total_volume'] += quantity
        data['total_trades'] += 1
        data['closing_price'] = price
        
        # Update session stats
        self.session_handler.update_session_stats(symbol, timestamp, price, quantity)
    
    def get_closing_auction_data(self, symbol: str) -> Optional[Dict]:
        """Get closing auction data for a symbol."""
        return self.closing_auction_data.get(symbol)
    
    def calculate_closing_indicators(self, symbol: str) -> Dict[str, float]:
        """Calculate closing indicators from post-market data."""
        
        if symbol not in self.closing_auction_data:
            return {}
        
        data = self.closing_auction_data[symbol]
        
        # Price volatility in closing session
        if len(data['price_changes']) > 1:
            price_changes = np.array(data['price_changes'])
            returns = np.diff(price_changes) / price_changes[:-1]
            volatility = np.std(returns) * 100  # As percentage
        else:
            volatility = 0.0
        
        # Average trade size
        avg_trade_size = data['total_volume'] / max(data['total_trades'], 1)
        
        return {
            'closing_price': data['closing_price'],
            'post_market_volume': data['total_volume'],
            'post_market_trades': data['total_trades'],
            'closing_volatility': volatility,
            'avg_trade_size': avg_trade_size
        }


# Utility functions for session analysis
def analyze_session_patterns(session_handler: TradingSessionHandler,
                           symbol: str, start_date: date, 
                           end_date: date) -> pd.DataFrame:
    """Analyze session patterns over a date range."""
    
    analysis_data = []
    current_date = start_date
    
    while current_date <= end_date:
        if not session_handler._is_market_closed_day(current_date):
            session_summary = session_handler.get_session_summary(symbol, current_date)
            
            row_data = {'date': current_date}
            
            for session_type in [SessionType.PRE_MARKET, SessionType.REGULAR, 
                               SessionType.POST_MARKET]:
                if session_type in session_summary:
                    stats = session_summary[session_type]
                    prefix = session_type.value
                    
                    row_data.update({
                        f'{prefix}_open': stats['open'],
                        f'{prefix}_high': stats['high'],
                        f'{prefix}_low': stats['low'],
                        f'{prefix}_close': stats['close'],
                        f'{prefix}_volume': stats['volume'],
                        f'{prefix}_vwap': stats['vwap']
                    })
            
            analysis_data.append(row_data)
        
        current_date += timedelta(days=1)
    
    return pd.DataFrame(analysis_data)


def calculate_session_correlations(session_data: pd.DataFrame) -> Dict[str, float]:
    """Calculate correlations between different sessions."""
    
    correlations = {}
    
    # Pre-market vs Regular session
    if 'pre_market_close' in session_data.columns and 'regular_open' in session_data.columns:
        correlations['pre_market_regular_correlation'] = session_data[
            ['pre_market_close', 'regular_open']
        ].corr().iloc[0, 1]
    
    # Regular vs Post-market session
    if 'regular_close' in session_data.columns and 'post_market_open' in session_data.columns:
        correlations['regular_post_market_correlation'] = session_data[
            ['regular_close', 'post_market_open']
        ].corr().iloc[0, 1]
    
    # Volume correlations
    volume_cols = [col for col in session_data.columns if 'volume' in col]
    if len(volume_cols) > 1:
        volume_corr = session_data[volume_cols].corr()
        correlations['volume_correlations'] = volume_corr.to_dict()
    
    return correlations


# Example usage and testing
if __name__ == "__main__":
    # Create session handler
    session_handler = TradingSessionHandler()
    
    # Add some holidays
    session_handler.add_holiday(date(2024, 1, 26))  # Republic Day
    session_handler.add_holiday(date(2024, 8, 15))  # Independence Day
    
    # Test session detection
    test_times = [
        datetime(2024, 1, 15, 9, 5),   # Pre-market
        datetime(2024, 1, 15, 10, 30), # Regular
        datetime(2024, 1, 15, 15, 45), # Post-market
        datetime(2024, 1, 15, 18, 0),  # Closed
        datetime(2024, 1, 13, 10, 0),  # Weekend (Saturday)
    ]
    
    for test_time in test_times:
        session = session_handler.get_session_type(test_time)
        is_open = session_handler.is_market_open(test_time)
        print(f"{test_time}: {session.value}, Open: {is_open}")
    
    # Test session stats
    print("\n" + "="*50)
    
    # Simulate some trades
    symbol = "RELIANCE"
    base_time = datetime(2024, 1, 15, 9, 5)  # Pre-market
    
    for i in range(10):
        timestamp = base_time + timedelta(minutes=i)
        price = 2500 + np.random.normal(0, 5)
        quantity = np.random.randint(100, 1000)
        
        session_handler.update_session_stats(symbol, timestamp, price, quantity)
    
    # Get session stats
    pre_market_stats = session_handler.get_session_stats(symbol, SessionType.PRE_MARKET)
    if pre_market_stats:
        print(f"Pre-market stats for {symbol}:")
        print(f"  Volume: {pre_market_stats.volume}")
        print(f"  Trades: {pre_market_stats.trades}")
        print(f"  VWAP: {pre_market_stats.vwap:.2f}")
        print(f"  Range: {pre_market_stats.low:.2f} - {pre_market_stats.high:.2f}")
    
    # Test pre-market handler
    pre_market_handler = PreMarketHandler(session_handler)
    
    for i in range(5):
        timestamp = datetime(2024, 1, 15, 9, 7) + timedelta(minutes=i)
        price = 2500 + np.random.normal(0, 3)
        quantity = np.random.randint(50, 500)
        
        pre_market_handler.process_pre_market_tick(symbol, timestamp, price, quantity)
    
    opening_indicators = pre_market_handler.calculate_opening_indicators(symbol)
    print(f"\nOpening indicators for {symbol}:")
    for key, value in opening_indicators.items():
        print(f"  {key}: {value:.2f}")
    
    # Test next market open
    closed_time = datetime(2024, 1, 15, 18, 0)
    next_open = session_handler.get_next_market_open(closed_time)
    print(f"\nNext market open after {closed_time}: {next_open}")