"""
Advanced market simulator integrating all market dynamics components.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Set
from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from enum import Enum
import logging
from collections import defaultdict

from .circuit_breakers import CircuitBreakerManager, CircuitBreakerEvent
from .trading_halts import TradingHaltManager, HaltEvent
from .liquidity_modeling import HistoricalLiquidityModel, LiquidityMetrics
from .dark_pools import DarkPoolSimulator, BlockDealSimulator, CrossingNetwork
from .corporate_actions import CorporateActionManager, CorporateActionEvent

logger = logging.getLogger(__name__)


class MarketState(Enum):
    """Overall market state."""
    NORMAL = "normal"
    VOLATILE = "volatile"
    STRESSED = "stressed"
    CRISIS = "crisis"
    RECOVERY = "recovery"


class MarketEventType(Enum):
    """Types of market events."""
    CIRCUIT_BREAKER = "circuit_breaker"
    TRADING_HALT = "trading_halt"
    CORPORATE_ACTION = "corporate_action"
    LIQUIDITY_CRISIS = "liquidity_crisis"
    DARK_POOL_EXECUTION = "dark_pool_execution"
    BLOCK_DEAL = "block_deal"
    MARKET_MANIPULATION = "market_manipulation"
    SYSTEM_FAILURE = "system_failure"


@dataclass
class MarketEvent:
    """Represents a market event."""
    event_id: str
    event_type: MarketEventType
    timestamp: datetime
    affected_symbols: Set[str]
    severity: str  # low, medium, high, critical
    description: str
    impact_duration_minutes: int = 0
    metadata: Dict = field(default_factory=dict)


@dataclass
class SimulationConfig:
    """Configuration for market simulation."""
    # Circuit breaker settings
    enable_circuit_breakers: bool = True
    enable_trading_halts: bool = True
    
    # Liquidity modeling
    enable_liquidity_modeling: bool = True
    liquidity_stress_probability: float = 0.01  # 1% chance per day
    
    # Dark pools
    enable_dark_pools: bool = True
    dark_pool_participation_rate: float = 0.15  # 15% of volume
    
    # Corporate actions
    enable_corporate_actions: bool = True
    
    # Market stress simulation
    enable_market_stress: bool = True
    stress_event_probability: float = 0.005  # 0.5% chance per day
    
    # System failures
    enable_system_failures: bool = False
    system_failure_probability: float = 0.001  # 0.1% chance per day


class AdvancedMarketSimulator:
    """Advanced market simulator with comprehensive market dynamics."""
    
    def __init__(self, symbols: List[str], config: SimulationConfig = None):
        self.symbols = symbols
        self.config = config or SimulationConfig()
        
        # Initialize components
        self.circuit_breaker_manager = CircuitBreakerManager()
        self.trading_halt_manager = TradingHaltManager()
        self.liquidity_model = HistoricalLiquidityModel()
        self.corporate_action_manager = CorporateActionManager()
        
        # Dark pools
        self.dark_pools: Dict[str, DarkPoolSimulator] = {}
        self.block_deal_simulator = BlockDealSimulator()
        self.crossing_networks: Dict[str, CrossingNetwork] = {}
        
        # Market state
        self.current_market_state = MarketState.NORMAL
        self.market_events: List[MarketEvent] = []
        self.market_data: Dict[str, Dict] = {}
        
        # Statistics
        self.simulation_stats = {
            'total_events': 0,
            'circuit_breaker_events': 0,
            'trading_halt_events': 0,
            'dark_pool_executions': 0,
            'corporate_actions': 0,
            'liquidity_crises': 0
        }
        
        self._initialize_components()
    
    def _initialize_components(self):
        """Initialize all simulation components."""
        
        # Initialize circuit breakers for all symbols
        if self.config.enable_circuit_breakers:
            for symbol in self.symbols:
                # Assume Group A stocks with 20% circuit limits
                self.circuit_breaker_manager.add_stock_breaker(symbol, "A", 1000.0)
            
            # Add index circuit breaker
            self.circuit_breaker_manager.add_index_breaker("NIFTY50", 18000.0)
        
        # Initialize dark pools
        if self.config.enable_dark_pools:
            # Create institutional dark pool
            institutional_pool = DarkPoolSimulator(
                pool_id="INSTITUTIONAL_POOL",
                pool_type=DarkPoolType.CROSSING_NETWORK
            )
            self.dark_pools["INSTITUTIONAL"] = institutional_pool
            
            # Create crossing network
            crossing_network = CrossingNetwork("MAIN_CROSSING")
            self.crossing_networks["MAIN"] = crossing_network
        
        # Add sector mappings for trading halts
        sectors = {
            "RELIANCE": "Energy", "ONGC": "Energy",
            "TCS": "IT", "INFY": "IT", "WIPRO": "IT",
            "HDFC": "Banking", "ICICI": "Banking", "SBI": "Banking"
        }
        
        for symbol, sector in sectors.items():
            if symbol in self.symbols:
                self.trading_halt_manager.add_sector_mapping(symbol, sector)
        
        logger.info(f"Initialized market simulator for {len(self.symbols)} symbols")
    
    def update_market_data(self, symbol: str, price: float, volume: int,
                          bid: float = None, ask: float = None,
                          timestamp: datetime = None):
        """Update market data for a symbol."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        # Store market data
        self.market_data[symbol] = {
            'price': price,
            'volume': volume,
            'bid': bid or price - 0.5,
            'ask': ask or price + 0.5,
            'timestamp': timestamp,
            'spread': (ask or price + 0.5) - (bid or price - 0.5)
        }
        
        # Update dark pools
        if self.config.enable_dark_pools:
            for dark_pool in self.dark_pools.values():
                dark_pool.update_market_data(symbol, price, 1.0)
    
    def process_market_tick(self, symbol: str, price: float, volume: int,
                           timestamp: datetime = None) -> List[MarketEvent]:
        """Process a market tick and simulate all market dynamics."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        events = []
        
        # Update market data
        self.update_market_data(symbol, price, volume, timestamp=timestamp)
        
        # Check circuit breakers
        if self.config.enable_circuit_breakers:
            cb_events = self.circuit_breaker_manager.check_all_breakers(symbol, price, timestamp)
            for cb_event in cb_events:
                market_event = self._create_market_event_from_circuit_breaker(cb_event)
                events.append(market_event)
        
        # Check for trading halts (volatility-based)
        if self.config.enable_trading_halts:
            halt_event = self._check_volatility_halt(symbol, price, timestamp)
            if halt_event:
                events.append(halt_event)
        
        # Update liquidity model
        if self.config.enable_liquidity_modeling:
            liquidity_event = self._update_liquidity_model(symbol, price, volume, timestamp)
            if liquidity_event:
                events.append(liquidity_event)
        
        # Process dark pool activity
        if self.config.enable_dark_pools:
            dark_pool_events = self._process_dark_pool_activity(symbol, price, volume, timestamp)
            events.extend(dark_pool_events)
        
        # Check for market stress events
        if self.config.enable_market_stress:
            stress_event = self._check_market_stress(symbol, price, timestamp)
            if stress_event:
                events.append(stress_event)
        
        # Auto-resume expired halts
        self.trading_halt_manager.auto_resume_expired_halts(timestamp)
        
        # Update statistics
        self.simulation_stats['total_events'] += len(events)
        
        return events
    
    def _create_market_event_from_circuit_breaker(self, cb_event: CircuitBreakerEvent) -> MarketEvent:
        """Create market event from circuit breaker event."""
        
        event_id = f"cb_{cb_event.symbol}_{cb_event.trigger_time.strftime('%Y%m%d_%H%M%S')}"
        
        severity = "high" if "index" in cb_event.breaker_type.value else "medium"
        
        market_event = MarketEvent(
            event_id=event_id,
            event_type=MarketEventType.CIRCUIT_BREAKER,
            timestamp=cb_event.trigger_time,
            affected_symbols={cb_event.symbol},
            severity=severity,
            description=f"Circuit breaker triggered: {cb_event.breaker_type.value}",
            impact_duration_minutes=cb_event.halt_duration_minutes,
            metadata={
                'breaker_type': cb_event.breaker_type.value,
                'trigger_price': cb_event.trigger_price,
                'percentage_move': cb_event.percentage_move
            }
        )
        
        self.market_events.append(market_event)
        self.simulation_stats['circuit_breaker_events'] += 1
        
        return market_event
    
    def _check_volatility_halt(self, symbol: str, price: float, 
                              timestamp: datetime) -> Optional[MarketEvent]:
        """Check for volatility-based trading halt."""
        
        # Get recent price history
        if symbol not in self.market_data:
            return None
        
        # Simple volatility check (would be more sophisticated in practice)
        if np.random.random() < 0.001:  # 0.1% chance
            halt_id = self.trading_halt_manager.trigger_volatility_halt(
                symbol, [0.05, -0.03, 0.07, -0.04], timestamp, 0.04
            )
            
            if halt_id:
                event_id = f"halt_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
                
                market_event = MarketEvent(
                    event_id=event_id,
                    event_type=MarketEventType.TRADING_HALT,
                    timestamp=timestamp,
                    affected_symbols={symbol},
                    severity="medium",
                    description=f"Volatility halt triggered for {symbol}",
                    impact_duration_minutes=20,
                    metadata={'halt_id': halt_id}
                )
                
                self.market_events.append(market_event)
                self.simulation_stats['trading_halt_events'] += 1
                
                return market_event
        
        return None
    
    def _update_liquidity_model(self, symbol: str, price: float, volume: int,
                               timestamp: datetime) -> Optional[MarketEvent]:
        """Update liquidity model and check for liquidity crisis."""
        
        # Calculate liquidity metrics
        liquidity_metrics = self.liquidity_model.calculate_liquidity_metrics(
            symbol, timestamp, price, volume
        )
        
        # Check for liquidity crisis
        if (liquidity_metrics.liquidity_score < 0.2 and 
            np.random.random() < self.config.liquidity_stress_probability):
            
            event_id = f"liquidity_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
            
            market_event = MarketEvent(
                event_id=event_id,
                event_type=MarketEventType.LIQUIDITY_CRISIS,
                timestamp=timestamp,
                affected_symbols={symbol},
                severity="high",
                description=f"Liquidity crisis detected for {symbol}",
                impact_duration_minutes=30,
                metadata={
                    'liquidity_score': liquidity_metrics.liquidity_score,
                    'regime': liquidity_metrics.regime.value
                }
            )
            
            self.market_events.append(market_event)
            self.simulation_stats['liquidity_crises'] += 1
            
            return market_event
        
        return None
    
    def _process_dark_pool_activity(self, symbol: str, price: float, volume: int,
                                   timestamp: datetime) -> List[MarketEvent]:
        """Process dark pool activity."""
        
        events = []
        
        # Simulate dark pool orders
        if np.random.random() < self.config.dark_pool_participation_rate:
            
            # Create synthetic dark pool order
            from .dark_pools import DarkPoolOrder
            
            order = DarkPoolOrder(
                order_id=f"dark_{symbol}_{timestamp.timestamp()}",
                symbol=symbol,
                side="buy" if np.random.random() < 0.5 else "sell",
                quantity=int(volume * np.random.uniform(0.1, 0.5)),
                order_type="midpoint",
                timestamp=timestamp
            )
            
            # Add to dark pool
            if "INSTITUTIONAL" in self.dark_pools:
                matched = self.dark_pools["INSTITUTIONAL"].add_order(order)
                
                if matched:
                    event_id = f"dark_exec_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
                    
                    market_event = MarketEvent(
                        event_id=event_id,
                        event_type=MarketEventType.DARK_POOL_EXECUTION,
                        timestamp=timestamp,
                        affected_symbols={symbol},
                        severity="low",
                        description=f"Dark pool execution for {symbol}",
                        metadata={'order_id': order.order_id}
                    )
                    
                    events.append(market_event)
                    self.simulation_stats['dark_pool_executions'] += 1
        
        return events
    
    def _check_market_stress(self, symbol: str, price: float,
                            timestamp: datetime) -> Optional[MarketEvent]:
        """Check for market stress events."""
        
        if np.random.random() < self.config.stress_event_probability:
            
            # Determine stress event type
            stress_types = [
                "flash_crash", "liquidity_drought", "system_overload",
                "news_shock", "regulatory_action"
            ]
            
            stress_type = np.random.choice(stress_types)
            
            event_id = f"stress_{stress_type}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
            
            # Determine affected symbols
            if stress_type in ["flash_crash", "system_overload"]:
                affected_symbols = set(self.symbols)  # Market-wide
                severity = "critical"
                duration = 60
            else:
                affected_symbols = {symbol}  # Symbol-specific
                severity = "high"
                duration = 30
            
            market_event = MarketEvent(
                event_id=event_id,
                event_type=MarketEventType.MARKET_MANIPULATION,
                timestamp=timestamp,
                affected_symbols=affected_symbols,
                severity=severity,
                description=f"Market stress event: {stress_type}",
                impact_duration_minutes=duration,
                metadata={'stress_type': stress_type}
            )
            
            self.market_events.append(market_event)
            
            # Update market state
            if severity == "critical":
                self.current_market_state = MarketState.CRISIS
            elif severity == "high":
                self.current_market_state = MarketState.STRESSED
            
            return market_event
        
        return None
    
    def add_corporate_action(self, action: CorporateActionEvent):
        """Add a corporate action to the simulation."""
        
        if self.config.enable_corporate_actions:
            self.corporate_action_manager.add_corporate_action(action)
            
            event_id = f"ca_{action.symbol}_{action.ex_date.strftime('%Y%m%d')}"
            
            market_event = MarketEvent(
                event_id=event_id,
                event_type=MarketEventType.CORPORATE_ACTION,
                timestamp=datetime.combine(action.ex_date, datetime.min.time()),
                affected_symbols={action.symbol},
                severity="low",
                description=action.description,
                metadata={
                    'action_type': action.action_type.value,
                    'action_id': action.action_id
                }
            )
            
            self.market_events.append(market_event)
            self.simulation_stats['corporate_actions'] += 1
    
    def can_trade_symbol(self, symbol: str, timestamp: datetime = None) -> bool:
        """Check if a symbol can be traded."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        # Check circuit breakers
        if not self.circuit_breaker_manager.can_trade_symbol(symbol, timestamp):
            return False
        
        # Check trading halts
        if self.trading_halt_manager.is_trading_halted(symbol, timestamp):
            return False
        
        return True
    
    def get_market_impact(self, symbol: str, order_size: int, side: str,
                         timestamp: datetime = None) -> float:
        """Get estimated market impact for an order."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if self.config.enable_liquidity_modeling:
            return self.liquidity_model.estimate_market_impact(
                symbol, order_size, side, timestamp
            )
        
        # Default simple impact model
        if symbol in self.market_data:
            price = self.market_data[symbol]['price']
            volume = self.market_data[symbol]['volume']
            participation_rate = order_size / max(volume, 1)
            return 0.1 * np.sqrt(participation_rate) * (1 if side.lower() == 'buy' else -1)
        
        return 0.0
    
    def get_liquidity_metrics(self, symbol: str, timestamp: datetime = None) -> Optional[LiquidityMetrics]:
        """Get current liquidity metrics for a symbol."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if symbol in self.market_data and self.config.enable_liquidity_modeling:
            market_data = self.market_data[symbol]
            return self.liquidity_model.calculate_liquidity_metrics(
                symbol, timestamp, market_data['price'], market_data['volume']
            )
        
        return None
    
    def get_simulation_summary(self) -> Dict:
        """Get comprehensive simulation summary."""
        
        # Circuit breaker statistics
        cb_stats = self.circuit_breaker_manager.get_statistics()
        
        # Trading halt statistics
        halt_stats = self.trading_halt_manager.get_halt_statistics()
        
        # Dark pool statistics
        dark_pool_stats = {}
        for pool_id, pool in self.dark_pools.items():
            dark_pool_stats[pool_id] = pool.get_statistics()
        
        # Block deal statistics
        block_deal_stats = self.block_deal_simulator.get_block_deal_statistics()
        
        # Corporate action statistics
        ca_stats = {
            'total_actions': len(self.corporate_action_manager.corporate_actions),
            'processed_actions': len(self.corporate_action_manager.processed_actions)
        }
        
        return {
            'simulation_stats': self.simulation_stats,
            'market_state': self.current_market_state.value,
            'total_events': len(self.market_events),
            'circuit_breaker_stats': cb_stats,
            'trading_halt_stats': halt_stats,
            'dark_pool_stats': dark_pool_stats,
            'block_deal_stats': block_deal_stats,
            'corporate_action_stats': ca_stats,
            'symbols_tracked': len(self.symbols)
        }
    
    def export_events_to_dataframe(self) -> pd.DataFrame:
        """Export all market events to DataFrame."""
        
        if not self.market_events:
            return pd.DataFrame()
        
        data = []
        for event in self.market_events:
            row = {
                'event_id': event.event_id,
                'event_type': event.event_type.value,
                'timestamp': event.timestamp,
                'affected_symbols': ','.join(event.affected_symbols),
                'severity': event.severity,
                'description': event.description,
                'impact_duration_minutes': event.impact_duration_minutes
            }
            
            # Add metadata as separate columns
            for key, value in event.metadata.items():
                row[f'meta_{key}'] = value
            
            data.append(row)
        
        return pd.DataFrame(data)
    
    def reset_simulation(self):
        """Reset simulation state."""
        
        self.market_events.clear()
        self.market_data.clear()
        self.current_market_state = MarketState.NORMAL
        
        # Reset component states
        self.circuit_breaker_manager.reset_all_for_new_session({})
        self.simulation_stats = {key: 0 for key in self.simulation_stats}
        
        logger.info("Reset market simulation")


# Example usage and testing
if __name__ == "__main__":
    # Create simulation configuration
    config = SimulationConfig(
        enable_circuit_breakers=True,
        enable_trading_halts=True,
        enable_liquidity_modeling=True,
        enable_dark_pools=True,
        enable_corporate_actions=True,
        enable_market_stress=True
    )
    
    # Create market simulator
    symbols = ["RELIANCE", "TCS", "INFY", "HDFC", "ICICI"]
    simulator = AdvancedMarketSimulator(symbols, config)
    
    print("=== Advanced Market Simulation ===")
    
    # Simulate market activity
    base_time = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
    
    # Base prices
    base_prices = {
        "RELIANCE": 2500.0,
        "TCS": 3500.0,
        "INFY": 1800.0,
        "HDFC": 1600.0,
        "ICICI": 900.0
    }
    
    # Simulate 1000 ticks
    all_events = []
    
    for i in range(1000):
        timestamp = base_time + timedelta(seconds=i * 30)  # Every 30 seconds
        
        for symbol in symbols:
            # Generate random price movement
            base_price = base_prices[symbol]
            price_change = np.random.normal(0, base_price * 0.001)  # 0.1% volatility
            current_price = base_price + price_change
            
            # Generate volume
            volume = int(np.random.lognormal(8, 1))
            
            # Process tick
            events = simulator.process_market_tick(symbol, current_price, volume, timestamp)
            all_events.extend(events)
            
            # Update base price occasionally
            if i % 100 == 0:
                base_prices[symbol] = current_price
        
        # Print progress
        if i % 200 == 0:
            print(f"Processed {i} ticks, {len(all_events)} events generated")
    
    # Add some corporate actions
    from .corporate_actions import StockSplit, Dividend, CorporateActionType
    
    stock_split = StockSplit(
        action_id="RELIANCE_SPLIT_2024",
        symbol="RELIANCE",
        action_type=CorporateActionType.STOCK_SPLIT,
        announcement_date=date.today(),
        record_date=date.today() + timedelta(days=15),
        ex_date=date.today() + timedelta(days=20),
        execution_date=date.today() + timedelta(days=20),
        split_ratio_from=1,
        split_ratio_to=2
    )
    
    simulator.add_corporate_action(stock_split)
    
    # Get simulation summary
    print(f"\n=== Simulation Summary ===")
    summary = simulator.get_simulation_summary()
    
    for category, stats in summary.items():
        print(f"\n{category.upper()}:")
        if isinstance(stats, dict):
            for key, value in stats.items():
                if isinstance(value, dict):
                    print(f"  {key}:")
                    for k, v in value.items():
                        print(f"    {k}: {v}")
                else:
                    print(f"  {key}: {value}")
        else:
            print(f"  {stats}")
    
    # Export events
    events_df = simulator.export_events_to_dataframe()
    if not events_df.empty:
        print(f"\n=== Market Events Summary ===")
        event_summary = events_df.groupby(['event_type', 'severity']).size().reset_index(name='count')
        print(event_summary.to_string(index=False))
        
        print(f"\n=== Recent Events ===")
        recent_events = events_df.tail(10)[['timestamp', 'event_type', 'affected_symbols', 'description']]
        print(recent_events.to_string(index=False))
    
    # Test trading restrictions
    print(f"\n=== Trading Status Check ===")
    test_time = datetime.now()
    
    for symbol in symbols[:3]:
        can_trade = simulator.can_trade_symbol(symbol, test_time)
        impact = simulator.get_market_impact(symbol, 1000, "buy", test_time)
        liquidity = simulator.get_liquidity_metrics(symbol, test_time)
        
        print(f"{symbol}:")
        print(f"  Can trade: {can_trade}")
        print(f"  Market impact (1000 shares): {impact:.4f}")
        if liquidity:
            print(f"  Liquidity score: {liquidity.liquidity_score:.3f}")
            print(f"  Liquidity regime: {liquidity.regime.value}")
    
    print(f"\nSimulation completed successfully!")
    print(f"Total events generated: {len(all_events)}")
    print(f"Market state: {simulator.current_market_state.value}")