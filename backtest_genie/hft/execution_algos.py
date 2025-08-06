"""
Execution algorithms for HFT and institutional trading.
VWAP, TWAP, Implementation Shortfall, and POV algorithms.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
from abc import ABC, abstractmethod

from .tick_engine import TickData, TickProcessor
from .market_microstructure import Order, OrderSide, OrderType, MarketMicrostructureSimulator

logger = logging.getLogger(__name__)


class ExecutionStatus(Enum):
    """Execution algorithm status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class ExecutionTarget:
    """Target for execution algorithm."""
    symbol: str
    side: OrderSide
    total_quantity: int
    start_time: datetime
    end_time: datetime
    max_participation_rate: float = 0.2  # Maximum 20% of volume
    price_limit: Optional[float] = None
    urgency: float = 0.5  # 0 = patient, 1 = aggressive
    
    def duration_minutes(self) -> float:
        """Get execution duration in minutes."""
        return (self.end_time - self.start_time).total_seconds() / 60


@dataclass
class ExecutionSlice:
    """A slice of the total execution."""
    slice_id: str
    quantity: int
    target_time: datetime
    price_limit: Optional[float] = None
    urgency: float = 0.5
    status: str = "pending"
    filled_quantity: int = 0
    average_price: float = 0.0
    orders: List[str] = field(default_factory=list)


class ExecutionAlgorithm(ABC):
    """Base class for execution algorithms."""
    
    def __init__(self, target: ExecutionTarget, 
                 market_simulator: MarketMicrostructureSimulator,
                 tick_processor: TickProcessor):
        self.target = target
        self.market_simulator = market_simulator
        self.tick_processor = tick_processor
        
        self.status = ExecutionStatus.PENDING
        self.slices: List[ExecutionSlice] = []
        self.execution_history: List[Dict] = []
        self.total_filled: int = 0
        self.volume_weighted_price: float = 0.0
        
        self.start_time = target.start_time
        self.end_time = target.end_time
        
    @abstractmethod
    def generate_slices(self) -> List[ExecutionSlice]:
        """Generate execution slices based on algorithm logic."""
        pass
    
    @abstractmethod
    def adjust_slice(self, slice_obj: ExecutionSlice, 
                    market_data: Dict) -> ExecutionSlice:
        """Adjust slice parameters based on market conditions."""
        pass
    
    def start_execution(self):
        """Start the execution algorithm."""
        self.status = ExecutionStatus.RUNNING
        self.slices = self.generate_slices()
        logger.info(f"Started execution of {self.target.total_quantity} shares "
                   f"of {self.target.symbol} using {self.__class__.__name__}")
    
    def process_tick(self, tick: TickData):
        """Process market tick and execute slices."""
        if self.status != ExecutionStatus.RUNNING:
            return
        
        if tick.symbol != self.target.symbol:
            return
        
        current_time = tick.timestamp
        
        # Find slices that should be executed now
        for slice_obj in self.slices:
            if (slice_obj.status == "pending" and 
                current_time >= slice_obj.target_time):
                
                self._execute_slice(slice_obj, tick)
        
        # Check if execution is complete
        if self.total_filled >= self.target.total_quantity:
            self.status = ExecutionStatus.COMPLETED
            logger.info(f"Execution completed. Filled {self.total_filled} shares "
                       f"at VWAP {self.volume_weighted_price:.2f}")
    
    def _execute_slice(self, slice_obj: ExecutionSlice, tick: TickData):
        """Execute a single slice."""
        
        # Get current market data
        market_data = self._get_market_data(tick)
        
        # Adjust slice based on market conditions
        adjusted_slice = self.adjust_slice(slice_obj, market_data)
        
        # Create and submit orders
        orders = self._create_orders_for_slice(adjusted_slice, market_data)
        
        for order in orders:
            order_id = self.market_simulator.submit_order(order)
            slice_obj.orders.append(order_id)
        
        slice_obj.status = "executing"
        
        # Record execution
        self.execution_history.append({
            'timestamp': tick.timestamp,
            'slice_id': slice_obj.slice_id,
            'quantity': slice_obj.quantity,
            'orders_submitted': len(orders),
            'market_price': tick.price,
            'market_data': market_data
        })
    
    def _get_market_data(self, tick: TickData) -> Dict:
        """Get current market data for decision making."""
        
        # Calculate recent VWAP and volume
        end_time = tick.timestamp
        start_time = end_time - timedelta(minutes=5)
        
        vwap = self.tick_processor.calculate_vwap(
            self.target.symbol, start_time, end_time
        )
        
        # Get recent volume (simplified)
        recent_ticks = [t for t in self.tick_processor.tick_buffer
                       if (t.symbol == self.target.symbol and 
                           t.timestamp >= start_time)]
        
        recent_volume = sum(t.quantity for t in recent_ticks)
        
        return {
            'current_price': tick.price,
            'vwap_5min': vwap,
            'volume_5min': recent_volume,
            'timestamp': tick.timestamp
        }
    
    def _create_orders_for_slice(self, slice_obj: ExecutionSlice, 
                               market_data: Dict) -> List[Order]:
        """Create orders for a slice."""
        
        # Simple implementation - create one order per slice
        # In practice, this might be split into multiple smaller orders
        
        order_type = OrderType.LIMIT if slice_obj.price_limit else OrderType.MARKET
        price = slice_obj.price_limit or market_data['current_price']
        
        order = Order(
            order_id=f"{slice_obj.slice_id}_order_{datetime.now().timestamp()}",
            symbol=self.target.symbol,
            side=self.target.side,
            order_type=order_type,
            quantity=slice_obj.quantity,
            price=price,
            timestamp=datetime.now()
        )
        
        return [order]
    
    def get_execution_summary(self) -> Dict:
        """Get execution summary statistics."""
        
        total_value = sum(h.get('filled_value', 0) for h in self.execution_history)
        
        return {
            'symbol': self.target.symbol,
            'target_quantity': self.target.total_quantity,
            'filled_quantity': self.total_filled,
            'fill_rate': self.total_filled / self.target.total_quantity,
            'volume_weighted_price': self.volume_weighted_price,
            'total_slices': len(self.slices),
            'execution_time_minutes': (datetime.now() - self.start_time).total_seconds() / 60,
            'status': self.status.value
        }


class VWAPExecutor(ExecutionAlgorithm):
    """Volume Weighted Average Price execution algorithm."""
    
    def __init__(self, target: ExecutionTarget, 
                 market_simulator: MarketMicrostructureSimulator,
                 tick_processor: TickProcessor,
                 historical_volume_profile: Optional[pd.DataFrame] = None):
        
        super().__init__(target, market_simulator, tick_processor)
        self.volume_profile = historical_volume_profile
        self.slice_interval_minutes = 5  # Execute every 5 minutes
        
    def generate_slices(self) -> List[ExecutionSlice]:
        """Generate slices based on historical volume profile."""
        
        slices = []
        duration_minutes = self.target.duration_minutes()
        num_slices = max(1, int(duration_minutes / self.slice_interval_minutes))
        
        if self.volume_profile is not None:
            # Use historical volume profile
            volume_weights = self._get_volume_weights()
        else:
            # Use uniform distribution
            volume_weights = [1.0 / num_slices] * num_slices
        
        remaining_quantity = self.target.total_quantity
        
        for i in range(num_slices):
            slice_time = self.target.start_time + timedelta(
                minutes=i * self.slice_interval_minutes
            )
            
            if i == num_slices - 1:
                # Last slice gets all remaining quantity
                slice_quantity = remaining_quantity
            else:
                slice_quantity = int(self.target.total_quantity * volume_weights[i])
                slice_quantity = min(slice_quantity, remaining_quantity)
            
            slice_obj = ExecutionSlice(
                slice_id=f"vwap_slice_{i}",
                quantity=slice_quantity,
                target_time=slice_time,
                urgency=self.target.urgency
            )
            
            slices.append(slice_obj)
            remaining_quantity -= slice_quantity
            
            if remaining_quantity <= 0:
                break
        
        return slices
    
    def _get_volume_weights(self) -> List[float]:
        """Get volume weights from historical profile."""
        
        # Simplified - in practice would analyze historical intraday patterns
        duration_minutes = self.target.duration_minutes()
        num_slices = max(1, int(duration_minutes / self.slice_interval_minutes))
        
        # Create a simple U-shaped volume profile (higher at open/close)
        weights = []
        for i in range(num_slices):
            # U-shaped curve
            normalized_time = i / max(num_slices - 1, 1)
            weight = 1.0 + 0.5 * (normalized_time ** 2 + (1 - normalized_time) ** 2)
            weights.append(weight)
        
        # Normalize weights
        total_weight = sum(weights)
        return [w / total_weight for w in weights]
    
    def adjust_slice(self, slice_obj: ExecutionSlice, 
                    market_data: Dict) -> ExecutionSlice:
        """Adjust slice based on current market conditions vs VWAP."""
        
        current_price = market_data['current_price']
        vwap = market_data['vwap_5min']
        
        if vwap > 0:
            price_vs_vwap = (current_price - vwap) / vwap
            
            # Adjust urgency based on price relative to VWAP
            if self.target.side == OrderSide.BUY:
                # If buying and price is below VWAP, be more aggressive
                if price_vs_vwap < -0.001:  # More than 0.1% below VWAP
                    slice_obj.urgency = min(slice_obj.urgency + 0.2, 1.0)
                elif price_vs_vwap > 0.001:  # More than 0.1% above VWAP
                    slice_obj.urgency = max(slice_obj.urgency - 0.2, 0.1)
            else:
                # If selling and price is above VWAP, be more aggressive
                if price_vs_vwap > 0.001:
                    slice_obj.urgency = min(slice_obj.urgency + 0.2, 1.0)
                elif price_vs_vwap < -0.001:
                    slice_obj.urgency = max(slice_obj.urgency - 0.2, 0.1)
        
        return slice_obj


class TWAPExecutor(ExecutionAlgorithm):
    """Time Weighted Average Price execution algorithm."""
    
    def __init__(self, target: ExecutionTarget, 
                 market_simulator: MarketMicrostructureSimulator,
                 tick_processor: TickProcessor,
                 slice_interval_minutes: int = 2):
        
        super().__init__(target, market_simulator, tick_processor)
        self.slice_interval_minutes = slice_interval_minutes
        
    def generate_slices(self) -> List[ExecutionSlice]:
        """Generate equal-sized slices over time."""
        
        slices = []
        duration_minutes = self.target.duration_minutes()
        num_slices = max(1, int(duration_minutes / self.slice_interval_minutes))
        
        slice_quantity = self.target.total_quantity // num_slices
        remaining_quantity = self.target.total_quantity
        
        for i in range(num_slices):
            slice_time = self.target.start_time + timedelta(
                minutes=i * self.slice_interval_minutes
            )
            
            if i == num_slices - 1:
                # Last slice gets all remaining quantity
                quantity = remaining_quantity
            else:
                quantity = min(slice_quantity, remaining_quantity)
            
            slice_obj = ExecutionSlice(
                slice_id=f"twap_slice_{i}",
                quantity=quantity,
                target_time=slice_time,
                urgency=self.target.urgency
            )
            
            slices.append(slice_obj)
            remaining_quantity -= quantity
            
            if remaining_quantity <= 0:
                break
        
        return slices
    
    def adjust_slice(self, slice_obj: ExecutionSlice, 
                    market_data: Dict) -> ExecutionSlice:
        """Adjust slice based on time urgency."""
        
        current_time = market_data['timestamp']
        time_remaining = (self.target.end_time - current_time).total_seconds()
        total_duration = (self.target.end_time - self.target.start_time).total_seconds()
        
        # Increase urgency as we approach end time
        time_pressure = 1.0 - (time_remaining / total_duration)
        slice_obj.urgency = min(self.target.urgency + time_pressure * 0.3, 1.0)
        
        return slice_obj


class POVExecutor(ExecutionAlgorithm):
    """Percentage of Volume execution algorithm."""
    
    def __init__(self, target: ExecutionTarget, 
                 market_simulator: MarketMicrostructureSimulator,
                 tick_processor: TickProcessor,
                 target_participation_rate: float = 0.1):
        
        super().__init__(target, market_simulator, tick_processor)
        self.target_participation_rate = min(target_participation_rate, 
                                           target.max_participation_rate)
        self.volume_window_minutes = 5
        
    def generate_slices(self) -> List[ExecutionSlice]:
        """Generate slices based on expected volume participation."""
        
        slices = []
        duration_minutes = self.target.duration_minutes()
        slice_interval = 1  # Check every minute
        
        num_slices = max(1, int(duration_minutes / slice_interval))
        
        for i in range(num_slices):
            slice_time = self.target.start_time + timedelta(minutes=i * slice_interval)
            
            # Initial slice size - will be adjusted based on actual volume
            initial_quantity = max(1, self.target.total_quantity // num_slices)
            
            slice_obj = ExecutionSlice(
                slice_id=f"pov_slice_{i}",
                quantity=initial_quantity,
                target_time=slice_time,
                urgency=self.target.urgency
            )
            
            slices.append(slice_obj)
        
        return slices
    
    def adjust_slice(self, slice_obj: ExecutionSlice, 
                    market_data: Dict) -> ExecutionSlice:
        """Adjust slice quantity based on recent volume."""
        
        recent_volume = market_data['volume_5min']
        
        if recent_volume > 0:
            # Calculate target quantity based on participation rate
            target_quantity = int(recent_volume * self.target_participation_rate)
            
            # Don't exceed remaining quantity
            remaining_quantity = self.target.total_quantity - self.total_filled
            target_quantity = min(target_quantity, remaining_quantity)
            
            # Don't go below minimum
            target_quantity = max(target_quantity, 1)
            
            slice_obj.quantity = target_quantity
        
        return slice_obj


class ImplementationShortfall(ExecutionAlgorithm):
    """Implementation Shortfall execution algorithm."""
    
    def __init__(self, target: ExecutionTarget, 
                 market_simulator: MarketMicrostructureSimulator,
                 tick_processor: TickProcessor,
                 risk_aversion: float = 0.5):
        
        super().__init__(target, market_simulator, tick_processor)
        self.risk_aversion = risk_aversion  # 0 = risk neutral, 1 = very risk averse
        self.benchmark_price = None
        
    def generate_slices(self) -> List[ExecutionSlice]:
        """Generate slices optimizing for implementation shortfall."""
        
        slices = []
        duration_minutes = self.target.duration_minutes()
        
        # Implementation shortfall typically uses fewer, larger slices
        # to minimize market impact while managing timing risk
        num_slices = max(1, min(10, int(duration_minutes / 10)))
        
        # Front-load execution if risk averse, back-load if risk seeking
        weights = self._calculate_is_weights(num_slices)
        
        remaining_quantity = self.target.total_quantity
        
        for i in range(num_slices):
            slice_time = self.target.start_time + timedelta(
                minutes=i * (duration_minutes / num_slices)
            )
            
            if i == num_slices - 1:
                quantity = remaining_quantity
            else:
                quantity = int(self.target.total_quantity * weights[i])
                quantity = min(quantity, remaining_quantity)
            
            slice_obj = ExecutionSlice(
                slice_id=f"is_slice_{i}",
                quantity=quantity,
                target_time=slice_time,
                urgency=self.target.urgency
            )
            
            slices.append(slice_obj)
            remaining_quantity -= quantity
            
            if remaining_quantity <= 0:
                break
        
        return slices
    
    def _calculate_is_weights(self, num_slices: int) -> List[float]:
        """Calculate weights for implementation shortfall optimization."""
        
        weights = []
        
        for i in range(num_slices):
            # Risk averse: front-load execution
            # Risk seeking: back-load execution
            normalized_time = i / max(num_slices - 1, 1)
            
            if self.risk_aversion > 0.5:
                # Front-loaded
                weight = 2.0 * (1.0 - normalized_time) / num_slices
            else:
                # Back-loaded
                weight = 2.0 * normalized_time / num_slices
            
            weights.append(weight)
        
        # Normalize
        total_weight = sum(weights)
        return [w / total_weight for w in weights]
    
    def adjust_slice(self, slice_obj: ExecutionSlice, 
                    market_data: Dict) -> ExecutionSlice:
        """Adjust slice based on implementation shortfall optimization."""
        
        if self.benchmark_price is None:
            self.benchmark_price = market_data['current_price']
        
        current_price = market_data['current_price']
        
        # Calculate current shortfall
        if self.target.side == OrderSide.BUY:
            shortfall = current_price - self.benchmark_price
        else:
            shortfall = self.benchmark_price - current_price
        
        # Adjust urgency based on shortfall and risk aversion
        if shortfall > 0:  # Unfavorable price movement
            urgency_adjustment = shortfall / self.benchmark_price * self.risk_aversion
            slice_obj.urgency = min(slice_obj.urgency + urgency_adjustment, 1.0)
        else:  # Favorable price movement
            urgency_adjustment = abs(shortfall) / self.benchmark_price * (1 - self.risk_aversion)
            slice_obj.urgency = max(slice_obj.urgency - urgency_adjustment, 0.1)
        
        return slice_obj


# Factory function for creating execution algorithms
def create_execution_algorithm(algo_type: str, target: ExecutionTarget,
                             market_simulator: MarketMicrostructureSimulator,
                             tick_processor: TickProcessor,
                             **kwargs) -> ExecutionAlgorithm:
    """Factory function to create execution algorithms."""
    
    algo_map = {
        'vwap': VWAPExecutor,
        'twap': TWAPExecutor,
        'pov': POVExecutor,
        'is': ImplementationShortfall
    }
    
    if algo_type.lower() not in algo_map:
        raise ValueError(f"Unknown algorithm type: {algo_type}")
    
    algo_class = algo_map[algo_type.lower()]
    return algo_class(target, market_simulator, tick_processor, **kwargs)


# Example usage and testing
if __name__ == "__main__":
    from .tick_engine import TickDataGenerator, TickEngine, TickProcessor
    from .market_microstructure import MarketMicrostructureSimulator
    
    # Create components
    tick_processor = TickProcessor()
    market_simulator = MarketMicrostructureSimulator(["RELIANCE"])
    
    # Create execution target
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=1)
    
    target = ExecutionTarget(
        symbol="RELIANCE",
        side=OrderSide.BUY,
        total_quantity=10000,
        start_time=start_time,
        end_time=end_time,
        max_participation_rate=0.15
    )
    
    # Create VWAP executor
    vwap_executor = VWAPExecutor(target, market_simulator, tick_processor)
    vwap_executor.start_execution()
    
    print(f"Created VWAP execution with {len(vwap_executor.slices)} slices")
    
    # Generate and process some ticks
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, 
                                          start_time + timedelta(minutes=30), 2500.0)
    
    for tick in ticks[:100]:
        tick_processor.add_tick(tick)
        vwap_executor.process_tick(tick)
    
    # Get execution summary
    summary = vwap_executor.get_execution_summary()
    print("\nExecution Summary:")
    for key, value in summary.items():
        print(f"{key}: {value}")
    
    # Test other algorithms
    print("\n" + "="*50)
    
    # TWAP
    twap_executor = TWAPExecutor(target, market_simulator, tick_processor)
    twap_executor.start_execution()
    print(f"TWAP execution with {len(twap_executor.slices)} slices")
    
    # POV
    pov_executor = POVExecutor(target, market_simulator, tick_processor, 0.1)
    pov_executor.start_execution()
    print(f"POV execution with {len(pov_executor.slices)} slices")
    
    # Implementation Shortfall
    is_executor = ImplementationShortfall(target, market_simulator, tick_processor, 0.7)
    is_executor.start_execution()
    print(f"IS execution with {len(is_executor.slices)} slices")