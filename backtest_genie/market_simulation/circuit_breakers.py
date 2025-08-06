"""
Circuit breaker implementation for stock and index level trading halts.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class CircuitBreakerType(Enum):
    """Types of circuit breakers."""
    STOCK_LOWER = "stock_lower"
    STOCK_UPPER = "stock_upper"
    INDEX_LEVEL_1 = "index_level_1"  # 10% decline
    INDEX_LEVEL_2 = "index_level_2"  # 15% decline
    INDEX_LEVEL_3 = "index_level_3"  # 20% decline


class CircuitBreakerStatus(Enum):
    """Circuit breaker status."""
    NORMAL = "normal"
    TRIGGERED = "triggered"
    COOLING_OFF = "cooling_off"
    RESUMED = "resumed"


@dataclass
class CircuitBreakerEvent:
    """Represents a circuit breaker event."""
    symbol: str
    breaker_type: CircuitBreakerType
    trigger_price: float
    trigger_time: datetime
    reference_price: float
    percentage_move: float
    halt_duration_minutes: int
    resume_time: Optional[datetime] = None
    status: CircuitBreakerStatus = CircuitBreakerStatus.TRIGGERED
    
    def __post_init__(self):
        if self.resume_time is None:
            self.resume_time = self.trigger_time + timedelta(minutes=self.halt_duration_minutes)


class StockCircuitBreaker:
    """Individual stock circuit breaker implementation."""
    
    # NSE circuit breaker limits
    CIRCUIT_LIMITS = {
        'A': {'upper': 0.20, 'lower': 0.20},  # Group A stocks: ±20%
        'B': {'upper': 0.10, 'lower': 0.10},  # Group B stocks: ±10%
        'T': {'upper': 0.05, 'lower': 0.05},  # Trade-to-trade: ±5%
        'Z': {'upper': 0.05, 'lower': 0.05},  # Z group: ±5%
        'DEFAULT': {'upper': 0.20, 'lower': 0.20}  # Default: ±20%
    }
    
    def __init__(self, symbol: str, group: str = 'A', reference_price: float = 0.0):
        self.symbol = symbol
        self.group = group
        self.reference_price = reference_price  # Previous close or base price
        self.limits = self.CIRCUIT_LIMITS.get(group, self.CIRCUIT_LIMITS['DEFAULT'])
        
        # Calculate circuit prices
        self.upper_circuit = reference_price * (1 + self.limits['upper'])
        self.lower_circuit = reference_price * (1 - self.limits['lower'])
        
        self.status = CircuitBreakerStatus.NORMAL
        self.triggered_events: List[CircuitBreakerEvent] = []
        
    def check_circuit_breach(self, current_price: float, 
                           timestamp: datetime) -> Optional[CircuitBreakerEvent]:
        """Check if current price breaches circuit limits."""
        
        if self.status != CircuitBreakerStatus.NORMAL:
            return None
        
        # Check upper circuit
        if current_price >= self.upper_circuit:
            percentage_move = ((current_price - self.reference_price) / 
                             self.reference_price) * 100
            
            event = CircuitBreakerEvent(
                symbol=self.symbol,
                breaker_type=CircuitBreakerType.STOCK_UPPER,
                trigger_price=current_price,
                trigger_time=timestamp,
                reference_price=self.reference_price,
                percentage_move=percentage_move,
                halt_duration_minutes=15  # 15-minute cooling period
            )
            
            self.status = CircuitBreakerStatus.TRIGGERED
            self.triggered_events.append(event)
            
            logger.warning(f"Upper circuit breaker triggered for {self.symbol}: "
                         f"{current_price:.2f} (limit: {self.upper_circuit:.2f})")
            
            return event
        
        # Check lower circuit
        elif current_price <= self.lower_circuit:
            percentage_move = ((current_price - self.reference_price) / 
                             self.reference_price) * 100
            
            event = CircuitBreakerEvent(
                symbol=self.symbol,
                breaker_type=CircuitBreakerType.STOCK_LOWER,
                trigger_price=current_price,
                trigger_time=timestamp,
                reference_price=self.reference_price,
                percentage_move=percentage_move,
                halt_duration_minutes=15
            )
            
            self.status = CircuitBreakerStatus.TRIGGERED
            self.triggered_events.append(event)
            
            logger.warning(f"Lower circuit breaker triggered for {self.symbol}: "
                         f"{current_price:.2f} (limit: {self.lower_circuit:.2f})")
            
            return event
        
        return None
    
    def can_trade(self, timestamp: datetime) -> bool:
        """Check if trading is allowed at given timestamp."""
        
        if self.status == CircuitBreakerStatus.NORMAL:
            return True
        
        if self.status == CircuitBreakerStatus.TRIGGERED:
            # Check if cooling period is over
            latest_event = self.triggered_events[-1]
            if timestamp >= latest_event.resume_time:
                self.status = CircuitBreakerStatus.RESUMED
                latest_event.status = CircuitBreakerStatus.RESUMED
                logger.info(f"Circuit breaker resumed for {self.symbol} at {timestamp}")
                return True
            else:
                return False
        
        return self.status == CircuitBreakerStatus.RESUMED
    
    def reset_for_new_session(self, new_reference_price: float):
        """Reset circuit breaker for new trading session."""
        self.reference_price = new_reference_price
        self.upper_circuit = new_reference_price * (1 + self.limits['upper'])
        self.lower_circuit = new_reference_price * (1 - self.limits['lower'])
        self.status = CircuitBreakerStatus.NORMAL
        
        logger.info(f"Reset circuit breaker for {self.symbol}: "
                   f"Reference={new_reference_price:.2f}, "
                   f"Limits=[{self.lower_circuit:.2f}, {self.upper_circuit:.2f}]")


class IndexCircuitBreaker:
    """Market-wide index circuit breaker implementation."""
    
    # NSE index circuit breaker thresholds
    INDEX_THRESHOLDS = {
        CircuitBreakerType.INDEX_LEVEL_1: {
            'threshold': 0.10,  # 10% decline
            'halt_duration': 15,  # 15 minutes
            'applicable_time': time(15, 30)  # Before 3:30 PM
        },
        CircuitBreakerType.INDEX_LEVEL_2: {
            'threshold': 0.15,  # 15% decline
            'halt_duration': 15,  # 15 minutes
            'applicable_time': time(13, 0)   # Before 1:00 PM
        },
        CircuitBreakerType.INDEX_LEVEL_3: {
            'threshold': 0.20,  # 20% decline
            'halt_duration': None,  # Market closes for the day
            'applicable_time': time(15, 30)  # Any time
        }
    }
    
    def __init__(self, index_symbol: str = "NIFTY50", reference_value: float = 0.0):
        self.index_symbol = index_symbol
        self.reference_value = reference_value  # Previous close
        self.status = CircuitBreakerStatus.NORMAL
        self.triggered_events: List[CircuitBreakerEvent] = []
        self.market_closed_for_day = False
        
    def check_index_circuit_breach(self, current_value: float, 
                                 timestamp: datetime) -> Optional[CircuitBreakerEvent]:
        """Check if index breaches circuit breaker thresholds."""
        
        if self.status == CircuitBreakerStatus.TRIGGERED or self.market_closed_for_day:
            return None
        
        # Calculate percentage decline
        decline_percentage = (self.reference_value - current_value) / self.reference_value
        
        current_time = timestamp.time()
        
        # Check Level 3 (20% decline) - Market closes for the day
        if decline_percentage >= self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_3]['threshold']:
            event = CircuitBreakerEvent(
                symbol=self.index_symbol,
                breaker_type=CircuitBreakerType.INDEX_LEVEL_3,
                trigger_price=current_value,
                trigger_time=timestamp,
                reference_price=self.reference_value,
                percentage_move=-decline_percentage * 100,
                halt_duration_minutes=0,  # Market closes
                resume_time=None  # No resume - market closed
            )
            
            self.status = CircuitBreakerStatus.TRIGGERED
            self.market_closed_for_day = True
            self.triggered_events.append(event)
            
            logger.critical(f"Level 3 circuit breaker triggered for {self.index_symbol}: "
                          f"Market closed for the day. Decline: {decline_percentage:.2%}")
            
            return event
        
        # Check Level 2 (15% decline) - Only before 1:00 PM
        elif (decline_percentage >= self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_2]['threshold'] and
              current_time < self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_2]['applicable_time']):
            
            event = CircuitBreakerEvent(
                symbol=self.index_symbol,
                breaker_type=CircuitBreakerType.INDEX_LEVEL_2,
                trigger_price=current_value,
                trigger_time=timestamp,
                reference_price=self.reference_value,
                percentage_move=-decline_percentage * 100,
                halt_duration_minutes=self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_2]['halt_duration']
            )
            
            self.status = CircuitBreakerStatus.TRIGGERED
            self.triggered_events.append(event)
            
            logger.error(f"Level 2 circuit breaker triggered for {self.index_symbol}: "
                        f"15-minute halt. Decline: {decline_percentage:.2%}")
            
            return event
        
        # Check Level 1 (10% decline) - Before 3:30 PM
        elif (decline_percentage >= self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_1]['threshold'] and
              current_time < self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_1]['applicable_time']):
            
            event = CircuitBreakerEvent(
                symbol=self.index_symbol,
                breaker_type=CircuitBreakerType.INDEX_LEVEL_1,
                trigger_price=current_value,
                trigger_time=timestamp,
                reference_price=self.reference_value,
                percentage_move=-decline_percentage * 100,
                halt_duration_minutes=self.INDEX_THRESHOLDS[CircuitBreakerType.INDEX_LEVEL_1]['halt_duration']
            )
            
            self.status = CircuitBreakerStatus.TRIGGERED
            self.triggered_events.append(event)
            
            logger.warning(f"Level 1 circuit breaker triggered for {self.index_symbol}: "
                         f"15-minute halt. Decline: {decline_percentage:.2%}")
            
            return event
        
        return None
    
    def can_trade(self, timestamp: datetime) -> bool:
        """Check if market trading is allowed."""
        
        if self.market_closed_for_day:
            return False
        
        if self.status == CircuitBreakerStatus.NORMAL:
            return True
        
        if self.status == CircuitBreakerStatus.TRIGGERED:
            latest_event = self.triggered_events[-1]
            
            # Level 3 - market closed for day
            if latest_event.breaker_type == CircuitBreakerType.INDEX_LEVEL_3:
                return False
            
            # Check if halt period is over
            if latest_event.resume_time and timestamp >= latest_event.resume_time:
                self.status = CircuitBreakerStatus.RESUMED
                latest_event.status = CircuitBreakerStatus.RESUMED
                logger.info(f"Index circuit breaker resumed for {self.index_symbol} at {timestamp}")
                return True
            else:
                return False
        
        return self.status == CircuitBreakerStatus.RESUMED
    
    def reset_for_new_session(self, new_reference_value: float):
        """Reset for new trading session."""
        self.reference_value = new_reference_value
        self.status = CircuitBreakerStatus.NORMAL
        self.market_closed_for_day = False
        
        logger.info(f"Reset index circuit breaker for {self.index_symbol}: "
                   f"Reference={new_reference_value:.2f}")


class CircuitBreakerManager:
    """Manages all circuit breakers across stocks and indices."""
    
    def __init__(self):
        self.stock_breakers: Dict[str, StockCircuitBreaker] = {}
        self.index_breakers: Dict[str, IndexCircuitBreaker] = {}
        self.all_events: List[CircuitBreakerEvent] = []
        self.market_wide_halt = False
        
    def add_stock_breaker(self, symbol: str, group: str = 'A', 
                         reference_price: float = 0.0):
        """Add circuit breaker for a stock."""
        breaker = StockCircuitBreaker(symbol, group, reference_price)
        self.stock_breakers[symbol] = breaker
        logger.info(f"Added stock circuit breaker for {symbol} (Group {group})")
    
    def add_index_breaker(self, index_symbol: str, reference_value: float = 0.0):
        """Add circuit breaker for an index."""
        breaker = IndexCircuitBreaker(index_symbol, reference_value)
        self.index_breakers[index_symbol] = breaker
        logger.info(f"Added index circuit breaker for {index_symbol}")
    
    def check_all_breakers(self, symbol: str, price: float, 
                          timestamp: datetime) -> List[CircuitBreakerEvent]:
        """Check all applicable circuit breakers."""
        events = []
        
        # Check stock-level circuit breaker
        if symbol in self.stock_breakers:
            stock_event = self.stock_breakers[symbol].check_circuit_breach(price, timestamp)
            if stock_event:
                events.append(stock_event)
                self.all_events.append(stock_event)
        
        # Check index-level circuit breakers (if this is an index)
        if symbol in self.index_breakers:
            index_event = self.index_breakers[symbol].check_index_circuit_breach(price, timestamp)
            if index_event:
                events.append(index_event)
                self.all_events.append(index_event)
                
                # Market-wide halt for Level 3
                if index_event.breaker_type == CircuitBreakerType.INDEX_LEVEL_3:
                    self.market_wide_halt = True
        
        return events
    
    def can_trade_symbol(self, symbol: str, timestamp: datetime) -> bool:
        """Check if a symbol can be traded."""
        
        # Check market-wide halt
        if self.market_wide_halt:
            return False
        
        # Check stock-specific circuit breaker
        if symbol in self.stock_breakers:
            if not self.stock_breakers[symbol].can_trade(timestamp):
                return False
        
        # Check if any index circuit breaker affects trading
        for index_breaker in self.index_breakers.values():
            if not index_breaker.can_trade(timestamp):
                return False
        
        return True
    
    def get_circuit_prices(self, symbol: str) -> Optional[Tuple[float, float]]:
        """Get circuit prices for a symbol."""
        if symbol in self.stock_breakers:
            breaker = self.stock_breakers[symbol]
            return breaker.lower_circuit, breaker.upper_circuit
        return None
    
    def get_active_events(self, timestamp: datetime) -> List[CircuitBreakerEvent]:
        """Get currently active circuit breaker events."""
        active_events = []
        
        for event in self.all_events:
            if (event.status == CircuitBreakerStatus.TRIGGERED and
                (event.resume_time is None or timestamp < event.resume_time)):
                active_events.append(event)
        
        return active_events
    
    def get_statistics(self) -> Dict[str, Union[int, float]]:
        """Get circuit breaker statistics."""
        
        total_events = len(self.all_events)
        stock_events = len([e for e in self.all_events if 'stock' in e.breaker_type.value])
        index_events = len([e for e in self.all_events if 'index' in e.breaker_type.value])
        
        # Calculate average halt duration
        halt_durations = [e.halt_duration_minutes for e in self.all_events 
                         if e.halt_duration_minutes > 0]
        avg_halt_duration = np.mean(halt_durations) if halt_durations else 0
        
        return {
            'total_events': total_events,
            'stock_events': stock_events,
            'index_events': index_events,
            'market_wide_halts': len([e for e in self.all_events 
                                    if e.breaker_type == CircuitBreakerType.INDEX_LEVEL_3]),
            'average_halt_duration_minutes': avg_halt_duration,
            'symbols_with_breakers': len(self.stock_breakers),
            'indices_with_breakers': len(self.index_breakers)
        }
    
    def reset_all_for_new_session(self, reference_prices: Dict[str, float]):
        """Reset all circuit breakers for new trading session."""
        
        # Reset stock breakers
        for symbol, breaker in self.stock_breakers.items():
            if symbol in reference_prices:
                breaker.reset_for_new_session(reference_prices[symbol])
        
        # Reset index breakers
        for symbol, breaker in self.index_breakers.items():
            if symbol in reference_prices:
                breaker.reset_for_new_session(reference_prices[symbol])
        
        # Reset market-wide halt
        self.market_wide_halt = False
        
        logger.info("Reset all circuit breakers for new trading session")
    
    def export_events_to_dataframe(self) -> pd.DataFrame:
        """Export all circuit breaker events to DataFrame."""
        
        if not self.all_events:
            return pd.DataFrame()
        
        data = []
        for event in self.all_events:
            data.append({
                'symbol': event.symbol,
                'breaker_type': event.breaker_type.value,
                'trigger_time': event.trigger_time,
                'trigger_price': event.trigger_price,
                'reference_price': event.reference_price,
                'percentage_move': event.percentage_move,
                'halt_duration_minutes': event.halt_duration_minutes,
                'resume_time': event.resume_time,
                'status': event.status.value
            })
        
        return pd.DataFrame(data)


# Example usage and testing
if __name__ == "__main__":
    # Create circuit breaker manager
    cb_manager = CircuitBreakerManager()
    
    # Add stock circuit breakers
    cb_manager.add_stock_breaker("RELIANCE", "A", 2500.0)
    cb_manager.add_stock_breaker("TCS", "A", 3500.0)
    cb_manager.add_stock_breaker("SMALLCAP", "B", 100.0)
    
    # Add index circuit breaker
    cb_manager.add_index_breaker("NIFTY50", 18500.0)
    
    # Test stock circuit breaker
    print("=== Testing Stock Circuit Breakers ===")
    
    # Test upper circuit for RELIANCE
    test_time = datetime.now().replace(hour=10, minute=30)
    upper_circuit_price = 3000.0  # 20% above 2500
    
    events = cb_manager.check_all_breakers("RELIANCE", upper_circuit_price, test_time)
    if events:
        print(f"Circuit breaker triggered: {events[0].breaker_type.value}")
        print(f"Can trade RELIANCE: {cb_manager.can_trade_symbol('RELIANCE', test_time)}")
        
        # Test after cooling period
        resume_time = test_time + timedelta(minutes=16)
        print(f"Can trade after cooling period: {cb_manager.can_trade_symbol('RELIANCE', resume_time)}")
    
    # Test index circuit breaker
    print(f"\n=== Testing Index Circuit Breakers ===")
    
    # Test Level 1 (10% decline)
    level1_price = 16650.0  # 10% below 18500
    index_events = cb_manager.check_all_breakers("NIFTY50", level1_price, test_time)
    
    if index_events:
        print(f"Index circuit breaker triggered: {index_events[0].breaker_type.value}")
        print(f"Market-wide halt: {cb_manager.market_wide_halt}")
    
    # Get statistics
    print(f"\n=== Circuit Breaker Statistics ===")
    stats = cb_manager.get_statistics()
    for key, value in stats.items():
        print(f"{key}: {value}")
    
    # Export events
    events_df = cb_manager.export_events_to_dataframe()
    if not events_df.empty:
        print(f"\n=== Circuit Breaker Events ===")
        print(events_df[['symbol', 'breaker_type', 'trigger_time', 'percentage_move']].to_string())
    
    # Test circuit prices
    circuit_prices = cb_manager.get_circuit_prices("RELIANCE")
    if circuit_prices:
        lower, upper = circuit_prices
        print(f"\nRELIANCE circuit prices: {lower:.2f} - {upper:.2f}")