"""
Dark pool and block deal simulation for institutional trading.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Set
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import random
from collections import defaultdict

logger = logging.getLogger(__name__)


class DarkPoolType(Enum):
    """Types of dark pools."""
    CROSSING_NETWORK = "crossing_network"
    INTERNALIZATION = "internalization"
    EXCHANGE_DARK = "exchange_dark"
    CONSORTIUM = "consortium"
    INDEPENDENT = "independent"


class MatchingAlgorithm(Enum):
    """Dark pool matching algorithms."""
    MIDPOINT = "midpoint"
    LAST_SALE = "last_sale"
    BETTER_OF_NBBO = "better_of_nbbo"
    PEGGED_TO_PRIMARY = "pegged_to_primary"
    TIME_WEIGHTED = "time_weighted"


class OrderInteractionType(Enum):
    """Types of order interactions in dark pools."""
    NATURAL = "natural"  # Client vs client
    INTERNALIZED = "internalized"  # Against house inventory
    CROSSED = "crossed"  # Crossed with lit market
    BLOCK_NETWORK = "block_network"  # Block trading network


@dataclass
class DarkPoolOrder:
    """Represents an order in a dark pool."""
    order_id: str
    symbol: str
    side: str  # 'buy' or 'sell'
    quantity: int
    order_type: str  # 'market', 'limit', 'midpoint'
    limit_price: Optional[float] = None
    minimum_quantity: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    client_id: str = ""
    is_institutional: bool = True
    time_in_force: str = "DAY"  # DAY, IOC, FOK
    
    def __post_init__(self):
        if self.minimum_quantity == 0:
            self.minimum_quantity = max(1, self.quantity // 10)  # 10% minimum


@dataclass
class DarkPoolExecution:
    """Represents an execution in a dark pool."""
    execution_id: str
    buy_order_id: str
    sell_order_id: str
    symbol: str
    quantity: int
    price: float
    timestamp: datetime
    dark_pool_id: str
    matching_algorithm: MatchingAlgorithm
    interaction_type: OrderInteractionType
    is_block_trade: bool = False
    
    def to_dict(self) -> Dict:
        return {
            'execution_id': self.execution_id,
            'buy_order_id': self.buy_order_id,
            'sell_order_id': self.sell_order_id,
            'symbol': self.symbol,
            'quantity': self.quantity,
            'price': self.price,
            'timestamp': self.timestamp,
            'dark_pool_id': self.dark_pool_id,
            'matching_algorithm': self.matching_algorithm.value,
            'interaction_type': self.interaction_type.value,
            'is_block_trade': self.is_block_trade
        }


class DarkPoolSimulator:
    """Simulates dark pool trading dynamics."""
    
    def __init__(self, pool_id: str, pool_type: DarkPoolType,
                 matching_algorithm: MatchingAlgorithm = MatchingAlgorithm.MIDPOINT):
        self.pool_id = pool_id
        self.pool_type = pool_type
        self.matching_algorithm = matching_algorithm
        
        # Order management
        self.buy_orders: Dict[str, List[DarkPoolOrder]] = defaultdict(list)
        self.sell_orders: Dict[str, List[DarkPoolOrder]] = defaultdict(list)
        self.executions: List[DarkPoolExecution] = []
        
        # Pool characteristics
        self.participation_rate = 0.15  # 15% of market volume
        self.minimum_block_size = 10000  # Minimum size for block trades
        self.internalization_rate = 0.3  # 30% of orders internalized
        
        # Market data
        self.market_prices: Dict[str, float] = {}
        self.market_spreads: Dict[str, float] = {}
        
        # Statistics
        self.total_volume = 0
        self.total_executions = 0
        self.average_trade_size = 0
    
    def add_order(self, order: DarkPoolOrder) -> bool:
        """Add order to dark pool."""
        
        symbol = order.symbol
        
        if order.side.lower() == 'buy':
            self.buy_orders[symbol].append(order)
        else:
            self.sell_orders[symbol].append(order)
        
        # Try to match immediately
        executions = self._attempt_matching(symbol)
        
        logger.info(f"Added order {order.order_id} to {self.pool_id}: "
                   f"{order.side} {order.quantity} {symbol}")
        
        return len(executions) > 0
    
    def update_market_data(self, symbol: str, price: float, spread: float):
        """Update market data for pricing."""
        self.market_prices[symbol] = price
        self.market_spreads[symbol] = spread
    
    def _attempt_matching(self, symbol: str) -> List[DarkPoolExecution]:
        """Attempt to match orders for a symbol."""
        
        executions = []
        buy_orders = self.buy_orders[symbol]
        sell_orders = self.sell_orders[symbol]
        
        if not buy_orders or not sell_orders:
            return executions
        
        # Sort orders by priority (time, then size)
        buy_orders.sort(key=lambda x: (x.timestamp, -x.quantity))
        sell_orders.sort(key=lambda x: (x.timestamp, -x.quantity))
        
        i, j = 0, 0
        while i < len(buy_orders) and j < len(sell_orders):
            buy_order = buy_orders[i]
            sell_order = sell_orders[j]
            
            # Check if orders can match
            if self._can_match(buy_order, sell_order, symbol):
                execution = self._execute_match(buy_order, sell_order, symbol)
                if execution:
                    executions.append(execution)
                    
                    # Remove fully filled orders
                    if buy_order.quantity == 0:
                        buy_orders.pop(i)
                    else:
                        i += 1
                    
                    if sell_order.quantity == 0:
                        sell_orders.pop(j)
                    else:
                        j += 1
                else:
                    i += 1
            else:
                i += 1
        
        return executions
    
    def _can_match(self, buy_order: DarkPoolOrder, sell_order: DarkPoolOrder,
                   symbol: str) -> bool:
        """Check if two orders can be matched."""
        
        # Basic checks
        if buy_order.symbol != sell_order.symbol:
            return False
        
        if buy_order.side == sell_order.side:
            return False
        
        # Minimum quantity check
        potential_quantity = min(buy_order.quantity, sell_order.quantity)
        if (potential_quantity < buy_order.minimum_quantity or
            potential_quantity < sell_order.minimum_quantity):
            return False
        
        # Price check for limit orders
        if buy_order.limit_price and sell_order.limit_price:
            if buy_order.limit_price < sell_order.limit_price:
                return False
        
        return True
    
    def _execute_match(self, buy_order: DarkPoolOrder, sell_order: DarkPoolOrder,
                      symbol: str) -> Optional[DarkPoolExecution]:
        """Execute a match between two orders."""
        
        # Determine execution quantity
        execution_quantity = min(buy_order.quantity, sell_order.quantity)
        
        # Determine execution price based on matching algorithm
        execution_price = self._calculate_execution_price(
            buy_order, sell_order, symbol
        )
        
        if execution_price <= 0:
            return None
        
        # Create execution
        execution_id = f"exec_{self.pool_id}_{datetime.now().timestamp()}"
        
        # Determine interaction type
        interaction_type = self._determine_interaction_type(buy_order, sell_order)
        
        execution = DarkPoolExecution(
            execution_id=execution_id,
            buy_order_id=buy_order.order_id,
            sell_order_id=sell_order.order_id,
            symbol=symbol,
            quantity=execution_quantity,
            price=execution_price,
            timestamp=datetime.now(),
            dark_pool_id=self.pool_id,
            matching_algorithm=self.matching_algorithm,
            interaction_type=interaction_type,
            is_block_trade=execution_quantity >= self.minimum_block_size
        )
        
        # Update orders
        buy_order.quantity -= execution_quantity
        sell_order.quantity -= execution_quantity
        
        # Update statistics
        self.total_volume += execution_quantity
        self.total_executions += 1
        self.average_trade_size = self.total_volume / self.total_executions
        
        self.executions.append(execution)
        
        logger.info(f"Executed in {self.pool_id}: {execution_quantity} {symbol} @ {execution_price:.2f}")
        
        return execution
    
    def _calculate_execution_price(self, buy_order: DarkPoolOrder,
                                 sell_order: DarkPoolOrder, symbol: str) -> float:
        """Calculate execution price based on matching algorithm."""
        
        market_price = self.market_prices.get(symbol, 0)
        spread = self.market_spreads.get(symbol, 0)
        
        if market_price == 0:
            return 0
        
        if self.matching_algorithm == MatchingAlgorithm.MIDPOINT:
            return market_price
        
        elif self.matching_algorithm == MatchingAlgorithm.LAST_SALE:
            return market_price
        
        elif self.matching_algorithm == MatchingAlgorithm.BETTER_OF_NBBO:
            # Price improvement over NBBO
            bid = market_price - spread / 2
            ask = market_price + spread / 2
            improvement = spread * 0.1  # 10% of spread improvement
            
            return market_price - improvement if buy_order.quantity > sell_order.quantity else market_price + improvement
        
        elif self.matching_algorithm == MatchingAlgorithm.PEGGED_TO_PRIMARY:
            # Small random variation around market price
            return market_price + np.random.normal(0, spread * 0.05)
        
        else:  # TIME_WEIGHTED
            # Weighted average based on order arrival times
            time_diff = abs((buy_order.timestamp - sell_order.timestamp).total_seconds())
            weight = 1 / (1 + time_diff / 3600)  # Decay over hours
            
            if buy_order.limit_price and sell_order.limit_price:
                return (buy_order.limit_price * weight + 
                       sell_order.limit_price * (1 - weight))
            else:
                return market_price
    
    def _determine_interaction_type(self, buy_order: DarkPoolOrder,
                                  sell_order: DarkPoolOrder) -> OrderInteractionType:
        """Determine the type of order interaction."""
        
        # Check if one order is from house inventory
        if (buy_order.client_id == "HOUSE" or sell_order.client_id == "HOUSE"):
            return OrderInteractionType.INTERNALIZED
        
        # Check if it's a block trade
        total_quantity = min(buy_order.quantity, sell_order.quantity)
        if total_quantity >= self.minimum_block_size:
            return OrderInteractionType.BLOCK_NETWORK
        
        # Check if both are institutional
        if buy_order.is_institutional and sell_order.is_institutional:
            return OrderInteractionType.NATURAL
        
        return OrderInteractionType.CROSSED
    
    def get_statistics(self) -> Dict[str, Union[int, float]]:
        """Get dark pool statistics."""
        
        if not self.executions:
            return {}
        
        # Calculate statistics
        block_trades = sum(1 for exec in self.executions if exec.is_block_trade)
        natural_trades = sum(1 for exec in self.executions 
                           if exec.interaction_type == OrderInteractionType.NATURAL)
        
        total_value = sum(exec.quantity * exec.price for exec in self.executions)
        
        return {
            'pool_id': self.pool_id,
            'pool_type': self.pool_type.value,
            'total_executions': self.total_executions,
            'total_volume': self.total_volume,
            'total_value': total_value,
            'average_trade_size': self.average_trade_size,
            'block_trades': block_trades,
            'block_trade_percentage': (block_trades / self.total_executions) * 100,
            'natural_trades': natural_trades,
            'natural_trade_percentage': (natural_trades / self.total_executions) * 100,
            'active_buy_orders': sum(len(orders) for orders in self.buy_orders.values()),
            'active_sell_orders': sum(len(orders) for orders in self.sell_orders.values())
        }


class BlockDealSimulator:
    """Simulates block deal trading outside regular market hours."""
    
    def __init__(self):
        self.block_deals: List[Dict] = []
        self.minimum_deal_size = 500000  # ₹5 lakh minimum
        self.deal_window_start = datetime.now().replace(hour=9, minute=0)
        self.deal_window_end = datetime.now().replace(hour=9, minute=15)
        
    def create_block_deal(self, symbol: str, quantity: int, price: float,
                         buyer_id: str, seller_id: str,
                         timestamp: datetime = None) -> str:
        """Create a block deal."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        deal_value = quantity * price
        
        if deal_value < self.minimum_deal_size:
            raise ValueError(f"Deal value {deal_value} below minimum {self.minimum_deal_size}")
        
        deal_id = f"block_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
        
        deal = {
            'deal_id': deal_id,
            'symbol': symbol,
            'quantity': quantity,
            'price': price,
            'deal_value': deal_value,
            'buyer_id': buyer_id,
            'seller_id': seller_id,
            'timestamp': timestamp,
            'status': 'executed'
        }
        
        self.block_deals.append(deal)
        
        logger.info(f"Block deal executed: {deal_id} - {quantity} {symbol} @ {price:.2f}")
        
        return deal_id
    
    def get_block_deals(self, symbol: str = None, 
                       start_date: datetime = None,
                       end_date: datetime = None) -> List[Dict]:
        """Get block deals with optional filters."""
        
        deals = self.block_deals
        
        if symbol:
            deals = [d for d in deals if d['symbol'] == symbol]
        
        if start_date:
            deals = [d for d in deals if d['timestamp'] >= start_date]
        
        if end_date:
            deals = [d for d in deals if d['timestamp'] <= end_date]
        
        return deals
    
    def get_block_deal_statistics(self) -> Dict[str, Union[int, float]]:
        """Get block deal statistics."""
        
        if not self.block_deals:
            return {}
        
        total_deals = len(self.block_deals)
        total_value = sum(deal['deal_value'] for deal in self.block_deals)
        total_quantity = sum(deal['quantity'] for deal in self.block_deals)
        
        avg_deal_size = total_quantity / total_deals
        avg_deal_value = total_value / total_deals
        
        # Group by symbol
        symbol_stats = defaultdict(lambda: {'count': 0, 'value': 0, 'quantity': 0})
        for deal in self.block_deals:
            symbol = deal['symbol']
            symbol_stats[symbol]['count'] += 1
            symbol_stats[symbol]['value'] += deal['deal_value']
            symbol_stats[symbol]['quantity'] += deal['quantity']
        
        return {
            'total_deals': total_deals,
            'total_value': total_value,
            'total_quantity': total_quantity,
            'average_deal_size': avg_deal_size,
            'average_deal_value': avg_deal_value,
            'unique_symbols': len(symbol_stats),
            'symbol_breakdown': dict(symbol_stats)
        }


class CrossingNetwork:
    """Implements crossing network functionality."""
    
    def __init__(self, network_id: str):
        self.network_id = network_id
        self.crossing_sessions = []  # List of crossing times
        self.orders: Dict[str, List[DarkPoolOrder]] = defaultdict(list)
        self.crosses: List[Dict] = []
        
        # Default crossing sessions (e.g., every 15 minutes)
        self._setup_crossing_sessions()
    
    def _setup_crossing_sessions(self):
        """Setup regular crossing sessions."""
        base_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
        
        # Create crossing sessions every 15 minutes during market hours
        for hour in range(9, 16):
            for minute in [15, 30, 45]:
                if hour == 15 and minute > 30:  # Market closes at 3:30
                    break
                session_time = base_time.replace(hour=hour, minute=minute)
                self.crossing_sessions.append(session_time)
    
    def add_crossing_order(self, order: DarkPoolOrder):
        """Add order for next crossing session."""
        self.orders[order.symbol].append(order)
        logger.info(f"Added crossing order {order.order_id} for {order.symbol}")
    
    def execute_crossing_session(self, session_time: datetime,
                               market_prices: Dict[str, float]) -> List[Dict]:
        """Execute a crossing session."""
        
        session_crosses = []
        
        for symbol, orders in self.orders.items():
            if not orders:
                continue
            
            # Separate buy and sell orders
            buy_orders = [o for o in orders if o.side.lower() == 'buy']
            sell_orders = [o for o in orders if o.side.lower() == 'sell']
            
            if not buy_orders or not sell_orders:
                continue
            
            # Calculate total buy and sell quantities
            total_buy_qty = sum(o.quantity for o in buy_orders)
            total_sell_qty = sum(o.quantity for o in sell_orders)
            
            # Determine crossing quantity and price
            crossing_qty = min(total_buy_qty, total_sell_qty)
            crossing_price = market_prices.get(symbol, 0)
            
            if crossing_qty > 0 and crossing_price > 0:
                cross_id = f"cross_{self.network_id}_{session_time.strftime('%Y%m%d_%H%M')}"
                
                cross = {
                    'cross_id': cross_id,
                    'symbol': symbol,
                    'crossing_time': session_time,
                    'crossing_price': crossing_price,
                    'crossing_quantity': crossing_qty,
                    'buy_orders': len(buy_orders),
                    'sell_orders': len(sell_orders),
                    'imbalance': abs(total_buy_qty - total_sell_qty)
                }
                
                session_crosses.append(cross)
                self.crosses.append(cross)
                
                # Clear crossed orders (simplified - in reality would partially fill)
                self.orders[symbol] = []
                
                logger.info(f"Crossing executed: {crossing_qty} {symbol} @ {crossing_price:.2f}")
        
        return session_crosses
    
    def get_crossing_statistics(self) -> Dict[str, Union[int, float]]:
        """Get crossing network statistics."""
        
        if not self.crosses:
            return {}
        
        total_crosses = len(self.crosses)
        total_quantity = sum(cross['crossing_quantity'] for cross in self.crosses)
        total_value = sum(cross['crossing_quantity'] * cross['crossing_price'] 
                         for cross in self.crosses)
        
        avg_cross_size = total_quantity / total_crosses
        avg_imbalance = sum(cross['imbalance'] for cross in self.crosses) / total_crosses
        
        return {
            'network_id': self.network_id,
            'total_crosses': total_crosses,
            'total_quantity': total_quantity,
            'total_value': total_value,
            'average_cross_size': avg_cross_size,
            'average_imbalance': avg_imbalance,
            'crossing_sessions': len(self.crossing_sessions)
        }


# Example usage and testing
if __name__ == "__main__":
    # Create dark pool
    dark_pool = DarkPoolSimulator(
        pool_id="INSTITUTIONAL_POOL_1",
        pool_type=DarkPoolType.CROSSING_NETWORK,
        matching_algorithm=MatchingAlgorithm.MIDPOINT
    )
    
    # Update market data
    dark_pool.update_market_data("RELIANCE", 2500.0, 1.0)
    dark_pool.update_market_data("TCS", 3500.0, 1.5)
    
    print("=== Dark Pool Simulation ===")
    
    # Create sample orders
    orders = [
        DarkPoolOrder(
            order_id="buy_001",
            symbol="RELIANCE",
            side="buy",
            quantity=5000,
            order_type="midpoint",
            client_id="INSTITUTION_A",
            is_institutional=True
        ),
        DarkPoolOrder(
            order_id="sell_001",
            symbol="RELIANCE",
            side="sell",
            quantity=3000,
            order_type="midpoint",
            client_id="INSTITUTION_B",
            is_institutional=True
        ),
        DarkPoolOrder(
            order_id="buy_002",
            symbol="RELIANCE",
            side="buy",
            quantity=15000,  # Block size
            order_type="midpoint",
            client_id="INSTITUTION_C",
            is_institutional=True
        ),
        DarkPoolOrder(
            order_id="sell_002",
            symbol="RELIANCE",
            side="sell",
            quantity=12000,  # Block size
            order_type="midpoint",
            client_id="INSTITUTION_D",
            is_institutional=True
        )
    ]
    
    # Add orders to dark pool
    for order in orders:
        matched = dark_pool.add_order(order)
        print(f"Order {order.order_id} matched: {matched}")
    
    # Get dark pool statistics
    stats = dark_pool.get_statistics()
    print(f"\n=== Dark Pool Statistics ===")
    for key, value in stats.items():
        print(f"{key}: {value}")
    
    # Test block deal simulator
    print(f"\n=== Block Deal Simulation ===")
    block_simulator = BlockDealSimulator()
    
    # Create block deals
    deal1 = block_simulator.create_block_deal(
        symbol="TCS",
        quantity=1000,
        price=3500.0,
        buyer_id="MUTUAL_FUND_A",
        seller_id="INSURANCE_CO_B"
    )
    
    deal2 = block_simulator.create_block_deal(
        symbol="RELIANCE",
        quantity=2000,
        price=2500.0,
        buyer_id="PENSION_FUND_C",
        seller_id="HEDGE_FUND_D"
    )
    
    # Get block deal statistics
    block_stats = block_simulator.get_block_deal_statistics()
    print(f"Block Deal Statistics:")
    for key, value in block_stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for k, v in value.items():
                print(f"  {k}: {v}")
        else:
            print(f"{key}: {value}")
    
    # Test crossing network
    print(f"\n=== Crossing Network Simulation ===")
    crossing_network = CrossingNetwork("INSTITUTIONAL_CROSSING")
    
    # Add crossing orders
    crossing_orders = [
        DarkPoolOrder(
            order_id="cross_buy_001",
            symbol="RELIANCE",
            side="buy",
            quantity=8000,
            order_type="market",
            client_id="PENSION_FUND_A"
        ),
        DarkPoolOrder(
            order_id="cross_sell_001",
            symbol="RELIANCE",
            side="sell",
            quantity=6000,
            order_type="market",
            client_id="INSURANCE_CO_A"
        )
    ]
    
    for order in crossing_orders:
        crossing_network.add_crossing_order(order)
    
    # Execute crossing session
    session_time = datetime.now().replace(hour=10, minute=30)
    market_prices = {"RELIANCE": 2500.0, "TCS": 3500.0}
    
    crosses = crossing_network.execute_crossing_session(session_time, market_prices)
    print(f"Executed {len(crosses)} crosses")
    
    for cross in crosses:
        print(f"Cross: {cross['crossing_quantity']} {cross['symbol']} @ {cross['crossing_price']:.2f}")
    
    # Get crossing statistics
    crossing_stats = crossing_network.get_crossing_statistics()
    print(f"\nCrossing Network Statistics:")
    for key, value in crossing_stats.items():
        print(f"{key}: {value}")
    
    # Export executions to DataFrame
    if dark_pool.executions:
        executions_data = [exec.to_dict() for exec in dark_pool.executions]
        executions_df = pd.DataFrame(executions_data)
        print(f"\n=== Dark Pool Executions ===")
        print(executions_df[['symbol', 'quantity', 'price', 'interaction_type', 'is_block_trade']].to_string())