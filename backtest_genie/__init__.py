# backtest_genie/__init__.py

"""
BacktestGenie - Professional-grade backtesting and algorithmic trading platform

A comprehensive Python library for backtesting trading strategies, risk management,
and algorithmic trading with support for Indian markets (NSE, BSE) and international
markets through multiple broker integrations.

Key Features:
- Advanced backtesting engine with realistic market simulation
- Multi-broker integration (Zerodha, Upstox, Angel Broking, IIFL, Interactive Brokers)
- Institutional-grade risk management and portfolio analytics
- Machine learning integration (Deep Learning, Reinforcement Learning)
- Real-time data feeds and sentiment analysis
- Paper trading and seamless live trading transition
- Corporate actions and fundamental data integration

Example Usage:
    >>> from backtest_genie import BacktestEngine, Strategy
    >>> from backtest_genie.brokers import PaperTradingBroker, BrokerConfig
    >>> 
    >>> # Create a simple strategy
    >>> class MyStrategy(Strategy):
    ...     def on_data(self, data):
    ...         if self.should_buy():
    ...             self.buy('RELIANCE', quantity=10)
    >>> 
    >>> # Run backtest
    >>> engine = BacktestEngine()
    >>> results = engine.run(MyStrategy(), start_date='2023-01-01', end_date='2023-12-31')
    >>> print(f"Total Return: {results.total_return:.2%}")
"""

__version__ = "1.0.0"
__author__ = "BacktestGenie Team"
__email__ = "contact@backtestgenie.com"
__license__ = "MIT"
__url__ = "https://github.com/backtestgenie/backtest-genie"

# Core imports
from .core import BacktestEngine, Strategy, Portfolio, Position
from .data import DataProvider, YahooDataProvider, CSVDataProvider

# Broker integrations
from .brokers import (
    BrokerManager, BrokerConfig, OrderManagementSystem,
    PaperTradingBroker, ZerodhaBroker,
    OrderStatus, OrderType, OrderSide, ProductType, ExchangeType
)

# Risk management
from .risk import RiskManager, RiskLimits, VaRCalculator, PortfolioAnalytics

# Market simulation
from .market_simulation import MarketSimulator, LiquidityModel, DarkPoolSimulator

# Machine learning
from .ml import (
    RiskAwareDQNAgent, PPOAgent, RLPortfolioManager,
    LSTMPredictor, TransformerPredictor, MLModelFactory
)

# Infrastructure
from .infrastructure import DatabaseManager, CacheManager, MessageBroker

__all__ = [
    # Core
    'BacktestEngine',
    'Strategy', 
    'Portfolio',
    'Position',
    
    # Data
    'DataProvider',
    'YahooDataProvider',
    'CSVDataProvider',
    
    # Brokers
    'BrokerManager',
    'BrokerConfig',
    'OrderManagementSystem',
    'PaperTradingBroker',
    'ZerodhaBroker',
    'OrderStatus',
    'OrderType',
    'OrderSide',
    'ProductType',
    'ExchangeType',
    
    # Risk Management
    'RiskManager',
    'RiskLimits',
    'VaRCalculator',
    'PortfolioAnalytics',
    
    # Market Simulation
    'MarketSimulator',
    'LiquidityModel',
    'DarkPoolSimulator',
    
    # Machine Learning
    'RiskAwareDQNAgent',
    'PPOAgent',
    'RLPortfolioManager',
    'LSTMPredictor',
    'TransformerPredictor',
    'MLModelFactory',
    
    # Infrastructure
    'DatabaseManager',
    'CacheManager',
    'MessageBroker',
]

# Package metadata
__package_info__ = {
    'name': 'backtest-genie',
    'version': __version__,
    'description': 'Professional-grade backtesting and algorithmic trading platform',
    'author': __author__,
    'author_email': __email__,
    'license': __license__,
    'url': __url__,
    'keywords': [
        'backtesting', 'algorithmic trading', 'quantitative finance',
        'indian stock market', 'nse', 'bse', 'zerodha', 'upstox',
        'machine learning', 'risk management', 'portfolio optimization'
    ],
    'classifiers': [
        'Development Status :: 4 - Beta',
        'Intended Audience :: Financial and Insurance Industry',
        'Intended Audience :: Developers',
        'License :: OSI Approved :: MIT License',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: 3.8',
        'Programming Language :: Python :: 3.9',
        'Programming Language :: Python :: 3.10',
        'Programming Language :: Python :: 3.11',
        'Topic :: Office/Business :: Financial :: Investment',
        'Topic :: Scientific/Engineering :: Artificial Intelligence',
    ]
}

def get_version():
    """Get the current version of BacktestGenie."""
    return __version__

def get_info():
    """Get package information."""
    return __package_info__.copy()

# Initialize logging
import logging
logging.getLogger(__name__).addHandler(logging.NullHandler())

# Version check
import sys
if sys.version_info < (3, 8):
    raise RuntimeError("BacktestGenie requires Python 3.8 or higher")

# Optional dependency warnings
try:
    import torch
except ImportError:
    import warnings
    warnings.warn(
        "PyTorch not found. Machine learning features will be limited. "
        "Install with: pip install 'backtest-genie[ml]'",
        ImportWarning
    )

try:
    import kiteconnect
except ImportError:
    import warnings
    warnings.warn(
        "KiteConnect not found. Zerodha integration will be limited. "
        "Install with: pip install 'backtest-genie[brokers]'",
        ImportWarning
    )