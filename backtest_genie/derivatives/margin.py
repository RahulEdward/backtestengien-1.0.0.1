"""
Advanced margin calculation system as per NSE/BSE rules with SPAN methodology.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
import logging

from .options import OptionContract, OptionsChain
from .futures import FuturesContract, FuturesPosition
from .strategies import OptionsStrategy, OptionsLeg

logger = logging.getLogger(__name__)


class MarginType(Enum):
    """Types of margin calculations."""
    SPAN = "span"
    EXPOSURE = "exposure"
    DELIVERY = "delivery"
    PREMIUM = "premium"
    ASSIGNMENT = "assignment"


@dataclass
class MarginRequirement:
    """Represents margin requirement for a position."""
    position_id: str
    symbol: str
    quantity: int
    span_margin: float
    exposure_margin: float
    premium_margin: float
    delivery_margin: float
    total_margin: float
    margin_utilization: float
    
    def to_dict(self) -> Dict:
        return {
            'position_id': self.position_id,
            'symbol': self.symbol,
            'quantity': self.quantity,
            'span_margin': self.span_margin,
            'exposure_margin': self.exposure_margin,
            'premium_margin': self.premium_margin,
            'delivery_margin': self.delivery_margin,
            'total_margin': self.total_margin,
            'margin_utilization': self.margin_utilization
        }


class SPANMarginCalculator:
    """SPAN (Standard Portfolio Analysis of Risk) margin calculator."""
    
    # NSE SPAN parameters
    SPAN_PARAMETERS = {
        'NIFTY': {
            'price_scan_range': 0.035,  # 3.5%
            'volatility_scan_range': 0.35,  # 35% of volatility
            'minimum_scan_range': 0.005,  # 0.5%
            'inter_month_spread_rate': 0.40,  # 40%
            'short_option_minimum': 0.005,  # 0.5%
            'spot_month_minimum': 0.75,  # 75% of initial margin
            'delivery_margin': 0.20  # 20% for delivery
        },
        'BANKNIFTY': {
            'price_scan_range': 0.04,  # 4%
            'volatility_scan_range': 0.35,
            'minimum_scan_range': 0.006,  # 0.6%
            'inter_month_spread_rate': 0.40,
            'short_option_minimum': 0.006,
            'spot_month_minimum': 0.75,
            'delivery_margin': 0.25
        },
        'FINNIFTY': {
            'price_scan_range': 0.038,  # 3.8%
            'volatility_scan_range': 0.35,
            'minimum_scan_range': 0.0055,
            'inter_month_spread_rate': 0.40,
            'short_option_minimum': 0.0055,
            'spot_month_minimum': 0.75,
            'delivery_margin': 0.22
        },
        'DEFAULT': {
            'price_scan_range': 0.05,  # 5%
            'volatility_scan_range': 0.35,
            'minimum_scan_range': 0.01,  # 1%
            'inter_month_spread_rate': 0.40,
            'short_option_minimum': 0.01,
            'spot_month_minimum': 0.75,
            'delivery_margin': 0.30
        }
    }
    
    @classmethod
    def calculate_span_margin(cls, positions: List[Union[FuturesPosition, OptionsLeg]],
                            underlying_price: float, underlying_symbol: str,
                            volatility: float = 0.20) -> Dict[str, float]:
        """Calculate SPAN margin for a portfolio of positions."""
        params = cls.SPAN_PARAMETERS.get(underlying_symbol.upper(), 
                                        cls.SPAN_PARAMETERS['DEFAULT'])
        
        # Price scan scenarios
        price_up = underlying_price * (1 + params['price_scan_range'])
        price_down = underlying_price * (1 - params['price_scan_range'])
        
        # Volatility scan scenarios
        vol_up = volatility * (1 + params['volatility_scan_range'])
        vol_down = volatility * (1 - params['volatility_scan_range'])
        
        # Time decay scenarios (1/3 and 2/3 of time to expiry)
        time_scenarios = [1.0, 0.67, 0.33]
        
        # Generate all scenario combinations
        scenarios = []
        for price in [price_up, underlying_price, price_down]:
            for vol in [vol_up, volatility, vol_down]:
                for time_factor in time_scenarios:
                    scenarios.append({
                        'price': price,
                        'volatility': vol,
                        'time_factor': time_factor
                    })
        
        # Calculate P&L for each scenario
        scenario_pnls = []
        for scenario in scenarios:
            total_pnl = 0
            
            for position in positions:
                if isinstance(position, FuturesPosition):
                    # Futures P&L
                    price_diff = scenario['price'] - position.entry_price
                    pnl = position.quantity * price_diff * position.contract.lot_size
                    total_pnl += pnl
                
                elif isinstance(position, OptionsLeg):
                    # Options P&L using Black-Scholes
                    contract = position.contract
                    time_to_expiry = cls._calculate_time_to_expiry(contract.expiry) * scenario['time_factor']
                    
                    if time_to_expiry > 0:
                        from .options import BlackScholesCalculator
                        theoretical_price = BlackScholesCalculator.option_price(
                            scenario['price'], contract.strike, time_to_expiry,
                            0.06, scenario['volatility'], contract.option_type
                        )
                    else:
                        # At expiry
                        if contract.option_type == 'CE':
                            theoretical_price = max(scenario['price'] - contract.strike, 0)
                        else:
                            theoretical_price = max(contract.strike - scenario['price'], 0)
                    
                    price_diff = theoretical_price - position.entry_price
                    pnl = position.quantity * price_diff * contract.lot_size
                    total_pnl += pnl
            
            scenario_pnls.append(total_pnl)
        
        # SPAN margin is the worst-case loss
        span_margin = abs(min(scenario_pnls))
        
        # Apply minimum margin requirements
        total_notional = sum(cls._get_position_notional(pos, underlying_price) for pos in positions)
        minimum_margin = total_notional * params['minimum_scan_range']
        
        span_margin = max(span_margin, minimum_margin)
        
        return {
            'span_margin': span_margin,
            'worst_case_loss': min(scenario_pnls),
            'best_case_gain': max(scenario_pnls),
            'scenarios_count': len(scenarios),
            'total_notional': total_notional
        }
    
    @classmethod
    def _calculate_time_to_expiry(cls, expiry_date: date) -> float:
        """Calculate time to expiry in years."""
        days_to_expiry = (expiry_date - date.today()).days
        return max(days_to_expiry / 365.0, 0)
    
    @classmethod
    def _get_position_notional(cls, position: Union[FuturesPosition, OptionsLeg], 
                              underlying_price: float) -> float:
        """Get notional value of a position."""
        if isinstance(position, FuturesPosition):
            return abs(position.quantity) * underlying_price * position.contract.lot_size
        elif isinstance(position, OptionsLeg):
            return abs(position.quantity) * underlying_price * position.contract.lot_size
        return 0


class ExposureMarginCalculator:
    """Calculate exposure margin as per NSE rules."""
    
    EXPOSURE_RATES = {
        'NIFTY': 0.035,      # 3.5%
        'BANKNIFTY': 0.04,   # 4%
        'FINNIFTY': 0.038,   # 3.8%
        'MIDCPNIFTY': 0.045, # 4.5%
        'SENSEX': 0.035,     # 3.5%
        'BANKEX': 0.04,      # 4%
        'DEFAULT': 0.05      # 5%
    }
    
    @classmethod
    def calculate_exposure_margin(cls, positions: List[Union[FuturesPosition, OptionsLeg]],
                                underlying_price: float, underlying_symbol: str) -> float:
        """Calculate exposure margin."""
        rate = cls.EXPOSURE_RATES.get(underlying_symbol.upper(), 
                                    cls.EXPOSURE_RATES['DEFAULT'])
        
        total_exposure = 0
        for position in positions:
            if isinstance(position, FuturesPosition):
                notional = abs(position.quantity) * underlying_price * position.contract.lot_size
                total_exposure += notional * rate
            
            elif isinstance(position, OptionsLeg):
                # Only for short options
                if position.quantity < 0:
                    notional = abs(position.quantity) * underlying_price * position.contract.lot_size
                    total_exposure += notional * rate
        
        return total_exposure


class PremiumMarginCalculator:
    """Calculate premium margin for options positions."""
    
    @classmethod
    def calculate_premium_margin(cls, options_legs: List[OptionsLeg]) -> float:
        """Calculate premium margin (premium received for short positions)."""
        premium_margin = 0
        
        for leg in options_legs:
            if leg.quantity < 0:  # Short position
                premium_received = abs(leg.quantity) * leg.entry_price * leg.contract.lot_size
                premium_margin += premium_received
        
        return premium_margin


class DeliveryMarginCalculator:
    """Calculate delivery margin for physical delivery positions."""
    
    DELIVERY_RATES = {
        'EQUITY_FUTURES': 0.20,  # 20% for equity futures
        'EQUITY_OPTIONS': 0.20,  # 20% for equity options
        'INDEX_FUTURES': 0.0,    # No delivery margin for index futures
        'INDEX_OPTIONS': 0.0     # No delivery margin for index options
    }
    
    @classmethod
    def calculate_delivery_margin(cls, positions: List[Union[FuturesPosition, OptionsLeg]],
                                underlying_price: float, underlying_type: str = 'INDEX') -> float:
        """Calculate delivery margin."""
        if underlying_type.upper() == 'INDEX':
            return 0.0  # No delivery margin for index derivatives
        
        delivery_margin = 0
        rate = cls.DELIVERY_RATES['EQUITY_FUTURES']  # Default rate
        
        for position in positions:
            if isinstance(position, FuturesPosition):
                # Check if close to expiry (last 4 days)
                days_to_expiry = position.contract.days_to_expiry()
                if days_to_expiry <= 4:
                    notional = abs(position.quantity) * underlying_price * position.contract.lot_size
                    delivery_margin += notional * rate
            
            elif isinstance(position, OptionsLeg):
                # For ITM options close to expiry
                days_to_expiry = (position.contract.expiry - date.today()).days
                if days_to_expiry <= 4:
                    is_itm = False
                    if position.contract.option_type == 'CE' and underlying_price > position.contract.strike:
                        is_itm = True
                    elif position.contract.option_type == 'PE' and underlying_price < position.contract.strike:
                        is_itm = True
                    
                    if is_itm:
                        notional = abs(position.quantity) * underlying_price * position.contract.lot_size
                        delivery_margin += notional * cls.DELIVERY_RATES['EQUITY_OPTIONS']
        
        return delivery_margin


class AdvancedMarginCalculator:
    """Advanced margin calculator combining all margin types."""
    
    def __init__(self):
        self.span_calculator = SPANMarginCalculator()
        self.exposure_calculator = ExposureMarginCalculator()
        self.premium_calculator = PremiumMarginCalculator()
        self.delivery_calculator = DeliveryMarginCalculator()
    
    def calculate_portfolio_margin(self, positions: List[Union[FuturesPosition, OptionsLeg]],
                                 underlying_price: float, underlying_symbol: str,
                                 underlying_type: str = 'INDEX',
                                 volatility: float = 0.20) -> Dict[str, float]:
        """Calculate comprehensive portfolio margin."""
        
        # Separate options and futures positions
        options_legs = [pos for pos in positions if isinstance(pos, OptionsLeg)]
        futures_positions = [pos for pos in positions if isinstance(pos, FuturesPosition)]
        
        # Calculate SPAN margin
        span_result = self.span_calculator.calculate_span_margin(
            positions, underlying_price, underlying_symbol, volatility
        )
        span_margin = span_result['span_margin']
        
        # Calculate exposure margin
        exposure_margin = self.exposure_calculator.calculate_exposure_margin(
            positions, underlying_price, underlying_symbol
        )
        
        # Calculate premium margin
        premium_margin = self.premium_calculator.calculate_premium_margin(options_legs)
        
        # Calculate delivery margin
        delivery_margin = self.delivery_calculator.calculate_delivery_margin(
            positions, underlying_price, underlying_type
        )
        
        # Total margin requirement
        total_margin = span_margin + exposure_margin + delivery_margin
        
        # Net margin (after adjusting for premium received)
        net_margin = total_margin - premium_margin
        
        # Calculate margin utilization
        total_notional = span_result['total_notional']
        margin_utilization = (net_margin / max(total_notional, 1)) * 100
        
        return {
            'span_margin': span_margin,
            'exposure_margin': exposure_margin,
            'premium_margin': premium_margin,
            'delivery_margin': delivery_margin,
            'total_margin': total_margin,
            'net_margin': net_margin,
            'total_notional': total_notional,
            'margin_utilization': margin_utilization,
            'worst_case_loss': span_result['worst_case_loss'],
            'best_case_gain': span_result['best_case_gain']
        }
    
    def calculate_strategy_margin(self, strategy: OptionsStrategy,
                                underlying_price: float, underlying_symbol: str,
                                volatility: float = 0.20) -> Dict[str, float]:
        """Calculate margin for an options strategy."""
        return self.calculate_portfolio_margin(
            strategy.legs, underlying_price, underlying_symbol, 'INDEX', volatility
        )
    
    def calculate_margin_impact(self, current_positions: List[Union[FuturesPosition, OptionsLeg]],
                              new_position: Union[FuturesPosition, OptionsLeg],
                              underlying_price: float, underlying_symbol: str,
                              volatility: float = 0.20) -> Dict[str, float]:
        """Calculate margin impact of adding a new position."""
        
        # Current margin
        current_margin = self.calculate_portfolio_margin(
            current_positions, underlying_price, underlying_symbol, 'INDEX', volatility
        )
        
        # Margin with new position
        all_positions = current_positions + [new_position]
        new_margin = self.calculate_portfolio_margin(
            all_positions, underlying_price, underlying_symbol, 'INDEX', volatility
        )
        
        # Calculate impact
        margin_impact = {
            'current_net_margin': current_margin['net_margin'],
            'new_net_margin': new_margin['net_margin'],
            'margin_increase': new_margin['net_margin'] - current_margin['net_margin'],
            'utilization_change': new_margin['margin_utilization'] - current_margin['margin_utilization']
        }
        
        return margin_impact
    
    def get_margin_requirements_dataframe(self, positions: List[Union[FuturesPosition, OptionsLeg]],
                                        underlying_price: float, underlying_symbol: str,
                                        volatility: float = 0.20) -> pd.DataFrame:
        """Get detailed margin requirements as DataFrame."""
        
        margin_data = []
        
        for i, position in enumerate(positions):
            # Calculate individual position margin
            individual_margin = self.calculate_portfolio_margin(
                [position], underlying_price, underlying_symbol, 'INDEX', volatility
            )
            
            if isinstance(position, FuturesPosition):
                symbol = position.contract.symbol
                quantity = position.quantity
                position_type = 'Futures'
            else:
                symbol = position.contract.symbol
                quantity = position.quantity
                position_type = 'Options'
            
            margin_data.append({
                'position_id': f"POS_{i+1}",
                'symbol': symbol,
                'type': position_type,
                'quantity': quantity,
                'span_margin': individual_margin['span_margin'],
                'exposure_margin': individual_margin['exposure_margin'],
                'premium_margin': individual_margin['premium_margin'],
                'delivery_margin': individual_margin['delivery_margin'],
                'net_margin': individual_margin['net_margin'],
                'margin_utilization': individual_margin['margin_utilization']
            })
        
        return pd.DataFrame(margin_data)


class MarginMonitor:
    """Monitor margin requirements and send alerts."""
    
    def __init__(self, margin_calculator: AdvancedMarginCalculator):
        self.margin_calculator = margin_calculator
        self.margin_alerts = []
        self.margin_thresholds = {
            'warning': 80.0,    # 80% utilization warning
            'critical': 95.0,   # 95% utilization critical
            'margin_call': 100.0  # 100% margin call
        }
    
    def check_margin_levels(self, positions: List[Union[FuturesPosition, OptionsLeg]],
                          underlying_price: float, underlying_symbol: str,
                          available_margin: float, volatility: float = 0.20) -> Dict:
        """Check current margin levels and generate alerts."""
        
        margin_info = self.margin_calculator.calculate_portfolio_margin(
            positions, underlying_price, underlying_symbol, 'INDEX', volatility
        )
        
        required_margin = margin_info['net_margin']
        utilization = (required_margin / max(available_margin, 1)) * 100
        
        # Generate alerts
        alerts = []
        if utilization >= self.margin_thresholds['margin_call']:
            alerts.append({
                'level': 'MARGIN_CALL',
                'message': f"Margin call: {utilization:.1f}% utilization",
                'required_margin': required_margin,
                'available_margin': available_margin,
                'shortfall': required_margin - available_margin
            })
        elif utilization >= self.margin_thresholds['critical']:
            alerts.append({
                'level': 'CRITICAL',
                'message': f"Critical margin level: {utilization:.1f}% utilization",
                'required_margin': required_margin,
                'available_margin': available_margin
            })
        elif utilization >= self.margin_thresholds['warning']:
            alerts.append({
                'level': 'WARNING',
                'message': f"High margin utilization: {utilization:.1f}%",
                'required_margin': required_margin,
                'available_margin': available_margin
            })
        
        return {
            'margin_info': margin_info,
            'utilization': utilization,
            'alerts': alerts,
            'status': 'HEALTHY' if not alerts else alerts[0]['level']
        }


# Example usage
if __name__ == "__main__":
    from .futures import FuturesContract, FuturesPosition
    from .options import OptionContract
    from .strategies import OptionsLeg
    
    # Create sample positions
    nifty_future = FuturesContract(
        symbol="NIFTY24JAN",
        underlying="NIFTY",
        expiry=date(2024, 1, 25),
        lot_size=50,
        tick_size=0.05
    )
    
    future_position = FuturesPosition(
        contract=nifty_future,
        quantity=2,
        entry_price=18500,
        entry_date=date.today(),
        current_price=18600
    )
    
    # Calculate margin
    calculator = AdvancedMarginCalculator()
    margin_info = calculator.calculate_portfolio_margin(
        [future_position], 18600, "NIFTY", "INDEX", 0.20
    )
    
    print("Margin Information:")
    for key, value in margin_info.items():
        print(f"{key}: {value:.2f}")