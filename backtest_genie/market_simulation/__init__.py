"""
Advanced Market Simulation module for Backtest Genie.
Comprehensive market dynamics simulation including circuit breakers, liquidity modeling, and corporate actions.
"""

from .circuit_breakers import (
    CircuitBreakerManager,
    CircuitBreakerType,
    CircuitBreakerEvent,
    StockCircuitBreaker,
    IndexCircuitBreaker
)

from .trading_halts import (
    TradingHaltManager,
    HaltReason,
    HaltType,
    TradingHalt,
    HaltEvent
)

from .liquidity_modeling import (
    LiquidityModel,
    HistoricalLiquidityModel,
    MarketImpactFunction,
    BidAskSpreadModel,
    VolumeProfileModel
)

from .order_book_reconstruction import (
    OrderBookReconstructor,
    OrderBookSnapshot,
    OrderBookLevel,
    BookUpdateEvent
)

from .dark_pools import (
    DarkPoolSimulator,
    DarkPoolType,
    BlockDealSimulator,
    CrossingNetwork,
    DarkPoolExecution
)

from .corporate_actions import (
    CorporateActionManager,
    CorporateActionType,
    StockSplit,
    BonusIssue,
    Dividend,
    Merger,
    CorporateActionEvent
)

from .market_simulator import (
    AdvancedMarketSimulator,
    MarketState,
    MarketEvent,
    SimulationConfig
)

__all__ = [
    # Circuit Breakers
    'CircuitBreakerManager',
    'CircuitBreakerType',
    'CircuitBreakerEvent',
    'StockCircuitBreaker',
    'IndexCircuitBreaker',
    
    # Trading Halts
    'TradingHaltManager',
    'HaltReason',
    'HaltType',
    'TradingHalt',
    'HaltEvent',
    
    # Liquidity Modeling
    'LiquidityModel',
    'HistoricalLiquidityModel',
    'MarketImpactFunction',
    'BidAskSpreadModel',
    'VolumeProfileModel',
    
    # Order Book Reconstruction
    'OrderBookReconstructor',
    'OrderBookSnapshot',
    'OrderBookLevel',
    'BookUpdateEvent',
    
    # Dark Pools
    'DarkPoolSimulator',
    'DarkPoolType',
    'BlockDealSimulator',
    'CrossingNetwork',
    'DarkPoolExecution',
    
    # Corporate Actions
    'CorporateActionManager',
    'CorporateActionType',
    'StockSplit',
    'BonusIssue',
    'Dividend',
    'Merger',
    'CorporateActionEvent',
    
    # Market Simulator
    'AdvancedMarketSimulator',
    'MarketState',
    'MarketEvent',
    'SimulationConfig'
]