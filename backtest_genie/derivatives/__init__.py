"""
Derivatives module for Backtest Genie.
Comprehensive F&O support with options chains, futures, strategies, and margin calculations.
"""

from .options import (
    OptionContract,
    Greeks,
    BlackScholesCalculator,
    ImpliedVolatilityCalculator,
    OptionsChain,
    VolatilitySmileModeler,
    OptionsAssignmentSimulator
)

from .futures import (
    FuturesContract,
    FuturesPosition,
    FuturesContractManager,
    FuturesMarginCalculator,
    FuturesRolloverManager,
    PhysicalDeliveryHandler,
    DeliveryType
)

from .strategies import (
    OptionsStrategy,
    OptionsLeg,
    OptionsStrategyBuilder,
    OptionsStrategyAnalyzer,
    StrategyType
)

from .margin import (
    MarginRequirement,
    SPANMarginCalculator,
    ExposureMarginCalculator,
    PremiumMarginCalculator,
    DeliveryMarginCalculator,
    AdvancedMarginCalculator,
    MarginMonitor,
    MarginType
)

__all__ = [
    # Options
    'OptionContract',
    'Greeks',
    'BlackScholesCalculator',
    'ImpliedVolatilityCalculator',
    'OptionsChain',
    'VolatilitySmileModeler',
    'OptionsAssignmentSimulator',
    
    # Futures
    'FuturesContract',
    'FuturesPosition',
    'FuturesContractManager',
    'FuturesMarginCalculator',
    'FuturesRolloverManager',
    'PhysicalDeliveryHandler',
    'DeliveryType',
    
    # Strategies
    'OptionsStrategy',
    'OptionsLeg',
    'OptionsStrategyBuilder',
    'OptionsStrategyAnalyzer',
    'StrategyType',
    
    # Margin
    'MarginRequirement',
    'SPANMarginCalculator',
    'ExposureMarginCalculator',
    'PremiumMarginCalculator',
    'DeliveryMarginCalculator',
    'AdvancedMarginCalculator',
    'MarginMonitor',
    'MarginType'
]