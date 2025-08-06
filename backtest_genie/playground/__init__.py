# backtest_genie/playground/__init__.py

"""
Backtest Genie Playground Module

Interactive demo environment for showcasing backtesting framework capabilities.
"""

from .app import create_playground_app
from .demo_data import DemoDataGenerator
from .interactive_components import InteractiveComponents

__all__ = [
    'create_playground_app',
    'DemoDataGenerator', 
    'InteractiveComponents'
]