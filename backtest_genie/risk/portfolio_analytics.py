# backtest_genie/risk/portfolio_analytics.py

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
import matplotlib.pyplot as plt
import seaborn as sns
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


@dataclass
class DrawdownAnalysis:
    """Comprehensive drawdown analysis results"""
    max_drawdown: float
    max_drawdown_duration: int
    current_drawdown: float
    current_drawdown_duration: int
    recovery_time: int
    drawdown_periods: List[Dict]
    underwater_curve: pd.Series
    
    def to_dict(self) -> Dict:
        return {
            'max_drawdown': self.max_drawdown,
            'max_drawdown_duration': self.max_drawdown_duration,
            'current_drawdown': self.current_drawdown,
            'current_drawdown_duration': self.current_drawdown_duration,
            'recovery_time': self.recovery_time,
            'num_drawdown_periods': len(self.drawdown_periods)
        }


class PortfolioAnalytics:
    """Advanced portfolio analytics and risk metrics"""
    
    def __init__(self):
        self.correlation_cache = {}
        
    def calculate_drawdown_analysis(self, portfolio_values: pd.Series) -> DrawdownAnalysis:
        """
        Comprehensive drawdown analysis including duration and recovery
        """
        # Calculate running maximum (peak)
        running_max = portfolio_values.expanding().max()
        
        # Calculate drawdown
        drawdown = (portfolio_values - running_max) / running_max
        
        # Find drawdown periods
        drawdown_periods = []
        in_drawdown = False
        start_idx = None
        peak_value = None
        
        for i, (date, dd_value) in enumerate(drawdown.items()):
            if dd_value < -0.001 and not in_drawdown:  # Start of drawdown (0.1% threshold)
                in_drawdown = True
                start_idx = i
                peak_value = running_max.iloc[i]
                
            elif dd_value >= -0.001 and in_drawdown:  # End of drawdown
                in_drawdown = False
                end_idx = i
                duration = end_idx - start_idx
                trough_value = portfolio_values.iloc[start_idx:end_idx+1].min()
                max_dd_in_period = ((trough_value - peak_value) / peak_value)
                
                drawdown_periods.append({
                    'start_date': drawdown.index[start_idx],
                    'end_date': drawdown.index[end_idx],
                    'duration_days': duration,
                    'max_drawdown': max_dd_in_period,
                    'peak_value': peak_value,
                    'trough_value': trough_value,
                    'recovery_value': portfolio_values.iloc[end_idx]
                })
        
        # Handle ongoing drawdown
        current_drawdown = drawdown.iloc[-1]
        current_drawdown_duration = 0
        if in_drawdown and start_idx is not None:
            current_drawdown_duration = len(drawdown) - start_idx - 1
        
        # Calculate maximum drawdown and its duration
        max_drawdown = drawdown.min()
        max_dd_idx = drawdown.idxmin()
        
        # Find duration of maximum drawdown
        max_dd_duration = 0
        recovery_time = 0
        
        if drawdown_periods:
            max_dd_period = max(drawdown_periods, key=lambda x: abs(x['max_drawdown']))
            max_dd_duration = max_dd_period['duration_days']
            
            # Calculate average recovery time
            recovery_times = [p['duration_days'] for p in drawdown_periods if p['max_drawdown'] < -0.05]
            recovery_time = int(np.mean(recovery_times)) if recovery_times else 0
        
        return DrawdownAnalysis(
            max_drawdown=max_drawdown,
            max_drawdown_duration=max_dd_duration,
            current_drawdown=current_drawdown,
            current_drawdown_duration=current_drawdown_duration,
            recovery_time=recovery_time,
            drawdown_periods=drawdown_periods,
            underwater_curve=drawdown
        )
    
    def calculate_correlation_matrix(self, returns_data: pd.DataFrame,
                                   method: str = 'pearson',
                                   min_periods: int = 30) -> pd.DataFrame:
        """
        Calculate correlation matrix with various methods
        """
        cache_key = f"{hash(str(returns_data.columns.tolist()))}_{method}_{min_periods}"
        
        if cache_key in self.correlation_cache:
            return self.correlation_cache[cache_key]
        
        if method == 'pearson':
            corr_matrix = returns_data.corr(method='pearson', min_periods=min_periods)
        elif method == 'spearman':
            corr_matrix = returns_data.corr(method='spearman', min_periods=min_periods)
        elif method == 'kendall':
            corr_matrix = returns_data.corr(method='kendall', min_periods=min_periods)
        elif method == 'rolling':
            # Rolling correlation (default 30-day window)
            corr_matrix = returns_data.rolling(window=30).corr().iloc[-len(returns_data.columns):]
        else:
            raise ValueError(f"Unsupported correlation method: {method}")
        
        self.correlation_cache[cache_key] = corr_matrix
        return corr_matrix
    
    def create_portfolio_heatmap(self, correlation_matrix: pd.DataFrame,
                               title: str = "Portfolio Correlation Heatmap",
                               figsize: Tuple[int, int] = (12, 10)) -> plt.Figure:
        """
        Create correlation heatmap with risk clustering
        """
        fig, ax = plt.subplots(figsize=figsize)
        
        # Create heatmap
        mask = np.triu(np.ones_like(correlation_matrix, dtype=bool))
        sns.heatmap(
            correlation_matrix,
            mask=mask,
            annot=True,
            cmap='RdYlBu_r',
            center=0,
            square=True,
            fmt='.2f',
            cbar_kws={"shrink": .8},
            ax=ax
        )
        
        ax.set_title(title, fontsize=16, fontweight='bold')
        plt.tight_layout()
        
        return fig
    
    def identify_risk_clusters(self, correlation_matrix: pd.DataFrame,
                             threshold: float = 0.7) -> Dict[str, List[str]]:
        """
        Identify highly correlated asset clusters for risk management
        """
        clusters = {}
        processed_assets = set()
        cluster_id = 1
        
        for asset in correlation_matrix.columns:
            if asset in processed_assets:
                continue
                
            # Find highly correlated assets
            high_corr_assets = correlation_matrix[asset][
                (correlation_matrix[asset] >= threshold) & 
                (correlation_matrix[asset] < 1.0)
            ].index.tolist()
            
            if high_corr_assets:
                cluster_name = f"Cluster_{cluster_id}"
                clusters[cluster_name] = [asset] + high_corr_assets
                processed_assets.update([asset] + high_corr_assets)
                cluster_id += 1
        
        return clusters
    
    def calculate_risk_adjusted_metrics(self, returns: pd.Series,
                                      benchmark_returns: pd.Series = None,
                                      risk_free_rate: float = 0.02) -> Dict[str, float]:
        """
        Calculate comprehensive risk-adjusted performance metrics
        """
        # Basic statistics
        total_return = (1 + returns).prod() - 1
        annualized_return = (1 + returns.mean()) ** 252 - 1
        annualized_volatility = returns.std() * np.sqrt(252)
        
        # Sharpe Ratio
        excess_returns = returns - risk_free_rate / 252
        sharpe_ratio = excess_returns.mean() / returns.std() * np.sqrt(252)
        
        # Sortino Ratio (downside deviation)
        downside_returns = returns[returns < 0]
        downside_deviation = downside_returns.std() * np.sqrt(252)
        sortino_ratio = (annualized_return - risk_free_rate) / downside_deviation if downside_deviation > 0 else 0
        
        # Calmar Ratio (return/max drawdown)
        portfolio_values = (1 + returns).cumprod()
        drawdown_analysis = self.calculate_drawdown_analysis(portfolio_values)
        calmar_ratio = annualized_return / abs(drawdown_analysis.max_drawdown) if drawdown_analysis.max_drawdown < 0 else 0
        
        metrics = {
            'total_return': total_return,
            'annualized_return': annualized_return,
            'annualized_volatility': annualized_volatility,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'calmar_ratio': calmar_ratio,
            'max_drawdown': drawdown_analysis.max_drawdown,
            'max_drawdown_duration': drawdown_analysis.max_drawdown_duration
        }
        
        # Add benchmark-relative metrics if provided
        if benchmark_returns is not None:
            # Information Ratio
            active_returns = returns - benchmark_returns
            tracking_error = active_returns.std() * np.sqrt(252)
            information_ratio = active_returns.mean() / active_returns.std() * np.sqrt(252) if active_returns.std() > 0 else 0
            
            # Beta and Alpha
            covariance = np.cov(returns, benchmark_returns)[0, 1]
            benchmark_variance = benchmark_returns.var()
            beta = covariance / benchmark_variance if benchmark_variance > 0 else 0
            
            benchmark_annualized = (1 + benchmark_returns.mean()) ** 252 - 1
            alpha = annualized_return - (risk_free_rate + beta * (benchmark_annualized - risk_free_rate))
            
            metrics.update({
                'information_ratio': information_ratio,
                'tracking_error': tracking_error,
                'beta': beta,
                'alpha': alpha
            })
        
        return metrics
    
    def calculate_portfolio_var_contribution(self, returns_data: pd.DataFrame,
                                           weights: np.ndarray,
                                           confidence_level: float = 0.95) -> Dict[str, float]:
        """
        Calculate each asset's contribution to portfolio VaR
        """
        from .var_models import VaRCalculator
        
        var_calc = VaRCalculator()
        
        # Calculate portfolio returns
        portfolio_returns = (returns_data * weights).sum(axis=1)
        
        # Calculate portfolio VaR
        portfolio_var = var_calc.calculate_historical_var(
            portfolio_returns, confidence_level
        ).var
        
        # Calculate marginal VaR for each asset
        var_contributions = {}
        epsilon = 0.001  # Small perturbation
        
        for i, asset in enumerate(returns_data.columns):
            # Perturb weight slightly
            perturbed_weights = weights.copy()
            perturbed_weights[i] += epsilon
            perturbed_weights = perturbed_weights / perturbed_weights.sum()  # Renormalize
            
            # Calculate new portfolio VaR
            perturbed_returns = (returns_data * perturbed_weights).sum(axis=1)
            perturbed_var = var_calc.calculate_historical_var(
                perturbed_returns, confidence_level
            ).var
            
            # Marginal VaR
            marginal_var = (perturbed_var - portfolio_var) / epsilon
            
            # Component VaR
            component_var = marginal_var * weights[i]
            var_contributions[asset] = component_var
        
        return var_contributions


class KellyCriterion:
    """Kelly Criterion implementation with safety margins"""
    
    def __init__(self, safety_margin: float = 0.25):
        """
        Initialize Kelly Criterion calculator
        
        Args:
            safety_margin: Fraction to reduce Kelly bet size (0.25 = 25% reduction)
        """
        self.safety_margin = safety_margin
    
    def calculate_kelly_fraction(self, win_probability: float,
                               win_loss_ratio: float) -> float:
        """
        Calculate optimal Kelly fraction
        
        Args:
            win_probability: Probability of winning trade (0-1)
            win_loss_ratio: Average win / Average loss ratio
            
        Returns:
            Optimal fraction of capital to risk
        """
        if win_probability <= 0 or win_probability >= 1:
            raise ValueError("Win probability must be between 0 and 1")
        
        if win_loss_ratio <= 0:
            raise ValueError("Win/loss ratio must be positive")
        
        # Kelly formula: f = (bp - q) / b
        # where b = win_loss_ratio, p = win_probability, q = 1 - win_probability
        kelly_fraction = (win_loss_ratio * win_probability - (1 - win_probability)) / win_loss_ratio
        
        # Apply safety margin
        safe_kelly = kelly_fraction * (1 - self.safety_margin)
        
        # Ensure non-negative and reasonable bounds
        return max(0, min(safe_kelly, 0.25))  # Cap at 25% of capital
    
    def calculate_from_returns(self, returns: pd.Series) -> Dict[str, float]:
        """
        Calculate Kelly fraction from historical returns
        """
        winning_trades = returns[returns > 0]
        losing_trades = returns[returns < 0]
        
        if len(winning_trades) == 0 or len(losing_trades) == 0:
            return {'kelly_fraction': 0, 'win_probability': 0, 'win_loss_ratio': 0}
        
        win_probability = len(winning_trades) / len(returns)
        avg_win = winning_trades.mean()
        avg_loss = abs(losing_trades.mean())
        win_loss_ratio = avg_win / avg_loss if avg_loss > 0 else 0
        
        kelly_fraction = self.calculate_kelly_fraction(win_probability, win_loss_ratio)
        
        return {
            'kelly_fraction': kelly_fraction,
            'win_probability': win_probability,
            'win_loss_ratio': win_loss_ratio,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'total_trades': len(returns)
        }


class RiskParityOptimizer:
    """Risk Parity portfolio construction"""
    
    def __init__(self, target_volatility: float = 0.15):
        self.target_volatility = target_volatility
    
    def calculate_risk_parity_weights(self, returns_data: pd.DataFrame,
                                    method: str = 'equal_risk_contribution') -> np.ndarray:
        """
        Calculate risk parity portfolio weights
        
        Args:
            returns_data: DataFrame of asset returns
            method: 'equal_risk_contribution' or 'inverse_volatility'
        """
        if method == 'inverse_volatility':
            return self._inverse_volatility_weights(returns_data)
        elif method == 'equal_risk_contribution':
            return self._equal_risk_contribution_weights(returns_data)
        else:
            raise ValueError(f"Unknown method: {method}")
    
    def _inverse_volatility_weights(self, returns_data: pd.DataFrame) -> np.ndarray:
        """Simple inverse volatility weighting"""
        volatilities = returns_data.std()
        inv_vol = 1 / volatilities
        weights = inv_vol / inv_vol.sum()
        return weights.values
    
    def _equal_risk_contribution_weights(self, returns_data: pd.DataFrame) -> np.ndarray:
        """Equal Risk Contribution optimization"""
        from scipy.optimize import minimize
        
        # Calculate covariance matrix
        cov_matrix = returns_data.cov().values
        n_assets = len(returns_data.columns)
        
        # Initial guess: equal weights
        x0 = np.ones(n_assets) / n_assets
        
        # Constraints: weights sum to 1, all positive
        constraints = [
            {'type': 'eq', 'fun': lambda x: np.sum(x) - 1},
        ]
        bounds = [(0.01, 0.5) for _ in range(n_assets)]  # Min 1%, max 50%
        
        # Objective: minimize sum of squared risk contribution differences
        def objective(weights):
            portfolio_vol = np.sqrt(np.dot(weights, np.dot(cov_matrix, weights)))
            marginal_contrib = np.dot(cov_matrix, weights) / portfolio_vol
            contrib = weights * marginal_contrib
            target_contrib = portfolio_vol / n_assets
            return np.sum((contrib - target_contrib) ** 2)
        
        # Optimize
        result = minimize(
            objective, x0, method='SLSQP',
            bounds=bounds, constraints=constraints,
            options={'maxiter': 1000}
        )
        
        if result.success:
            return result.x
        else:
            logger.warning("Risk parity optimization failed, using inverse volatility")
            return self._inverse_volatility_weights(returns_data)