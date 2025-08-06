"""
High-Frequency Trading (HFT) and Intraday backtesting module.
"""

from .tick_engine import (
    TickEngine,
    TickData,
    OrderBook,
    MarketDepth,
    TickProcessor
)

from .market_microstructure import (
    MarketMicrostructureSimulator,
    OrderBookDynamics,
    QueuePositionModel,
    PartialFillSimulator,
    MarketImpactModel
)

from .execution_algos import (
    VWAPExecutor,
    TWAPExecutor,
    ImplementationShortfall,
    POVExecutor,
    ExecutionAlgorithm
)

from .intraday_strategies import (
    OpeningRangeBreakout,
    VWAPMeanReversion,
    MomentumScalping,
    PairsTradingHFT,
    IntradayStrategy
)

from .session_handler import (
    TradingSessionHandler,
    SessionType,
    MarketHours,
    PreMarketHandler,
    PostMarketHandler
)

__all__ = [
    # Tick Engine
    'TickEngine',
    'TickData',
    'OrderBook',
    'MarketDepth',
    'TickProcessor',
    
    # Market Microstructure
    'MarketMicrostructureSimulator',
    'OrderBookDynamics',
    'QueuePositionModel',
    'PartialFillSimulator',
    'MarketImpactModel',
    
    # Execution Algorithms
    'VWAPExecutor',
    'TWAPExecutor',
    'ImplementationShortfall',
    'POVExecutor',
    'ExecutionAlgorithm',
    
    # Intraday Strategies
    'OpeningRangeBreakout',
    'VWAPMeanReversion',
    'MomentumScalping',
    'PairsTradingHFT',
    'IntradayStrategy',
    
    # Session Handling
    'TradingSessionHandler',
    'SessionType',
    'MarketHours',
    'PreMarketHandler',
    'PostMarketHandler'
]