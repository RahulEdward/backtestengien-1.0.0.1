# backtest_genie/strategies/base.py

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
import pandas as pd
import numpy as np
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class StrategyConfig:
    """Configuration for strategy parameters"""
    name: str
    parameters: Dict[str, Any]
    risk_management: Dict[str, Any] = None
    position_sizing: str = "fixed"  # fixed, percent_risk, kelly, etc.
    
    def __post_init__(self):
        if self.risk_management is None:
            self.risk_management = {
                'max_position_size': 0.1,  # 10% of portfolio
                'stop_loss': None,
                'take_profit': None,
                'max_drawdown': 0.2  # 20%
            }


class Strategy(ABC):
    """Base class for all trading strategies"""
    
    def __init__(self, config: StrategyConfig = None):
        self.config = config or StrategyConfig(name="base_strategy", parameters={})
        self.name = self.config.name
        self.parameters = self.config.parameters
        self.risk_management = self.config.risk_management
        
        # Strategy state
        self.current_positions = {}
        self.signals_history = []
        self.performance_metrics = {}
        
        # Initialize strategy-specific parameters
        self._initialize_parameters()
    
    def _initialize_parameters(self):
        """Initialize strategy-specific parameters"""
        pass
    
    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """
        Generate trading signals based on market data
        
        Args:
            data: DataFrame with OHLCV data
            
        Returns:
            Series with trading signals (1: buy, -1: sell, 0: hold)
        """
        pass
    
    def calculate_position_size(self, signal: float, portfolio, current_price: float) -> float:
        """
        Calculate position size based on signal strength and risk management
        
        Args:
            signal: Trading signal strength
            portfolio: Current portfolio state
            current_price: Current asset price
            
        Returns:
            Position size (number of shares/units)
        """
        if signal == 0:
            return 0
        
        # Get position sizing method
        method = self.config.position_sizing
        
        if method == "fixed":
            return self._fixed_position_size(signal, portfolio, current_price)
        elif method == "percent_risk":
            return self._percent_risk_position_size(signal, portfolio, current_price)
        elif method == "kelly":
            return self._kelly_position_size(signal, portfolio, current_price)
        elif method == "volatility_adjusted":
            return self._volatility_adjusted_position_size(signal, portfolio, current_price)
        else:
            return self._fixed_position_size(signal, portfolio, current_price)
    
    def _fixed_position_size(self, signal: float, portfolio, current_price: float) -> float:
        """Fixed position sizing"""
        max_position_value = portfolio.total_value * self.risk_management['max_position_size']
        return int(max_position_value / current_price) * np.sign(signal)
    
    def _percent_risk_position_size(self, signal: float, portfolio, current_price: float) -> float:
        """Position sizing based on percentage risk"""
        risk_per_trade = self.parameters.get('risk_per_trade', 0.02)  # 2% risk per trade
        stop_loss_pct = self.risk_management.get('stop_loss', 0.05)  # 5% stop loss
        
        if stop_loss_pct == 0:
            return self._fixed_position_size(signal, portfolio, current_price)
        
        risk_amount = portfolio.total_value * risk_per_trade
        position_size = risk_amount / (current_price * stop_loss_pct)
        
        return int(position_size) * np.sign(signal)
    
    def _kelly_position_size(self, signal: float, portfolio, current_price: float) -> float:
        """Kelly criterion position sizing"""
        # Simplified Kelly - in practice, you'd calculate win rate and avg win/loss
        win_rate = self.parameters.get('win_rate', 0.55)
        avg_win = self.parameters.get('avg_win', 0.1)
        avg_loss = self.parameters.get('avg_loss', 0.05)
        
        if avg_loss == 0:
            return self._fixed_position_size(signal, portfolio, current_price)
        
        kelly_fraction = (win_rate * avg_win - (1 - win_rate) * avg_loss) / avg_win
        kelly_fraction = max(0, min(kelly_fraction, 0.25))  # Cap at 25%
        
        position_value = portfolio.total_value * kelly_fraction
        return int(position_value / current_price) * np.sign(signal)
    
    def _volatility_adjusted_position_size(self, signal: float, portfolio, current_price: float) -> float:
        """Volatility-adjusted position sizing"""
        # This would require historical volatility data
        # For now, use fixed sizing
        return self._fixed_position_size(signal, portfolio, current_price)
    
    def should_exit_position(self, position, current_price: float, current_data: pd.Series) -> bool:
        """
        Check if position should be exited based on risk management rules
        
        Args:
            position: Current position
            current_price: Current market price
            current_data: Current market data row
            
        Returns:
            True if position should be exited
        """
        if position is None:
            return False
        
        # Stop loss check
        stop_loss = self.risk_management.get('stop_loss')
        if stop_loss:
            if position.quantity > 0:  # Long position
                if current_price <= position.entry_price * (1 - stop_loss):
                    logger.info(f"Stop loss triggered for long position at {current_price}")
                    return True
            else:  # Short position
                if current_price >= position.entry_price * (1 + stop_loss):
                    logger.info(f"Stop loss triggered for short position at {current_price}")
                    return True
        
        # Take profit check
        take_profit = self.risk_management.get('take_profit')
        if take_profit:
            if position.quantity > 0:  # Long position
                if current_price >= position.entry_price * (1 + take_profit):
                    logger.info(f"Take profit triggered for long position at {current_price}")
                    return True
            else:  # Short position
                if current_price <= position.entry_price * (1 - take_profit):
                    logger.info(f"Take profit triggered for short position at {current_price}")
                    return True
        
        return False
    
    def get_strategy_info(self) -> Dict[str, Any]:
        """Get strategy information and current state"""
        return {
            'name': self.name,
            'parameters': self.parameters,
            'risk_management': self.risk_management,
            'position_sizing': self.config.position_sizing,
            'current_positions': len(self.current_positions),
            'signals_generated': len(self.signals_history)
        }
    
    def update_performance_metrics(self, metrics: Dict[str, Any]):
        """Update strategy performance metrics"""
        self.performance_metrics.update(metrics)
    
    def get_parameter_bounds(self) -> Dict[str, tuple]:
        """
        Get parameter bounds for optimization
        
        Returns:
            Dictionary with parameter names as keys and (min, max) tuples as values
        """
        return {}
    
    def validate_parameters(self) -> List[str]:
        """
        Validate strategy parameters
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        # Check required parameters
        required_params = self.get_required_parameters()
        for param in required_params:
            if param not in self.parameters:
                errors.append(f"Missing required parameter: {param}")
        
        # Check parameter bounds
        bounds = self.get_parameter_bounds()
        for param, value in self.parameters.items():
            if param in bounds:
                min_val, max_val = bounds[param]
                if value < min_val or value > max_val:
                    errors.append(f"Parameter {param} must be between {min_val} and {max_val}")
        
        return errors
    
    def get_required_parameters(self) -> List[str]:
        """Get list of required parameters for this strategy"""
        return []
    
    def get_required_indicators(self) -> List[str]:
        """Get list of required technical indicators"""
        return []
    
    def preprocess_data(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Preprocess data before generating signals
        
        Args:
            data: Raw OHLCV data
            
        Returns:
            Preprocessed data with additional columns/indicators
        """
        return data.copy()
    
    def postprocess_signals(self, signals: pd.Series, data: pd.DataFrame) -> pd.Series:
        """
        Post-process signals (e.g., apply filters, smooth signals)
        
        Args:
            signals: Raw signals
            data: Market data
            
        Returns:
            Processed signals
        """
        return signals
    
    def on_bar(self, timestamp: pd.Timestamp, data: pd.Series):
        """
        Called for each bar during backtesting
        
        Args:
            timestamp: Current timestamp
            data: Current bar data
        """
        pass
    
    def on_trade(self, trade: Dict[str, Any]):
        """
        Called when a trade is executed
        
        Args:
            trade: Trade information
        """
        pass
    
    def on_position_opened(self, position):
        """Called when a new position is opened"""
        pass
    
    def on_position_closed(self, position):
        """Called when a position is closed"""
        pass
    
    def reset(self):
        """Reset strategy state"""
        self.current_positions = {}
        self.signals_history = []
        self.performance_metrics = {}