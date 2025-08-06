# backtest_genie/risk/var_models.py

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from scipy import stats
from scipy.optimize import minimize
import warnings
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class VaRMethod(Enum):
    HISTORICAL = "historical"
    PARAMETRIC = "parametric"
    MONTE_CARLO = "monte_carlo"


@dataclass
class VaRResult:
    """Value at Risk calculation result"""
    var: float
    cvar: float  # Conditional VaR (Expected Shortfall)
    confidence_level: float
    method: VaRMethod
    horizon_days: int
    portfolio_value: float
    worst_case_loss: float
    
    def to_dict(self) -> Dict:
        return {
            'var': self.var,
            'cvar': self.cvar,
            'confidence_level': self.confidence_level,
            'method': self.method.value,
            'horizon_days': self.horizon_days,
            'portfolio_value': self.portfolio_value,
            'worst_case_loss': self.worst_case_loss
        }


class VaRCalculator:
    """Advanced Value at Risk calculation engine"""
    
    def __init__(self, confidence_levels: List[float] = None):
        self.confidence_levels = confidence_levels or [0.95, 0.99, 0.999]
        self.simulation_cache = {}
        
    def calculate_historical_var(self, returns: pd.Series, 
                               confidence_level: float = 0.95,
                               horizon_days: int = 1) -> VaRResult:
        """
        Calculate Historical VaR using empirical distribution
        """
        if len(returns) < 100:
            logger.warning("Insufficient data for reliable Historical VaR calculation")
            
        # Scale returns for horizon
        if horizon_days > 1:
            scaled_returns = returns * np.sqrt(horizon_days)
        else:
            scaled_returns = returns
            
        # Calculate VaR as percentile
        var_percentile = (1 - confidence_level) * 100
        var = np.percentile(scaled_returns, var_percentile)
        
        # Calculate Conditional VaR (Expected Shortfall)
        tail_losses = scaled_returns[scaled_returns <= var]
        cvar = tail_losses.mean() if len(tail_losses) > 0 else var
        
        portfolio_value = 1.0  # Normalized
        worst_case_loss = scaled_returns.min()
        
        return VaRResult(
            var=abs(var),
            cvar=abs(cvar),
            confidence_level=confidence_level,
            method=VaRMethod.HISTORICAL,
            horizon_days=horizon_days,
            portfolio_value=portfolio_value,
            worst_case_loss=abs(worst_case_loss)
        )
    
    def calculate_parametric_var(self, returns: pd.Series,
                               confidence_level: float = 0.95,
                               horizon_days: int = 1,
                               distribution: str = 'normal') -> VaRResult:
        """
        Calculate Parametric VaR assuming normal or t-distribution
        """
        mean_return = returns.mean()
        std_return = returns.std()
        
        # Scale for horizon
        if horizon_days > 1:
            mean_return *= horizon_days
            std_return *= np.sqrt(horizon_days)
        
        if distribution == 'normal':
            # Normal distribution VaR
            z_score = stats.norm.ppf(1 - confidence_level)
            var = -(mean_return + z_score * std_return)
            
        elif distribution == 't':
            # Student's t-distribution (more conservative for fat tails)
            df = self._estimate_degrees_of_freedom(returns)
            t_score = stats.t.ppf(1 - confidence_level, df)
            var = -(mean_return + t_score * std_return)
            
        else:
            raise ValueError(f"Unsupported distribution: {distribution}")
        
        # Calculate Conditional VaR analytically
        if distribution == 'normal':
            phi = stats.norm.pdf(stats.norm.ppf(1 - confidence_level))
            cvar = var + (std_return * phi / (1 - confidence_level))
        else:
            # For t-distribution, use numerical approximation
            cvar = var * 1.2  # Conservative approximation
        
        portfolio_value = 1.0
        worst_case_loss = var * 2  # Rough estimate
        
        return VaRResult(
            var=var,
            cvar=cvar,
            confidence_level=confidence_level,
            method=VaRMethod.PARAMETRIC,
            horizon_days=horizon_days,
            portfolio_value=portfolio_value,
            worst_case_loss=worst_case_loss
        )
    
    def calculate_monte_carlo_var(self, returns: pd.Series,
                                confidence_level: float = 0.95,
                                horizon_days: int = 1,
                                num_simulations: int = 10000,
                                random_seed: int = 42) -> VaRResult:
        """
        Calculate Monte Carlo VaR using simulation
        """
        np.random.seed(random_seed)
        
        mean_return = returns.mean()
        std_return = returns.std()
        
        # Generate random scenarios
        simulated_returns = np.random.normal(
            mean_return, std_return, 
            (num_simulations, horizon_days)
        )
        
        # Calculate cumulative returns for each path
        if horizon_days > 1:
            cumulative_returns = np.sum(simulated_returns, axis=1)
        else:
            cumulative_returns = simulated_returns.flatten()
        
        # Calculate VaR and CVaR
        var_percentile = (1 - confidence_level) * 100
        var = np.percentile(cumulative_returns, var_percentile)
        
        tail_losses = cumulative_returns[cumulative_returns <= var]
        cvar = tail_losses.mean() if len(tail_losses) > 0 else var
        
        portfolio_value = 1.0
        worst_case_loss = cumulative_returns.min()
        
        return VaRResult(
            var=abs(var),
            cvar=abs(cvar),
            confidence_level=confidence_level,
            method=VaRMethod.MONTE_CARLO,
            horizon_days=horizon_days,
            portfolio_value=portfolio_value,
            worst_case_loss=abs(worst_case_loss)
        )
    
    def calculate_all_var_methods(self, returns: pd.Series,
                                confidence_level: float = 0.95,
                                horizon_days: int = 1) -> Dict[str, VaRResult]:
        """Calculate VaR using all methods for comparison"""
        results = {}
        
        try:
            results['historical'] = self.calculate_historical_var(
                returns, confidence_level, horizon_days
            )
        except Exception as e:
            logger.error(f"Historical VaR calculation failed: {e}")
        
        try:
            results['parametric_normal'] = self.calculate_parametric_var(
                returns, confidence_level, horizon_days, 'normal'
            )
        except Exception as e:
            logger.error(f"Parametric VaR calculation failed: {e}")
        
        try:
            results['parametric_t'] = self.calculate_parametric_var(
                returns, confidence_level, horizon_days, 't'
            )
        except Exception as e:
            logger.error(f"Parametric t-VaR calculation failed: {e}")
        
        try:
            results['monte_carlo'] = self.calculate_monte_carlo_var(
                returns, confidence_level, horizon_days
            )
        except Exception as e:
            logger.error(f"Monte Carlo VaR calculation failed: {e}")
        
        return results
    
    def _estimate_degrees_of_freedom(self, returns: pd.Series) -> float:
        """Estimate degrees of freedom for t-distribution"""
        # Use method of moments or MLE
        try:
            # Simple method: use kurtosis to estimate df
            excess_kurtosis = stats.kurtosis(returns)
            if excess_kurtosis > 0:
                df = 6 / excess_kurtosis + 4
                return max(df, 3)  # Minimum df of 3
            else:
                return 30  # Default to high df (close to normal)
        except:
            return 10  # Conservative default


class StressTesting:
    """Stress testing scenarios for portfolio risk assessment"""
    
    def __init__(self):
        self.scenarios = self._define_stress_scenarios()
    
    def _define_stress_scenarios(self) -> Dict[str, Dict]:
        """Define historical stress testing scenarios"""
        return {
            '2008_financial_crisis': {
                'name': '2008 Financial Crisis',
                'equity_shock': -0.45,  # 45% equity decline
                'bond_shock': 0.15,     # 15% bond rally
                'volatility_multiplier': 3.0,
                'correlation_increase': 0.3,
                'duration_days': 180
            },
            'covid_crash_2020': {
                'name': 'COVID-19 Market Crash',
                'equity_shock': -0.35,  # 35% equity decline
                'bond_shock': 0.08,     # 8% bond rally
                'volatility_multiplier': 4.0,
                'correlation_increase': 0.4,
                'duration_days': 30
            },
            'dot_com_bubble_2000': {
                'name': 'Dot-com Bubble Burst',
                'equity_shock': -0.50,  # 50% tech decline
                'bond_shock': 0.20,     # 20% bond rally
                'volatility_multiplier': 2.5,
                'correlation_increase': 0.2,
                'duration_days': 365
            },
            'black_monday_1987': {
                'name': 'Black Monday 1987',
                'equity_shock': -0.22,  # 22% single day decline
                'bond_shock': 0.05,     # 5% bond rally
                'volatility_multiplier': 5.0,
                'correlation_increase': 0.5,
                'duration_days': 1
            },
            'european_debt_crisis': {
                'name': 'European Debt Crisis',
                'equity_shock': -0.25,  # 25% equity decline
                'bond_shock': -0.10,    # 10% bond decline (credit risk)
                'volatility_multiplier': 2.0,
                'correlation_increase': 0.3,
                'duration_days': 90
            }
        }
    
    def apply_stress_scenario(self, portfolio_returns: pd.Series,
                            scenario_name: str) -> pd.Series:
        """Apply stress scenario to portfolio returns"""
        if scenario_name not in self.scenarios:
            raise ValueError(f"Unknown scenario: {scenario_name}")
        
        scenario = self.scenarios[scenario_name]
        stressed_returns = portfolio_returns.copy()
        
        # Apply shock to returns
        shock_magnitude = scenario['equity_shock']  # Simplified
        stressed_returns = stressed_returns + shock_magnitude
        
        # Increase volatility
        vol_multiplier = scenario['volatility_multiplier']
        mean_return = stressed_returns.mean()
        stressed_returns = mean_return + (stressed_returns - mean_return) * vol_multiplier
        
        return stressed_returns
    
    def run_all_stress_tests(self, portfolio_returns: pd.Series,
                           confidence_level: float = 0.95) -> Dict[str, Dict]:
        """Run all stress scenarios and calculate VaR"""
        var_calculator = VaRCalculator()
        results = {}
        
        for scenario_name in self.scenarios:
            try:
                stressed_returns = self.apply_stress_scenario(
                    portfolio_returns, scenario_name
                )
                
                var_result = var_calculator.calculate_historical_var(
                    stressed_returns, confidence_level
                )
                
                results[scenario_name] = {
                    'scenario': self.scenarios[scenario_name],
                    'var_result': var_result,
                    'stressed_returns_stats': {
                        'mean': stressed_returns.mean(),
                        'std': stressed_returns.std(),
                        'min': stressed_returns.min(),
                        'max': stressed_returns.max()
                    }
                }
            except Exception as e:
                logger.error(f"Stress test {scenario_name} failed: {e}")
                results[scenario_name] = {'error': str(e)}
        
        return results