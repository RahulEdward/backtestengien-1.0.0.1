"""
Multi-leg options strategies implementation with risk management.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
import logging

from .options import OptionContract, Greeks, BlackScholesCalculator, OptionsChain

logger = logging.getLogger(__name__)


class StrategyType(Enum):
    """Types of options strategies."""
    LONG_CALL = "long_call"
    SHORT_CALL = "short_call"
    LONG_PUT = "long_put"
    SHORT_PUT = "short_put"
    STRADDLE = "straddle"
    STRANGLE = "strangle"
    IRON_CONDOR = "iron_condor"
    IRON_BUTTERFLY = "iron_butterfly"
    BUTTERFLY = "butterfly"
    CONDOR = "condor"
    COLLAR = "collar"
    COVERED_CALL = "covered_call"
    PROTECTIVE_PUT = "protective_put"
    BULL_CALL_SPREAD = "bull_call_spread"
    BEAR_PUT_SPREAD = "bear_put_spread"
    CALENDAR_SPREAD = "calendar_spread"
    DIAGONAL_SPREAD = "diagonal_spread"


@dataclass
class OptionsLeg:
    """Represents a single leg in an options strategy."""
    contract: OptionContract
    quantity: int  # Positive for long, negative for short
    entry_price: float
    current_price: float = 0.0
    
    def is_long(self) -> bool:
        return self.quantity > 0
    
    def is_short(self) -> bool:
        return self.quantity < 0
    
    def notional_value(self) -> float:
        return abs(self.quantity) * self.current_price * self.contract.lot_size
    
    def unrealized_pnl(self) -> float:
        price_diff = self.current_price - self.entry_price
        return self.quantity * price_diff * self.contract.lot_size


@dataclass
class OptionsStrategy:
    """Represents a complete options strategy with multiple legs."""
    name: str
    strategy_type: StrategyType
    legs: List[OptionsLeg]
    underlying_symbol: str
    entry_date: date
    expiry_date: date
    max_profit: Optional[float] = None
    max_loss: Optional[float] = None
    breakeven_points: List[float] = field(default_factory=list)
    
    def __post_init__(self):
        self.calculate_payoff_profile()
    
    def total_premium_paid(self) -> float:
        """Calculate total premium paid (net debit)."""
        return sum(leg.quantity * leg.entry_price * leg.contract.lot_size for leg in self.legs)
    
    def total_premium_received(self) -> float:
        """Calculate total premium received (net credit)."""
        return sum(-leg.quantity * leg.entry_price * leg.contract.lot_size 
                  for leg in self.legs if leg.quantity < 0)
    
    def net_premium(self) -> float:
        """Calculate net premium (negative for debit, positive for credit)."""
        return sum(leg.quantity * leg.entry_price * leg.contract.lot_size for leg in self.legs)
    
    def current_value(self) -> float:
        """Calculate current value of the strategy."""
        return sum(leg.quantity * leg.current_price * leg.contract.lot_size for leg in self.legs)
    
    def unrealized_pnl(self) -> float:
        """Calculate unrealized P&L."""
        return sum(leg.unrealized_pnl() for leg in self.legs)
    
    def calculate_payoff_profile(self):
        """Calculate payoff profile and key metrics."""
        if not self.legs:
            return
        
        # Get strike range for payoff calculation
        strikes = [leg.contract.strike for leg in self.legs]
        min_strike = min(strikes)
        max_strike = max(strikes)
        
        # Extend range by 20% on each side
        range_extension = (max_strike - min_strike) * 0.2
        spot_range = np.linspace(
            max(min_strike - range_extension, 0),
            max_strike + range_extension,
            100
        )
        
        payoffs = []
        for spot in spot_range:
            payoff = 0
            for leg in self.legs:
                if leg.contract.option_type == 'CE':
                    intrinsic = max(spot - leg.contract.strike, 0)
                else:
                    intrinsic = max(leg.contract.strike - spot, 0)
                
                leg_payoff = leg.quantity * (intrinsic - leg.entry_price) * leg.contract.lot_size
                payoff += leg_payoff
            
            payoffs.append(payoff)
        
        payoffs = np.array(payoffs)
        
        # Calculate max profit and loss
        self.max_profit = np.max(payoffs) if np.max(payoffs) != np.inf else None
        self.max_loss = np.min(payoffs) if np.min(payoffs) != -np.inf else None
        
        # Find breakeven points
        self.breakeven_points = []
        for i in range(len(payoffs) - 1):
            if payoffs[i] * payoffs[i + 1] <= 0:  # Sign change indicates breakeven
                # Linear interpolation to find exact breakeven
                x1, x2 = spot_range[i], spot_range[i + 1]
                y1, y2 = payoffs[i], payoffs[i + 1]
                breakeven = x1 - y1 * (x2 - x1) / (y2 - y1)
                self.breakeven_points.append(breakeven)
    
    def calculate_greeks(self, options_chain: OptionsChain) -> Dict[str, float]:
        """Calculate portfolio Greeks."""
        total_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        
        for leg in self.legs:
            option_data = options_chain.get_option_data(
                leg.contract.underlying, leg.contract.strike, leg.contract.option_type
            )
            
            if option_data and option_data['greeks']:
                greeks = option_data['greeks']
                multiplier = leg.quantity * leg.contract.lot_size
                
                total_greeks['delta'] += greeks.delta * multiplier
                total_greeks['gamma'] += greeks.gamma * multiplier
                total_greeks['theta'] += greeks.theta * multiplier
                total_greeks['vega'] += greeks.vega * multiplier
                total_greeks['rho'] += greeks.rho * multiplier
        
        return total_greeks


class OptionsStrategyBuilder:
    """Builder class for creating options strategies."""
    
    @staticmethod
    def create_straddle(underlying: str, strike: float, expiry: date,
                       call_price: float, put_price: float,
                       lot_size: int = 50, is_long: bool = True) -> OptionsStrategy:
        """Create a straddle strategy."""
        multiplier = 1 if is_long else -1
        
        call_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(strike)}CE",
            underlying=underlying,
            strike=strike,
            expiry=expiry,
            option_type="CE",
            lot_size=lot_size
        )
        
        put_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(strike)}PE",
            underlying=underlying,
            strike=strike,
            expiry=expiry,
            option_type="PE",
            lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(call_contract, multiplier, call_price, call_price),
            OptionsLeg(put_contract, multiplier, put_price, put_price)
        ]
        
        strategy_type = StrategyType.STRADDLE
        name = f"{'Long' if is_long else 'Short'} Straddle {strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=strategy_type,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_strangle(underlying: str, call_strike: float, put_strike: float,
                       expiry: date, call_price: float, put_price: float,
                       lot_size: int = 50, is_long: bool = True) -> OptionsStrategy:
        """Create a strangle strategy."""
        multiplier = 1 if is_long else -1
        
        call_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(call_strike)}CE",
            underlying=underlying,
            strike=call_strike,
            expiry=expiry,
            option_type="CE",
            lot_size=lot_size
        )
        
        put_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(put_strike)}PE",
            underlying=underlying,
            strike=put_strike,
            expiry=expiry,
            option_type="PE",
            lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(call_contract, multiplier, call_price, call_price),
            OptionsLeg(put_contract, multiplier, put_price, put_price)
        ]
        
        strategy_type = StrategyType.STRANGLE
        name = f"{'Long' if is_long else 'Short'} Strangle {put_strike}-{call_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=strategy_type,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_iron_condor(underlying: str, strikes: Tuple[float, float, float, float],
                          expiry: date, prices: Tuple[float, float, float, float],
                          lot_size: int = 50) -> OptionsStrategy:
        """Create an iron condor strategy.
        
        Args:
            strikes: (put_sell, put_buy, call_buy, call_sell)
            prices: (put_sell_price, put_buy_price, call_buy_price, call_sell_price)
        """
        put_sell_strike, put_buy_strike, call_buy_strike, call_sell_strike = strikes
        put_sell_price, put_buy_price, call_buy_price, call_sell_price = prices
        
        # Create contracts
        put_sell_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(put_sell_strike)}PE",
            underlying=underlying, strike=put_sell_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        put_buy_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(put_buy_strike)}PE",
            underlying=underlying, strike=put_buy_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        call_buy_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(call_buy_strike)}CE",
            underlying=underlying, strike=call_buy_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        call_sell_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(call_sell_strike)}CE",
            underlying=underlying, strike=call_sell_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(put_sell_contract, -1, put_sell_price, put_sell_price),  # Sell put
            OptionsLeg(put_buy_contract, 1, put_buy_price, put_buy_price),     # Buy put
            OptionsLeg(call_buy_contract, 1, call_buy_price, call_buy_price),  # Buy call
            OptionsLeg(call_sell_contract, -1, call_sell_price, call_sell_price)  # Sell call
        ]
        
        name = f"Iron Condor {put_buy_strike}-{put_sell_strike}-{call_buy_strike}-{call_sell_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=StrategyType.IRON_CONDOR,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_iron_butterfly(underlying: str, center_strike: float,
                             wing_strikes: Tuple[float, float], expiry: date,
                             prices: Tuple[float, float, float, float],
                             lot_size: int = 50) -> OptionsStrategy:
        """Create an iron butterfly strategy."""
        lower_strike, upper_strike = wing_strikes
        put_buy_price, put_sell_price, call_sell_price, call_buy_price = prices
        
        # Create contracts
        put_buy_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(lower_strike)}PE",
            underlying=underlying, strike=lower_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        put_sell_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(center_strike)}PE",
            underlying=underlying, strike=center_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        call_sell_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(center_strike)}CE",
            underlying=underlying, strike=center_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        call_buy_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(upper_strike)}CE",
            underlying=underlying, strike=upper_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(put_buy_contract, 1, put_buy_price, put_buy_price),
            OptionsLeg(put_sell_contract, -1, put_sell_price, put_sell_price),
            OptionsLeg(call_sell_contract, -1, call_sell_price, call_sell_price),
            OptionsLeg(call_buy_contract, 1, call_buy_price, call_buy_price)
        ]
        
        name = f"Iron Butterfly {lower_strike}-{center_strike}-{upper_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=StrategyType.IRON_BUTTERFLY,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_butterfly(underlying: str, center_strike: float,
                        wing_strikes: Tuple[float, float], expiry: date,
                        prices: Tuple[float, float, float],
                        option_type: str = "CE", lot_size: int = 50) -> OptionsStrategy:
        """Create a butterfly spread strategy."""
        lower_strike, upper_strike = wing_strikes
        lower_price, center_price, upper_price = prices
        
        # Create contracts
        lower_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(lower_strike)}{option_type}",
            underlying=underlying, strike=lower_strike, expiry=expiry,
            option_type=option_type, lot_size=lot_size
        )
        
        center_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(center_strike)}{option_type}",
            underlying=underlying, strike=center_strike, expiry=expiry,
            option_type=option_type, lot_size=lot_size
        )
        
        upper_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(upper_strike)}{option_type}",
            underlying=underlying, strike=upper_strike, expiry=expiry,
            option_type=option_type, lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(lower_contract, 1, lower_price, lower_price),    # Buy lower
            OptionsLeg(center_contract, -2, center_price, center_price), # Sell 2 center
            OptionsLeg(upper_contract, 1, upper_price, upper_price)     # Buy upper
        ]
        
        name = f"{'Call' if option_type == 'CE' else 'Put'} Butterfly {lower_strike}-{center_strike}-{upper_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=StrategyType.BUTTERFLY,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_bull_call_spread(underlying: str, lower_strike: float, upper_strike: float,
                               expiry: date, lower_price: float, upper_price: float,
                               lot_size: int = 50) -> OptionsStrategy:
        """Create a bull call spread strategy."""
        lower_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(lower_strike)}CE",
            underlying=underlying, strike=lower_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        upper_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(upper_strike)}CE",
            underlying=underlying, strike=upper_strike, expiry=expiry,
            option_type="CE", lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(lower_contract, 1, lower_price, lower_price),   # Buy lower strike
            OptionsLeg(upper_contract, -1, upper_price, upper_price)  # Sell upper strike
        ]
        
        name = f"Bull Call Spread {lower_strike}-{upper_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=StrategyType.BULL_CALL_SPREAD,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )
    
    @staticmethod
    def create_bear_put_spread(underlying: str, lower_strike: float, upper_strike: float,
                              expiry: date, lower_price: float, upper_price: float,
                              lot_size: int = 50) -> OptionsStrategy:
        """Create a bear put spread strategy."""
        lower_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(lower_strike)}PE",
            underlying=underlying, strike=lower_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        upper_contract = OptionContract(
            symbol=f"{underlying}{expiry.strftime('%y%b').upper()}{int(upper_strike)}PE",
            underlying=underlying, strike=upper_strike, expiry=expiry,
            option_type="PE", lot_size=lot_size
        )
        
        legs = [
            OptionsLeg(lower_contract, -1, lower_price, lower_price),  # Sell lower strike
            OptionsLeg(upper_contract, 1, upper_price, upper_price)   # Buy upper strike
        ]
        
        name = f"Bear Put Spread {lower_strike}-{upper_strike}"
        
        return OptionsStrategy(
            name=name,
            strategy_type=StrategyType.BEAR_PUT_SPREAD,
            legs=legs,
            underlying_symbol=underlying,
            entry_date=date.today(),
            expiry_date=expiry
        )


class OptionsStrategyAnalyzer:
    """Analyze options strategies for risk and performance."""
    
    @staticmethod
    def analyze_strategy(strategy: OptionsStrategy, 
                        current_spot: float,
                        options_chain: OptionsChain) -> Dict:
        """Comprehensive strategy analysis."""
        # Update current prices for all legs
        for leg in strategy.legs:
            option_data = options_chain.get_option_data(
                leg.contract.underlying, leg.contract.strike, leg.contract.option_type
            )
            if option_data:
                leg.current_price = option_data['market_data'].get('ltp', leg.current_price)
        
        # Calculate metrics
        current_value = strategy.current_value()
        unrealized_pnl = strategy.unrealized_pnl()
        net_premium = strategy.net_premium()
        greeks = strategy.calculate_greeks(options_chain)
        
        # Risk metrics
        days_to_expiry = (strategy.expiry_date - date.today()).days
        time_decay_risk = abs(greeks.get('theta', 0)) * days_to_expiry
        
        # Probability analysis
        prob_profit = OptionsStrategyAnalyzer._calculate_probability_of_profit(
            strategy, current_spot
        )
        
        return {
            'current_value': current_value,
            'unrealized_pnl': unrealized_pnl,
            'net_premium': net_premium,
            'max_profit': strategy.max_profit,
            'max_loss': strategy.max_loss,
            'breakeven_points': strategy.breakeven_points,
            'days_to_expiry': days_to_expiry,
            'greeks': greeks,
            'time_decay_risk': time_decay_risk,
            'probability_of_profit': prob_profit,
            'risk_reward_ratio': abs(strategy.max_profit / strategy.max_loss) if strategy.max_loss else None
        }
    
    @staticmethod
    def _calculate_probability_of_profit(strategy: OptionsStrategy, 
                                       current_spot: float) -> float:
        """Calculate probability of profit using simple model."""
        if not strategy.breakeven_points:
            return 0.5
        
        # Simple assumption: normal distribution with 20% annual volatility
        days_to_expiry = (strategy.expiry_date - date.today()).days
        volatility = 0.20 * np.sqrt(days_to_expiry / 365)
        
        # For strategies with two breakeven points (like straddles)
        if len(strategy.breakeven_points) == 2:
            lower_be, upper_be = sorted(strategy.breakeven_points)
            
            # Probability of being outside breakeven range
            from scipy.stats import norm
            prob_below = norm.cdf((np.log(lower_be / current_spot)) / volatility)
            prob_above = 1 - norm.cdf((np.log(upper_be / current_spot)) / volatility)
            
            return prob_below + prob_above
        
        # For strategies with one breakeven point
        elif len(strategy.breakeven_points) == 1:
            breakeven = strategy.breakeven_points[0]
            
            # Determine if profit is above or below breakeven
            test_spot = current_spot * 1.1  # 10% above current
            test_payoff = 0
            for leg in strategy.legs:
                if leg.contract.option_type == 'CE':
                    intrinsic = max(test_spot - leg.contract.strike, 0)
                else:
                    intrinsic = max(leg.contract.strike - test_spot, 0)
                test_payoff += leg.quantity * (intrinsic - leg.entry_price) * leg.contract.lot_size
            
            from scipy.stats import norm
            if test_payoff > 0:  # Profit above breakeven
                return 1 - norm.cdf((np.log(breakeven / current_spot)) / volatility)
            else:  # Profit below breakeven
                return norm.cdf((np.log(breakeven / current_spot)) / volatility)
        
        return 0.5


# Example usage
if __name__ == "__main__":
    # Create a long straddle
    straddle = OptionsStrategyBuilder.create_straddle(
        underlying="NIFTY",
        strike=18000,
        expiry=date(2024, 1, 25),
        call_price=300,
        put_price=280,
        lot_size=50,
        is_long=True
    )
    
    print(f"Strategy: {straddle.name}")
    print(f"Net Premium: {straddle.net_premium()}")
    print(f"Max Profit: {straddle.max_profit}")
    print(f"Max Loss: {straddle.max_loss}")
    print(f"Breakeven Points: {straddle.breakeven_points}")