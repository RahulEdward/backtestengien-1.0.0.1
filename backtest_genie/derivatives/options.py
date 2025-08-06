"""
Options trading module with complete Greeks calculation and options chain handling.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
from datetime import datetime, date
from scipy.stats import norm
from scipy.optimize import brentq
import logging

logger = logging.getLogger(__name__)


@dataclass
class OptionContract:
    """Represents an option contract with all necessary details."""
    symbol: str
    underlying: str
    strike: float
    expiry: date
    option_type: str  # 'CE' or 'PE'
    lot_size: int
    tick_size: float = 0.05
    contract_multiplier: int = 1
    
    def __post_init__(self):
        if self.option_type not in ['CE', 'PE']:
            raise ValueError("option_type must be 'CE' or 'PE'")


@dataclass
class Greeks:
    """Container for option Greeks."""
    delta: float
    gamma: float
    theta: float
    vega: float
    rho: float
    
    def to_dict(self) -> Dict[str, float]:
        return {
            'delta': self.delta,
            'gamma': self.gamma,
            'theta': self.theta,
            'vega': self.vega,
            'rho': self.rho
        }


class BlackScholesCalculator:
    """Black-Scholes model for options pricing and Greeks calculation."""
    
    @staticmethod
    def d1(S: float, K: float, T: float, r: float, sigma: float) -> float:
        """Calculate d1 parameter."""
        return (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    
    @staticmethod
    def d2(S: float, K: float, T: float, r: float, sigma: float) -> float:
        """Calculate d2 parameter."""
        return BlackScholesCalculator.d1(S, K, T, r, sigma) - sigma * np.sqrt(T)
    
    @staticmethod
    def option_price(S: float, K: float, T: float, r: float, sigma: float, 
                    option_type: str) -> float:
        """Calculate option price using Black-Scholes formula."""
        if T <= 0:
            if option_type.upper() == 'CE':
                return max(S - K, 0)
            else:
                return max(K - S, 0)
        
        d1 = BlackScholesCalculator.d1(S, K, T, r, sigma)
        d2 = BlackScholesCalculator.d2(S, K, T, r, sigma)
        
        if option_type.upper() == 'CE':
            price = S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
        else:
            price = K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)
        
        return max(price, 0)
    
    @staticmethod
    def calculate_greeks(S: float, K: float, T: float, r: float, sigma: float,
                        option_type: str) -> Greeks:
        """Calculate all Greeks for an option."""
        if T <= 0:
            # At expiry
            if option_type.upper() == 'CE':
                delta = 1.0 if S > K else 0.0
            else:
                delta = -1.0 if S < K else 0.0
            
            return Greeks(
                delta=delta,
                gamma=0.0,
                theta=0.0,
                vega=0.0,
                rho=0.0
            )
        
        d1 = BlackScholesCalculator.d1(S, K, T, r, sigma)
        d2 = BlackScholesCalculator.d2(S, K, T, r, sigma)
        
        # Delta
        if option_type.upper() == 'CE':
            delta = norm.cdf(d1)
        else:
            delta = -norm.cdf(-d1)
        
        # Gamma (same for calls and puts)
        gamma = norm.pdf(d1) / (S * sigma * np.sqrt(T))
        
        # Theta
        theta_common = -(S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T))
        if option_type.upper() == 'CE':
            theta = theta_common - r * K * np.exp(-r * T) * norm.cdf(d2)
        else:
            theta = theta_common + r * K * np.exp(-r * T) * norm.cdf(-d2)
        theta /= 365  # Convert to per day
        
        # Vega (same for calls and puts)
        vega = S * norm.pdf(d1) * np.sqrt(T) / 100  # Per 1% change in volatility
        
        # Rho
        if option_type.upper() == 'CE':
            rho = K * T * np.exp(-r * T) * norm.cdf(d2) / 100
        else:
            rho = -K * T * np.exp(-r * T) * norm.cdf(-d2) / 100
        
        return Greeks(delta=delta, gamma=gamma, theta=theta, vega=vega, rho=rho)


class ImpliedVolatilityCalculator:
    """Calculate implied volatility from market prices."""
    
    @staticmethod
    def calculate_iv(market_price: float, S: float, K: float, T: float, 
                    r: float, option_type: str, 
                    initial_guess: float = 0.2) -> Optional[float]:
        """Calculate implied volatility using Brent's method."""
        if T <= 0:
            return None
        
        def objective(sigma):
            try:
                theoretical_price = BlackScholesCalculator.option_price(
                    S, K, T, r, sigma, option_type
                )
                return theoretical_price - market_price
            except:
                return float('inf')
        
        try:
            # Try to find bounds where function changes sign
            low, high = 0.001, 5.0
            if objective(low) * objective(high) > 0:
                return None
            
            iv = brentq(objective, low, high, xtol=1e-6, maxiter=100)
            return max(iv, 0.001)  # Minimum IV of 0.1%
        except:
            return None


class OptionsChain:
    """Manages complete options chain data with Greeks."""
    
    def __init__(self):
        self.chain_data: Dict[str, Dict[float, Dict[str, Dict]]] = {}
        self.underlying_prices: Dict[str, float] = {}
        self.risk_free_rate: float = 0.06  # 6% default
        
    def add_contract(self, contract: OptionContract, market_data: Dict):
        """Add option contract to chain."""
        if contract.underlying not in self.chain_data:
            self.chain_data[contract.underlying] = {}
        
        if contract.strike not in self.chain_data[contract.underlying]:
            self.chain_data[contract.underlying][contract.strike] = {}
        
        self.chain_data[contract.underlying][contract.strike][contract.option_type] = {
            'contract': contract,
            'market_data': market_data,
            'greeks': None,
            'implied_volatility': None
        }
    
    def update_underlying_price(self, symbol: str, price: float):
        """Update underlying asset price."""
        self.underlying_prices[symbol] = price
        self._recalculate_greeks(symbol)
    
    def _recalculate_greeks(self, underlying: str):
        """Recalculate Greeks for all options of an underlying."""
        if underlying not in self.chain_data:
            return
        
        S = self.underlying_prices.get(underlying)
        if S is None:
            return
        
        for strike in self.chain_data[underlying]:
            for option_type in self.chain_data[underlying][strike]:
                option_data = self.chain_data[underlying][strike][option_type]
                contract = option_data['contract']
                market_data = option_data['market_data']
                
                # Calculate time to expiry
                T = (contract.expiry - date.today()).days / 365.0
                
                # Calculate implied volatility
                market_price = market_data.get('ltp', 0)
                if market_price > 0:
                    iv = ImpliedVolatilityCalculator.calculate_iv(
                        market_price, S, contract.strike, T, 
                        self.risk_free_rate, contract.option_type
                    )
                    option_data['implied_volatility'] = iv
                    
                    # Calculate Greeks using implied volatility
                    if iv:
                        greeks = BlackScholesCalculator.calculate_greeks(
                            S, contract.strike, T, self.risk_free_rate, iv, 
                            contract.option_type
                        )
                        option_data['greeks'] = greeks
    
    def get_option_data(self, underlying: str, strike: float, 
                       option_type: str) -> Optional[Dict]:
        """Get option data including Greeks."""
        try:
            return self.chain_data[underlying][strike][option_type]
        except KeyError:
            return None
    
    def get_chain_dataframe(self, underlying: str) -> pd.DataFrame:
        """Get options chain as DataFrame."""
        if underlying not in self.chain_data:
            return pd.DataFrame()
        
        rows = []
        for strike in sorted(self.chain_data[underlying].keys()):
            row = {'strike': strike}
            
            for option_type in ['PE', 'CE']:
                if option_type in self.chain_data[underlying][strike]:
                    data = self.chain_data[underlying][strike][option_type]
                    prefix = option_type.lower()
                    
                    # Market data
                    market_data = data['market_data']
                    row[f'{prefix}_ltp'] = market_data.get('ltp', 0)
                    row[f'{prefix}_bid'] = market_data.get('bid', 0)
                    row[f'{prefix}_ask'] = market_data.get('ask', 0)
                    row[f'{prefix}_volume'] = market_data.get('volume', 0)
                    row[f'{prefix}_oi'] = market_data.get('open_interest', 0)
                    
                    # Greeks
                    if data['greeks']:
                        greeks = data['greeks']
                        row[f'{prefix}_delta'] = greeks.delta
                        row[f'{prefix}_gamma'] = greeks.gamma
                        row[f'{prefix}_theta'] = greeks.theta
                        row[f'{prefix}_vega'] = greeks.vega
                        row[f'{prefix}_rho'] = greeks.rho
                    
                    # IV
                    row[f'{prefix}_iv'] = data['implied_volatility']
            
            rows.append(row)
        
        return pd.DataFrame(rows)
    
    def calculate_portfolio_greeks(self, positions: List[Dict]) -> Dict[str, float]:
        """Calculate portfolio-level Greeks."""
        total_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        
        for position in positions:
            underlying = position['underlying']
            strike = position['strike']
            option_type = position['option_type']
            quantity = position['quantity']
            
            option_data = self.get_option_data(underlying, strike, option_type)
            if option_data and option_data['greeks']:
                greeks = option_data['greeks']
                contract = option_data['contract']
                
                # Scale by quantity and lot size
                multiplier = quantity * contract.lot_size
                
                total_greeks['delta'] += greeks.delta * multiplier
                total_greeks['gamma'] += greeks.gamma * multiplier
                total_greeks['theta'] += greeks.theta * multiplier
                total_greeks['vega'] += greeks.vega * multiplier
                total_greeks['rho'] += greeks.rho * multiplier
        
        return total_greeks


class VolatilitySmileModeler:
    """Model volatility smile and surface."""
    
    @staticmethod
    def fit_smile(strikes: List[float], ivs: List[float], 
                  spot_price: float) -> Dict[str, float]:
        """Fit volatility smile using polynomial regression."""
        if len(strikes) < 3 or len(ivs) < 3:
            return {}
        
        # Convert to moneyness
        moneyness = np.array([strike / spot_price for strike in strikes])
        iv_array = np.array(ivs)
        
        # Remove NaN values
        valid_mask = ~np.isnan(iv_array)
        moneyness = moneyness[valid_mask]
        iv_array = iv_array[valid_mask]
        
        if len(moneyness) < 3:
            return {}
        
        try:
            # Fit quadratic polynomial
            coeffs = np.polyfit(moneyness, iv_array, 2)
            
            # Calculate smile metrics
            atm_iv = np.polyval(coeffs, 1.0)  # At-the-money IV
            skew = coeffs[1]  # Linear coefficient indicates skew
            convexity = coeffs[0]  # Quadratic coefficient indicates convexity
            
            return {
                'atm_iv': atm_iv,
                'skew': skew,
                'convexity': convexity,
                'r_squared': np.corrcoef(iv_array, np.polyval(coeffs, moneyness))[0, 1] ** 2
            }
        except:
            return {}
    
    @staticmethod
    def interpolate_iv(target_strike: float, strikes: List[float], 
                      ivs: List[float], spot_price: float) -> Optional[float]:
        """Interpolate implied volatility for a given strike."""
        smile_params = VolatilitySmileModeler.fit_smile(strikes, ivs, spot_price)
        if not smile_params:
            return None
        
        try:
            moneyness = target_strike / spot_price
            # Use fitted polynomial coefficients
            coeffs = np.polyfit(
                [s / spot_price for s in strikes], ivs, 2
            )
            return np.polyval(coeffs, moneyness)
        except:
            return None


class OptionsAssignmentSimulator:
    """Simulate options assignment and exercise."""
    
    @staticmethod
    def check_early_exercise(contract: OptionContract, current_price: float,
                           time_to_expiry: float, risk_free_rate: float,
                           dividend_yield: float = 0) -> bool:
        """Check if American option should be exercised early."""
        if contract.option_type == 'CE':
            # Call options: exercise early only if dividend > time value
            if dividend_yield == 0:
                return False
            
            # Simplified early exercise check
            intrinsic_value = max(current_price - contract.strike, 0)
            time_value_threshold = contract.strike * risk_free_rate * time_to_expiry
            
            return intrinsic_value > time_value_threshold
        
        else:  # Put option
            # Put options: more likely to be exercised early when deep ITM
            intrinsic_value = max(contract.strike - current_price, 0)
            
            # Exercise if deep in-the-money and close to expiry
            if time_to_expiry < 0.1 and intrinsic_value > current_price * 0.1:
                return True
            
            return False
    
    @staticmethod
    def simulate_assignment_probability(contract: OptionContract, 
                                      current_price: float,
                                      time_to_expiry: float) -> float:
        """Calculate probability of assignment."""
        if time_to_expiry <= 0:
            # At expiry, assignment is certain if ITM
            if contract.option_type == 'CE':
                return 1.0 if current_price > contract.strike else 0.0
            else:
                return 1.0 if current_price < contract.strike else 0.0
        
        # Before expiry, assignment probability increases as option goes deeper ITM
        if contract.option_type == 'CE':
            moneyness = current_price / contract.strike
            if moneyness <= 1.0:
                return 0.0
            else:
                # Higher probability for deeper ITM options
                return min(0.95, (moneyness - 1.0) * 10)
        else:
            moneyness = contract.strike / current_price
            if moneyness <= 1.0:
                return 0.0
            else:
                return min(0.95, (moneyness - 1.0) * 10)


# Example usage and testing
if __name__ == "__main__":
    # Create sample option contract
    contract = OptionContract(
        symbol="NIFTY24JAN18000CE",
        underlying="NIFTY",
        strike=18000,
        expiry=date(2024, 1, 25),
        option_type="CE",
        lot_size=50
    )
    
    # Test Black-Scholes calculation
    S, K, T, r, sigma = 18500, 18000, 0.1, 0.06, 0.2
    
    price = BlackScholesCalculator.option_price(S, K, T, r, sigma, "CE")
    greeks = BlackScholesCalculator.calculate_greeks(S, K, T, r, sigma, "CE")
    
    print(f"Option Price: {price:.2f}")
    print(f"Greeks: {greeks}")
    
    # Test implied volatility
    iv = ImpliedVolatilityCalculator.calculate_iv(520, S, K, T, r, "CE")
    print(f"Implied Volatility: {iv:.4f}")