"""
Market microstructure simulation for realistic HFT backtesting.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
from collections import deque
import random

from .tick_engine import TickData, OrderBook, MarketDepth

logger = logging.getLogger(__name__)


class OrderSide(Enum):
    """Order side enumeration."""
    BUY = "buy"
    SELL = "sell"


class OrderType(Enum):
    """Order type enumeration."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


@dataclass
class Order:
    """Represents a trading order."""
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: int
    price: float = 0.0
    stop_price: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    filled_quantity: int = 0
    remaining_quantity: int = field(init=False)
    status: str = "pending"
    
    def __post_init__(self):
        self.remaining_quantity = self.quantity - self.filled_quantity
    
    def is_filled(self) -> bool:
        """Check if order is completely filled."""
        return self.filled_quantity >= self.quantity
    
    def fill(self, quantity: int, price: float) -> Dict:
        """Fill the order partially or completely."""
        fill_qty = min(quantity, self.remaining_quantity)
        self.filled_quantity += fill_qty
        self.remaining_quantity = self.quantity - self.filled_quantity
        
        if self.is_filled():
            self.status = "filled"
        else:
            self.status = "partially_filled"
        
        return {
            'order_id': self.order_id,
            'fill_quantity': fill_qty,
            'fill_price': price,
            'timestamp': datetime.now(),
            'remaining_quantity': self.remaining_quantity
        }


class QueuePositionModel:
    """Model queue position for limit orders."""
    
    def __init__(self):
        self.price_queues: Dict[str, Dict[float, deque]] = {}  # symbol -> price -> queue
        self.order_positions: Dict[str, int] = {}  # order_id -> position in queue
    
    def add_order_to_queue(self, order: Order) -> int:
        """Add order to price level queue."""
        symbol = order.symbol
        price = order.price
        
        if symbol not in self.price_queues:
            self.price_queues[symbol] = {}
        
        if price not in self.price_queues[symbol]:
            self.price_queues[symbol][price] = deque()
        
        queue = self.price_queues[symbol][price]
        queue.append(order.order_id)
        position = len(queue) - 1
        
        self.order_positions[order.order_id] = position
        
        return position
    
    def get_queue_position(self, order_id: str) -> int:
        """Get current position of order in queue."""
        return self.order_positions.get(order_id, -1)
    
    def process_trade(self, symbol: str, price: float, quantity: int) -> List[str]:
        """Process a trade and return orders that should be filled."""
        if (symbol not in self.price_queues or 
            price not in self.price_queues[symbol]):
            return []
        
        queue = self.price_queues[symbol][price]
        filled_orders = []
        remaining_quantity = quantity
        
        while queue and remaining_quantity > 0:
            order_id = queue.popleft()
            filled_orders.append(order_id)
            
            # Update positions of remaining orders
            for remaining_order_id in queue:
                if remaining_order_id in self.order_positions:
                    self.order_positions[remaining_order_id] -= 1
            
            # Remove from position tracking
            self.order_positions.pop(order_id, None)
            
            # Assume each order takes some quantity
            remaining_quantity -= min(remaining_quantity, 100)  # Simplified
        
        return filled_orders
    
    def remove_order(self, order_id: str):
        """Remove order from queue."""
        if order_id in self.order_positions:
            del self.order_positions[order_id]
        
        # Remove from all queues (simplified - in reality we'd track which queue)
        for symbol_queues in self.price_queues.values():
            for queue in symbol_queues.values():
                if order_id in queue:
                    queue.remove(order_id)
                    break


class MarketImpactModel:
    """Model market impact of large orders."""
    
    def __init__(self):
        self.impact_parameters = {
            'temporary_impact_coeff': 0.1,
            'permanent_impact_coeff': 0.05,
            'participation_rate_threshold': 0.1,
            'volatility_scaling': 1.0
        }
    
    def calculate_impact(self, order_size: int, average_volume: int,
                        volatility: float, participation_rate: float) -> Dict[str, float]:
        """Calculate market impact of an order."""
        
        # Temporary impact (recovers after execution)
        temp_impact = (self.impact_parameters['temporary_impact_coeff'] * 
                      np.sqrt(order_size / average_volume) * 
                      volatility * self.impact_parameters['volatility_scaling'])
        
        # Permanent impact (information content)
        perm_impact = (self.impact_parameters['permanent_impact_coeff'] * 
                      (order_size / average_volume) * volatility)
        
        # Participation rate penalty
        if participation_rate > self.impact_parameters['participation_rate_threshold']:
            participation_penalty = (participation_rate - 
                                   self.impact_parameters['participation_rate_threshold']) * 0.5
        else:
            participation_penalty = 0.0
        
        total_impact = temp_impact + perm_impact + participation_penalty
        
        return {
            'temporary_impact': temp_impact,
            'permanent_impact': perm_impact,
            'participation_penalty': participation_penalty,
            'total_impact': total_impact
        }
    
    def apply_impact_to_price(self, base_price: float, impact: float, 
                            side: OrderSide) -> float:
        """Apply market impact to price."""
        if side == OrderSide.BUY:
            return base_price * (1 + impact)
        else:
            return base_price * (1 - impact)


class PartialFillSimulator:
    """Simulate partial fills for realistic execution."""
    
    def __init__(self):
        self.fill_probability_params = {
            'base_fill_rate': 0.7,  # Base probability of fill per time unit
            'size_penalty': 0.1,    # Penalty for large orders
            'spread_bonus': 0.2,    # Bonus for orders inside spread
            'time_decay': 0.95      # Decay factor over time
        }
    
    def calculate_fill_probability(self, order: Order, market_depth: MarketDepth,
                                 time_in_market: timedelta) -> float:
        """Calculate probability of order being filled."""
        
        base_prob = self.fill_probability_params['base_fill_rate']
        
        # Size penalty - larger orders less likely to fill completely
        size_factor = 1 - (order.remaining_quantity / 10000) * self.fill_probability_params['size_penalty']
        size_factor = max(size_factor, 0.1)
        
        # Spread bonus - orders inside spread more likely to fill
        best_bid, best_ask = None, None
        if market_depth.bids:
            best_bid = market_depth.bids[0][0]
        if market_depth.asks:
            best_ask = market_depth.asks[0][0]
        
        spread_factor = 1.0
        if order.side == OrderSide.BUY and best_ask and order.price >= best_ask:
            spread_factor = 1 + self.fill_probability_params['spread_bonus']
        elif order.side == OrderSide.SELL and best_bid and order.price <= best_bid:
            spread_factor = 1 + self.fill_probability_params['spread_bonus']
        
        # Time decay - orders become less likely to fill over time
        time_factor = self.fill_probability_params['time_decay'] ** (time_in_market.total_seconds() / 3600)
        
        final_prob = base_prob * size_factor * spread_factor * time_factor
        return min(final_prob, 1.0)
    
    def simulate_fill(self, order: Order, market_depth: MarketDepth,
                     time_in_market: timedelta) -> Optional[Dict]:
        """Simulate order fill."""
        
        fill_prob = self.calculate_fill_probability(order, market_depth, time_in_market)
        
        if random.random() < fill_prob:
            # Determine fill quantity (partial or full)
            max_fill = min(order.remaining_quantity, 
                          self._get_available_liquidity(order, market_depth))
            
            if max_fill > 0:
                # Random fill between 10% and 100% of available
                fill_ratio = random.uniform(0.1, 1.0)
                fill_quantity = int(max_fill * fill_ratio)
                fill_quantity = max(fill_quantity, 1)  # At least 1 share
                
                # Determine fill price
                fill_price = self._get_fill_price(order, market_depth)
                
                return order.fill(fill_quantity, fill_price)
        
        return None
    
    def _get_available_liquidity(self, order: Order, market_depth: MarketDepth) -> int:
        """Get available liquidity at order price level."""
        if order.side == OrderSide.BUY:
            # Look at ask side
            for price, quantity in market_depth.asks:
                if price <= order.price:
                    return quantity
        else:
            # Look at bid side
            for price, quantity in market_depth.bids:
                if price >= order.price:
                    return quantity
        
        return 0
    
    def _get_fill_price(self, order: Order, market_depth: MarketDepth) -> float:
        """Determine the fill price for an order."""
        if order.order_type == OrderType.MARKET:
            # Market orders fill at best available price
            if order.side == OrderSide.BUY and market_depth.asks:
                return market_depth.asks[0][0]
            elif order.side == OrderSide.SELL and market_depth.bids:
                return market_depth.bids[0][0]
        
        # Limit orders fill at their limit price or better
        return order.price


class OrderBookDynamics:
    """Simulate realistic order book dynamics."""
    
    def __init__(self):
        self.dynamics_params = {
            'order_arrival_rate': 10.0,  # Orders per second
            'cancellation_rate': 0.3,    # Fraction of orders cancelled
            'market_order_ratio': 0.2,   # Fraction of market orders
            'spread_mean_reversion': 0.1, # Speed of spread mean reversion
            'volatility_clustering': 0.8  # Volatility clustering parameter
        }
        
        self.recent_volatility = 0.01
        self.target_spread = 0.05
    
    def simulate_order_flow(self, current_time: datetime, 
                          market_depth: MarketDepth,
                          duration_seconds: int = 1) -> List[Order]:
        """Simulate order flow for a given duration."""
        
        orders = []
        
        # Calculate number of orders to generate
        num_orders = np.random.poisson(
            self.dynamics_params['order_arrival_rate'] * duration_seconds
        )
        
        for i in range(num_orders):
            order = self._generate_random_order(current_time, market_depth)
            if order:
                orders.append(order)
        
        return orders
    
    def _generate_random_order(self, timestamp: datetime, 
                             market_depth: MarketDepth) -> Optional[Order]:
        """Generate a random order based on current market state."""
        
        if not market_depth.bids or not market_depth.asks:
            return None
        
        best_bid = market_depth.bids[0][0]
        best_ask = market_depth.asks[0][0]
        mid_price = (best_bid + best_ask) / 2
        
        # Determine order type
        is_market_order = random.random() < self.dynamics_params['market_order_ratio']
        order_type = OrderType.MARKET if is_market_order else OrderType.LIMIT
        
        # Determine side
        side = OrderSide.BUY if random.random() < 0.5 else OrderSide.SELL
        
        # Determine quantity (log-normal distribution)
        quantity = int(np.random.lognormal(mean=5, sigma=1))
        quantity = max(quantity, 1)
        
        # Determine price for limit orders
        if order_type == OrderType.LIMIT:
            if side == OrderSide.BUY:
                # Buy orders typically below mid price
                price_offset = np.random.exponential(0.01) * mid_price
                price = mid_price - price_offset
                price = max(price, best_bid - 0.1)  # Not too far from best bid
            else:
                # Sell orders typically above mid price
                price_offset = np.random.exponential(0.01) * mid_price
                price = mid_price + price_offset
                price = min(price, best_ask + 0.1)  # Not too far from best ask
            
            price = round(price, 2)
        else:
            price = 0.0  # Market orders don't have a price
        
        order_id = f"order_{timestamp.timestamp()}_{i}_{random.randint(1000, 9999)}"
        
        return Order(
            order_id=order_id,
            symbol=market_depth.symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            timestamp=timestamp
        )
    
    def update_spread_dynamics(self, market_depth: MarketDepth, 
                             recent_trade_volume: int):
        """Update spread based on market dynamics."""
        
        if not market_depth.bids or not market_depth.asks:
            return
        
        current_spread = market_depth.get_spread()
        
        # Mean reversion towards target spread
        spread_adjustment = (self.target_spread - current_spread) * \
                          self.dynamics_params['spread_mean_reversion']
        
        # Volume impact on spread
        volume_impact = min(recent_trade_volume / 10000, 0.1)  # Cap at 10bps
        
        # Volatility impact
        volatility_impact = self.recent_volatility * 0.5
        
        new_spread = current_spread + spread_adjustment + volume_impact + volatility_impact
        new_spread = max(new_spread, 0.01)  # Minimum spread of 1 paisa
        
        # Update target spread based on volatility clustering
        self.target_spread = (self.target_spread * self.dynamics_params['volatility_clustering'] + 
                            new_spread * (1 - self.dynamics_params['volatility_clustering']))


class MarketMicrostructureSimulator:
    """Main class for market microstructure simulation."""
    
    def __init__(self, symbols: List[str]):
        self.symbols = symbols
        self.queue_model = QueuePositionModel()
        self.impact_model = MarketImpactModel()
        self.fill_simulator = PartialFillSimulator()
        self.order_book_dynamics = OrderBookDynamics()
        
        self.active_orders: Dict[str, Order] = {}
        self.order_history: List[Dict] = []
        self.fill_history: List[Dict] = []
        
    def submit_order(self, order: Order) -> str:
        """Submit an order to the simulator."""
        
        self.active_orders[order.order_id] = order
        
        # Add to queue for limit orders
        if order.order_type == OrderType.LIMIT:
            position = self.queue_model.add_order_to_queue(order)
            logger.info(f"Order {order.order_id} added to queue at position {position}")
        
        # Record order submission
        self.order_history.append({
            'timestamp': order.timestamp,
            'order_id': order.order_id,
            'action': 'submitted',
            'details': order.__dict__.copy()
        })
        
        return order.order_id
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        
        if order_id in self.active_orders:
            order = self.active_orders[order_id]
            order.status = 'cancelled'
            
            # Remove from queue
            self.queue_model.remove_order(order_id)
            
            # Remove from active orders
            del self.active_orders[order_id]
            
            # Record cancellation
            self.order_history.append({
                'timestamp': datetime.now(),
                'order_id': order_id,
                'action': 'cancelled',
                'details': {}
            })
            
            return True
        
        return False
    
    def process_market_tick(self, tick: TickData, market_depth: MarketDepth):
        """Process a market tick and simulate order interactions."""
        
        # Simulate order book dynamics
        new_orders = self.order_book_dynamics.simulate_order_flow(
            tick.timestamp, market_depth, 1
        )
        
        for order in new_orders:
            self.submit_order(order)
        
        # Process existing orders
        self._process_existing_orders(tick, market_depth)
        
        # Update market dynamics
        self.order_book_dynamics.update_spread_dynamics(
            market_depth, tick.quantity
        )
    
    def _process_existing_orders(self, tick: TickData, market_depth: MarketDepth):
        """Process existing orders for potential fills."""
        
        orders_to_remove = []
        
        for order_id, order in self.active_orders.items():
            if order.symbol != tick.symbol:
                continue
            
            # Calculate time in market
            time_in_market = tick.timestamp - order.timestamp
            
            # Try to fill the order
            fill_result = self.fill_simulator.simulate_fill(
                order, market_depth, time_in_market
            )
            
            if fill_result:
                self.fill_history.append({
                    'timestamp': tick.timestamp,
                    'order_id': order_id,
                    'fill_details': fill_result
                })
                
                logger.info(f"Order {order_id} filled: {fill_result}")
            
            # Remove completed orders
            if order.is_filled() or order.status == 'cancelled':
                orders_to_remove.append(order_id)
        
        # Clean up completed orders
        for order_id in orders_to_remove:
            if order_id in self.active_orders:
                del self.active_orders[order_id]
    
    def get_order_status(self, order_id: str) -> Optional[Dict]:
        """Get current status of an order."""
        
        if order_id in self.active_orders:
            order = self.active_orders[order_id]
            queue_position = self.queue_model.get_queue_position(order_id)
            
            return {
                'order': order.__dict__.copy(),
                'queue_position': queue_position,
                'status': order.status
            }
        
        return None
    
    def get_fill_history(self, order_id: str = None) -> List[Dict]:
        """Get fill history for an order or all orders."""
        
        if order_id:
            return [fill for fill in self.fill_history 
                   if fill['order_id'] == order_id]
        
        return self.fill_history.copy()
    
    def get_statistics(self) -> Dict:
        """Get simulation statistics."""
        
        total_orders = len(self.order_history)
        total_fills = len(self.fill_history)
        active_orders = len(self.active_orders)
        
        # Calculate fill rate
        submitted_orders = len([h for h in self.order_history 
                              if h['action'] == 'submitted'])
        fill_rate = total_fills / max(submitted_orders, 1)
        
        return {
            'total_orders_submitted': submitted_orders,
            'total_fills': total_fills,
            'active_orders': active_orders,
            'fill_rate': fill_rate,
            'average_queue_position': self._calculate_avg_queue_position()
        }
    
    def _calculate_avg_queue_position(self) -> float:
        """Calculate average queue position for active orders."""
        
        positions = []
        for order_id in self.active_orders:
            position = self.queue_model.get_queue_position(order_id)
            if position >= 0:
                positions.append(position)
        
        return np.mean(positions) if positions else 0.0


# Example usage and testing
if __name__ == "__main__":
    from .tick_engine import TickDataGenerator, TickEngine
    
    # Create simulator
    simulator = MarketMicrostructureSimulator(["RELIANCE"])
    
    # Create tick engine
    engine = TickEngine(["RELIANCE"])
    
    # Generate sample data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(minutes=30)
    
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, end_time, 2500.0)
    
    # Submit some test orders
    test_order = Order(
        order_id="test_001",
        symbol="RELIANCE",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=100,
        price=2499.50,
        timestamp=start_time
    )
    
    simulator.submit_order(test_order)
    
    # Process ticks with microstructure simulation
    for tick in ticks[:100]:  # Process first 100 ticks
        engine.process_tick(tick)
        market_depth = engine.get_market_depth("RELIANCE")
        
        if market_depth:
            simulator.process_market_tick(tick, market_depth)
    
    # Get statistics
    stats = simulator.get_statistics()
    print("Microstructure Simulation Statistics:")
    for key, value in stats.items():
        print(f"{key}: {value}")
    
    # Get order status
    status = simulator.get_order_status("test_001")
    if status:
        print(f"\nTest order status: {status['status']}")
        print(f"Queue position: {status['queue_position']}")
    
    # Get fill history
    fills = simulator.get_fill_history()
    print(f"\nTotal fills: {len(fills)}")