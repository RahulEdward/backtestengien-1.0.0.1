"""
Implied volatility calculations and volatility smile modeling
"""

import numpy as np
import pandas as pd
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple, Callable
from dataclasses import dataclass
from scipy.optimize import minimize_scalar, brentq
from scipy.interpolate import interp1d, UnivariateSpline
from scipy.stats import norm
import warnings
from .options import OptionContract, OptionsChain, GreeksCalculator


@dataclass
class VolatilityPoint:
    """Single point on volatility surface"""
    strike: float
    expiry: date
    implied_vol: float
    delta: float
    option_type: str
    bid_iv: Optional[float] = None
    ask_iv: Optional[float] = None
    
    @property
    def moneyness(self) -> float:
        """Calculate moneyness (will be set externally)"""
        return getattr(self, '_moneyness', 0)
    
    @moneyness.setter
    def moneyness(self, value: float):
        self._moneyness = value


class ImpliedVolatilityCalculator:
    """Calculate implied volatility from option prices"""
    
    @staticmethod
    def calculate_iv(
        option_price: float,
        spot_price: float,
        strike: float,
        time_to_expiry: float,
        risk_free_rate: float,
        option_type: str,
        dividend_yield: float = 0.0,
        initial_guess: float = 0.2
    ) -> float:
        """
        Calculate implied volatility using Brent's method
        
        Args:
            option_price: Market price of option
            spot_price: Current price of underlying
            strike: Strike price
            time_to_expiry: Time to expiry in years
            risk_free_rate: Risk-free rate
            option_type: 'CE' for call, 'PE' for put
            dividend_yield: Dividend yield
            initial_guess: Initial volatility guess
        """
        if time_to_expiry <= 0:
            # For expired options, return intrinsic value based IV
            if option_type == 'CE':
                intrinsic = max(0, spot_price - strike)
            else:
                intrinsic = max(0, strike - spot_price)
            
            if option_price <= intrinsic:
                return 0.001  # Minimum volatility
            else:
                return 0.001  # Can't calculate IV for expired options
        
        def objective(vol):
            try:
                bs_price = GreeksCalculator.black_scholes_price(
                    spot_price, strike, time_to_expiry, risk_free_rate,
                    vol, option_type, dividend_yield
                )
                return bs_price - option_price
            except:
                return float('inf')
        
        try:
            # Use Brent's method to find root
            iv = brentq(objective, 0.001, 5.0, xtol=1e-6, maxiter=100)
            return max(0.001, min(5.0, iv))
        except:
            # Fallback to Newton-Raphson method
            return ImpliedVolatilityCalculator._newton_raphson_iv(
                option_price, spot_price, strike, time_to_expiry,
                risk_free_rate, option_type, dividend_yield, initial_guess
            )
    
    @staticmethod
    def _newton_raphson_iv(
        option_price: float,
        spot_price: float,
        strike: float,
        time_to_expiry: float,
        risk_free_rate: float,
        option_type: str,
        dividend_yield: float,
        initial_guess: float,
        max_iterations: int = 100,
        tolerance: float = 1e-6
    ) -> float:
        """Newton-Raphson method for IV calculation"""
        
        vol = initial_guess
        
        for i in range(max_iterations):
            try:
                # Calculate option price and vega
                bs_price = GreeksCalculator.black_scholes_price(
                    spot_price, strike, time_to_expiry, risk_free_rate,
                    vol, option_type, dividend_yield
                )
                
                greeks = GreeksCalculator.calculate_greeks(
                    spot_price, strike, time_to_expiry, risk_free_rate,
                    vol, option_type, dividend_yield
                )
                
                vega = greeks.vega * 100  # Convert to percentage
                
                if abs(vega) < 1e-10:
                    break
                
                # Newton-Raphson update
                price_diff = bs_price - option_price
                vol_new = vol - price_diff / vega
                
                # Ensure volatility stays within bounds
                vol_new = max(0.001, min(5.0, vol_new))
                
                if abs(vol_new - vol) < tolerance:
                    return vol_new
                
                vol = vol_new
                
            except:
                break
        
        return max(0.001, min(5.0, vol))
    
    @staticmethod
    def calculate_chain_iv(
        options_chain: OptionsChain,
        spot_price: float,
        risk_free_rate: float = 0.06,
        dividend_yield: float = 0.0
    ) -> Dict[str, float]:
        """Calculate IV for entire options chain"""
        
        iv_data = {}
        
        for contract_id, contract in options_chain.contracts.items():
            market_data = options_chain.market_data.get(contract_id, {})
            
            if 'last_price' not in market_data or market_data['last_price'] <= 0:
                continue
            
            # Calculate time to expiry
            today = date.today()
            time_to_expiry = (contract.expiry - today).days / 365.0
            
            if time_to_expiry <= 0:
                continue
            
            try:
                iv = ImpliedVolatilityCalculator.calculate_iv(
                    market_data['last_price'],
                    spot_price,
                    contract.strike,
                    time_to_expiry,
                    risk_free_rate,
                    contract.option_type,
                    dividend_yield
                )
                iv_data[contract_id] = iv
            except:
                continue
        
        return iv_data


class VolatilitySmile:
    """Model and analyze volatility smile/skew"""
    
    def __init__(self, underlying: str):
        self.underlying = underlying
        self.vol_points: List[VolatilityPoint] = []
        self.smile_params: Dict = {}
        
    def add_vol_point(self, vol_point: VolatilityPoint):
        """Add volatility point to smile"""
        self.vol_points.append(vol_point)
        
    def calculate_moneyness(self, spot_price: float):
        """Calculate moneyness for all points"""
        for point in self.vol_points:
            if point.option_type == 'CE':
                point.moneyness = point.strike / spot_price
            else:
                point.moneyness = spot_price / point.strike
    
    def fit_smile(self, expiry: date, spot_price: float, model: str = 'sabr') -> Dict:
        """
        Fit volatility smile model
        
        Args:
            expiry: Expiry date to fit
            spot_price: Current spot price
            model: Model type ('sabr', 'svi', 'polynomial')
        """
        # Filter points for specific expiry
        expiry_points = [p for p in self.vol_points if p.expiry == expiry]
        
        if len(expiry_points) < 3:
            return {'error': 'Insufficient data points for fitting'}
        
        # Calculate moneyness
        strikes = np.array([p.strike for p in expiry_points])
        ivs = np.array([p.implied_vol for p in expiry_points])
        moneyness = strikes / spot_price
        
        if model.lower() == 'sabr':
            return self._fit_sabr_model(moneyness, ivs, spot_price)
        elif model.lower() == 'svi':
            return self._fit_svi_model(moneyness, ivs)
        elif model.lower() == 'polynomial':
            return self._fit_polynomial_model(moneyness, ivs)
        else:
            raise ValueError(f"Unsupported model: {model}")
    
    def _fit_sabr_model(self, moneyness: np.ndarray, ivs: np.ndarray, spot_price: float) -> Dict:
        """Fit SABR (Stochastic Alpha Beta Rho) model"""
        
        def sabr_vol(K, F, T, alpha, beta, rho, nu):
            """SABR volatility formula"""
            if abs(K - F) < 1e-10:
                # ATM case
                return alpha * (F ** (beta - 1)) * (
                    1 + ((beta - 1)**2 / 24) * (alpha**2 / (F**(2 - 2*beta))) * T +
                    (rho * beta * nu * alpha / (4 * F**(1 - beta))) * T +
                    ((2 - 3*rho**2) / 24) * nu**2 * T
                )
            else:
                # Non-ATM case (simplified)
                z = (nu / alpha) * (F * K)**((1 - beta) / 2) * np.log(F / K)
                x_z = np.log((np.sqrt(1 - 2*rho*z + z**2) + z - rho) / (1 - rho))
                
                return (alpha / ((F * K)**((1 - beta) / 2) * 
                       (1 + ((beta - 1)**2 / 24) * (np.log(F / K))**2))) * (z / x_z)
        
        # Initial parameter guess
        initial_params = [0.2, 0.5, 0.0, 0.3]  # alpha, beta, rho, nu
        
        def objective(params):
            alpha, beta, rho, nu = params
            try:
                model_ivs = np.array([
                    sabr_vol(strike * spot_price, spot_price, 0.25, alpha, beta, rho, nu)
                    for strike in moneyness
                ])
                return np.sum((model_ivs - ivs)**2)
            except:
                return 1e10
        
        try:
            from scipy.optimize import minimize
            result = minimize(objective, initial_params, method='L-BFGS-B',
                            bounds=[(0.01, 2), (0.01, 1), (-0.99, 0.99), (0.01, 2)])
            
            if result.success:
                alpha, beta, rho, nu = result.x
                return {
                    'model': 'SABR',
                    'alpha': alpha,
                    'beta': beta,
                    'rho': rho,
                    'nu': nu,
                    'rmse': np.sqrt(result.fun / len(ivs)),
                    'success': True
                }
        except:
            pass
        
        return {'model': 'SABR', 'success': False, 'error': 'Fitting failed'}
    
    def _fit_svi_model(self, moneyness: np.ndarray, ivs: np.ndarray) -> Dict:
        """Fit SVI (Stochastic Volatility Inspired) model"""
        
        log_moneyness = np.log(moneyness)
        total_var = ivs**2  # Assuming short time to expiry
        
        def svi_formula(k, a, b, rho, m, sigma):
            """SVI total variance formula"""
            return a + b * (rho * (k - m) + np.sqrt((k - m)**2 + sigma**2))
        
        # Initial parameter guess
        initial_params = [0.04, 0.1, -0.3, 0.0, 0.2]  # a, b, rho, m, sigma
        
        def objective(params):
            a, b, rho, m, sigma = params
            try:
                model_vars = np.array([
                    svi_formula(k, a, b, rho, m, sigma) for k in log_moneyness
                ])
                return np.sum((model_vars - total_var)**2)
            except:
                return 1e10
        
        try:
            from scipy.optimize import minimize
            result = minimize(objective, initial_params, method='L-BFGS-B')
            
            if result.success:
                a, b, rho, m, sigma = result.x
                return {
                    'model': 'SVI',
                    'a': a,
                    'b': b,
                    'rho': rho,
                    'm': m,
                    'sigma': sigma,
                    'rmse': np.sqrt(result.fun / len(ivs)),
                    'success': True
                }
        except:
            pass
        
        return {'model': 'SVI', 'success': False, 'error': 'Fitting failed'}
    
    def _fit_polynomial_model(self, moneyness: np.ndarray, ivs: np.ndarray, degree: int = 3) -> Dict:
        """Fit polynomial model to volatility smile"""
        
        try:
            log_moneyness = np.log(moneyness)
            coeffs = np.polyfit(log_moneyness, ivs, degree)
            
            # Calculate R-squared
            model_ivs = np.polyval(coeffs, log_moneyness)
            ss_res = np.sum((ivs - model_ivs)**2)
            ss_tot = np.sum((ivs - np.mean(ivs))**2)
            r_squared = 1 - (ss_res / ss_tot)
            
            return {
                'model': 'Polynomial',
                'degree': degree,
                'coefficients': coeffs.tolist(),
                'r_squared': r_squared,
                'rmse': np.sqrt(ss_res / len(ivs)),
                'success': True
            }
        except:
            return {'model': 'Polynomial', 'success': False, 'error': 'Fitting failed'}
    
    def interpolate_vol(self, strike: float, expiry: date, spot_price: float) -> Optional[float]:
        """Interpolate volatility for given strike and expiry"""
        
        # Filter points for specific expiry
        expiry_points = [p for p in self.vol_points if p.expiry == expiry]
        
        if len(expiry_points) < 2:
            return None
        
        strikes = np.array([p.strike for p in expiry_points])
        ivs = np.array([p.implied_vol for p in expiry_points])
        
        # Sort by strike
        sort_idx = np.argsort(strikes)
        strikes = strikes[sort_idx]
        ivs = ivs[sort_idx]
        
        # Check if strike is within range
        if strike < strikes[0] or strike > strikes[-1]:
            # Extrapolate using edge values
            if strike < strikes[0]:
                return ivs[0]
            else:
                return ivs[-1]
        
        # Interpolate
        try:
            interpolator = interp1d(strikes, ivs, kind='cubic', fill_value='extrapolate')
            return float(interpolator(strike))
        except:
            # Fallback to linear interpolation
            interpolator = interp1d(strikes, ivs, kind='linear', fill_value='extrapolate')
            return float(interpolator(strike))
    
    def calculate_skew_metrics(self, expiry: date) -> Dict:
        """Calculate volatility skew metrics"""
        
        expiry_points = [p for p in self.vol_points if p.expiry == expiry]
        
        if len(expiry_points) < 3:
            return {'error': 'Insufficient data points'}
        
        # Separate calls and puts
        calls = [p for p in expiry_points if p.option_type == 'CE']
        puts = [p for p in expiry_points if p.option_type == 'PE']
        
        # Calculate skew (difference between OTM put and call volatilities)
        if calls and puts:
            call_strikes = [p.strike for p in calls]
            put_strikes = [p.strike for p in puts]
            
            # Find comparable strikes
            otm_call_vol = min([p.implied_vol for p in calls], default=0)
            otm_put_vol = max([p.implied_vol for p in puts], default=0)
            
            skew = otm_put_vol - otm_call_vol
        else:
            skew = 0
        
        # Calculate smile curvature (convexity)
        all_strikes = sorted([p.strike for p in expiry_points])
        all_ivs = [p.implied_vol for p in sorted(expiry_points, key=lambda x: x.strike)]
        
        if len(all_ivs) >= 3:
            # Second derivative approximation
            curvature = np.mean([
                all_ivs[i+1] - 2*all_ivs[i] + all_ivs[i-1]
                for i in range(1, len(all_ivs)-1)
            ])
        else:
            curvature = 0
        
        return {
            'skew': skew,
            'curvature': curvature,
            'min_iv': min([p.implied_vol for p in expiry_points]),
            'max_iv': max([p.implied_vol for p in expiry_points]),
            'atm_iv': np.mean([p.implied_vol for p in expiry_points]),  # Simplified
            'data_points': len(expiry_points)
        }


class VolatilitySurface:
    """3D volatility surface modeling"""
    
    def __init__(self, underlying: str):
        self.underlying = underlying
        self.vol_data: Dict[date, VolatilitySmile] = {}
        
    def add_smile(self, expiry: date, smile: VolatilitySmile):
        """Add volatility smile for specific expiry"""
        self.vol_data[expiry] = smile
        
    def get_vol(self, strike: float, expiry: date, spot_price: float) -> Optional[float]:
        """Get volatility from surface"""
        
        if expiry in self.vol_data:
            return self.vol_data[expiry].interpolate_vol(strike, expiry, spot_price)
        
        # Interpolate between expiries
        available_expiries = sorted(self.vol_data.keys())
        
        if not available_expiries:
            return None
        
        if expiry <= available_expiries[0]:
            return self.vol_data[available_expiries[0]].interpolate_vol(strike, expiry, spot_price)
        
        if expiry >= available_expiries[-1]:
            return self.vol_data[available_expiries[-1]].interpolate_vol(strike, expiry, spot_price)
        
        # Find surrounding expiries
        before_expiry = max([e for e in available_expiries if e <= expiry])
        after_expiry = min([e for e in available_expiries if e >= expiry])
        
        vol_before = self.vol_data[before_expiry].interpolate_vol(strike, before_expiry, spot_price)
        vol_after = self.vol_data[after_expiry].interpolate_vol(strike, after_expiry, spot_price)
        
        if vol_before is None or vol_after is None:
            return None
        
        # Time interpolation
        days_total = (after_expiry - before_expiry).days
        days_to_target = (expiry - before_expiry).days
        
        if days_total == 0:
            return vol_before
        
        weight = days_to_target / days_total
        return vol_before * (1 - weight) + vol_after * weight
    
    def build_surface_from_chain(
        self,
        options_chain: OptionsChain,
        spot_price: float,
        risk_free_rate: float = 0.06
    ):
        """Build volatility surface from options chain"""
        
        # Calculate IVs for all contracts
        iv_data = ImpliedVolatilityCalculator.calculate_chain_iv(
            options_chain, spot_price, risk_free_rate
        )
        
        # Group by expiry
        expiry_groups = {}
        for contract_id, iv in iv_data.items():
            contract = options_chain.contracts[contract_id]
            
            if contract.expiry not in expiry_groups:
                expiry_groups[contract.expiry] = []
            
            vol_point = VolatilityPoint(
                strike=contract.strike,
                expiry=contract.expiry,
                implied_vol=iv,
                delta=0,  # Will be calculated later
                option_type=contract.option_type
            )
            expiry_groups[contract.expiry].append(vol_point)
        
        # Create smiles for each expiry
        for expiry, points in expiry_groups.items():
            smile = VolatilitySmile(self.underlying)
            for point in points:
                smile.add_vol_point(point)
            
            smile.calculate_moneyness(spot_price)
            self.add_smile(expiry, smile)