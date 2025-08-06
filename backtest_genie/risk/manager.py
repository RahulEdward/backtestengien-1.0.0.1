# backtest_genie/risk/manager.py

from typing import Dict, List, Optional, Tuple, Any
import pandas as pd
import numpy as np
from dataclasses import dataclass
from enum import Enum
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"


@dataclass
class RiskLimits:
    """Risk management limits and parameters"""
    # Position limits
    max_position_size: float = 0.1  # 10% of portfolio per position
    max_portfolio_exposure: float = 1.0  # 100% total exposure
    max_sector_exposure: float = 0.3  # 30% per sector
    max_correlation_exposure: float = 0.5  # 50% in correlated assets
    
    # Drawdown limits
    max_daily_loss: float = 0.05  # 5% daily loss limit
    max_drawdown: float = 0.2  # 20% maximum drawdown
    
    # Volatility limits
    max_portfolio_volatility: float = 0.25  # 25% annualized volatility
    volatility_lookback: int = 252  # Days for volatility calculation
    
    # Leverage limits
    max_leverage: float = 1.0  # No leverage by default
    margin_requirement: float = 0.5  # 50% margin requirement
    
    # Stop loss settings
    default_stop_loss: float = 0.05  # 5% stop loss
    trailing_stop: bool = False
    trailing_stop_distance: float = 0.03  # 3% trailing distance
    
    # Time-based limits
    max_holding_period: int = 252  # Maximum days to hold position
    cooling_off_period: int = 5  # Days before re-entering same position


class RiskManager:
    """Advanced risk management system with VaR and portfolio analytics"""
    
    def __init__(self, limits: RiskLimits = None):
        self.limits = limits or RiskLimits()
        self.risk_metrics = {}
        self.alerts = []
        self.position_history = {}
        self.drawdown_history = []
        
        # Initialize advanced risk components
        from .var_models import VaRCalculator, StressTesting
        from .portfolio_analytics import PortfolioAnalytics, KellyCriterion, RiskParityOptimizer
        
        self.var_calculator = VaRCalculator()
        self.stress_tester = StressTesting()
        self.portfolio_analytics = PortfolioAnalytics()
        self.kelly_calculator = KellyCriterion()
        self.risk_parity_optimizer = RiskParityOptimizer()
        
    def calculate_portfolio_var(self, portfolio_returns: pd.Series,
                              confidence_levels: List[float] = None,
                              horizon_days: int = 1) -> Dict[str, Any]:
        """Calculate comprehensive VaR analysis for portfolio"""
        
        if confidence_levels is None:
            confidence_levels = [0.95, 0.99, 0.999]
        
        var_results = {}
        
        for confidence_level in confidence_levels:
            # Calculate VaR using all methods
            all_methods = self.var_calculator.calculate_all_var_methods(
                portfolio_returns, confidence_level, horizon_days
            )
            var_results[f'confidence_{int(confidence_level*100)}'] = all_methods
        
        # Run stress tests
        stress_results = self.stress_tester.run_all_stress_tests(
            portfolio_returns, confidence_level=0.95
        )
        
        return {
            'var_analysis': var_results,
            'stress_tests': stress_results,
            'portfolio_stats': {
                'mean_return': portfolio_returns.mean(),
                'volatility': portfolio_returns.std(),
                'skewness': portfolio_returns.skew(),
                'kurtosis': portfolio_returns.kurtosis()
            }
        }
    
    def analyze_portfolio_risk(self, returns_data: pd.DataFrame,
                             weights: np.ndarray = None) -> Dict[str, Any]:
        """Comprehensive portfolio risk analysis"""
        
        if weights is None:
            weights = np.ones(len(returns_data.columns)) / len(returns_data.columns)
        
        # Calculate portfolio returns
        portfolio_returns = (returns_data * weights).sum(axis=1)
        portfolio_values = (1 + portfolio_returns).cumprod()
        
        # Drawdown analysis
        drawdown_analysis = self.portfolio_analytics.calculate_drawdown_analysis(portfolio_values)
        
        # Correlation analysis
        correlation_matrix = self.portfolio_analytics.calculate_correlation_matrix(returns_data)
        risk_clusters = self.portfolio_analytics.identify_risk_clusters(correlation_matrix)
        
        # Risk-adjusted metrics
        risk_metrics = self.portfolio_analytics.calculate_risk_adjusted_metrics(portfolio_returns)
        
        # VaR contribution analysis
        var_contributions = self.portfolio_analytics.calculate_portfolio_var_contribution(
            returns_data, weights
        )
        
        # Kelly Criterion analysis
        kelly_results = {}
        for symbol in returns_data.columns:
            asset_returns = returns_data[symbol].dropna()
            kelly_results[symbol] = self.kelly_calculator.calculate_from_returns(asset_returns)
        
        return {
            'drawdown_analysis': drawdown_analysis.to_dict(),
            'correlation_matrix': correlation_matrix.to_dict(),
            'risk_clusters': risk_clusters,
            'risk_metrics': risk_metrics,
            'var_contributions': var_contributions,
            'kelly_analysis': kelly_results,
            'portfolio_composition': {
                'weights': dict(zip(returns_data.columns, weights)),
                'concentration_risk': max(weights),
                'diversification_ratio': len([w for w in weights if w > 0.01])
            }
        }
    
    def optimize_risk_parity_portfolio(self, returns_data: pd.DataFrame) -> Dict[str, Any]:
        """Optimize portfolio using risk parity approach"""
        
        # Calculate risk parity weights
        rp_weights = self.risk_parity_optimizer.calculate_risk_parity_weights(returns_data)
        
        # Compare with equal weight portfolio
        equal_weights = np.ones(len(returns_data.columns)) / len(returns_data.columns)
        
        # Calculate performance metrics for both
        rp_returns = (returns_data * rp_weights).sum(axis=1)
        eq_returns = (returns_data * equal_weights).sum(axis=1)
        
        rp_metrics = self.portfolio_analytics.calculate_risk_adjusted_metrics(rp_returns)
        eq_metrics = self.portfolio_analytics.calculate_risk_adjusted_metrics(eq_returns)
        
        return {
            'risk_parity_weights': dict(zip(returns_data.columns, rp_weights)),
            'equal_weights': dict(zip(returns_data.columns, equal_weights)),
            'risk_parity_metrics': rp_metrics,
            'equal_weight_metrics': eq_metrics,
            'improvement': {
                'sharpe_ratio': rp_metrics['sharpe_ratio'] - eq_metrics['sharpe_ratio'],
                'max_drawdown': rp_metrics['max_drawdown'] - eq_metrics['max_drawdown'],
                'volatility': rp_metrics['annualized_volatility'] - eq_metrics['annualized_volatility']
            }
        }
    
    def generate_risk_report(self, returns_data: pd.DataFrame,
                           weights: np.ndarray = None) -> Dict[str, Any]:
        """Generate comprehensive risk management report"""
        
        if weights is None:
            weights = np.ones(len(returns_data.columns)) / len(returns_data.columns)
        
        portfolio_returns = (returns_data * weights).sum(axis=1)
        
        # Get all risk analyses
        var_analysis = self.calculate_portfolio_var(portfolio_returns)
        portfolio_analysis = self.analyze_portfolio_risk(returns_data, weights)
        risk_parity_analysis = self.optimize_risk_parity_portfolio(returns_data)
        
        # Risk limit checks
        risk_violations = self._check_risk_limits(portfolio_analysis['risk_metrics'])
        
        # Generate recommendations
        recommendations = self._generate_risk_recommendations(
            portfolio_analysis, var_analysis, risk_violations
        )
        
        return {
            'timestamp': datetime.now().isoformat(),
            'portfolio_summary': {
                'num_assets': len(returns_data.columns),
                'portfolio_value': 1.0,  # Normalized
                'max_position_weight': max(weights),
                'effective_positions': len([w for w in weights if w > 0.01])
            },
            'var_analysis': var_analysis,
            'portfolio_analysis': portfolio_analysis,
            'risk_parity_analysis': risk_parity_analysis,
            'risk_violations': risk_violations,
            'recommendations': recommendations
        }
    
    def _check_risk_limits(self, risk_metrics: Dict[str, float]) -> List[Dict[str, Any]]:
        """Check portfolio against risk limits"""
        violations = []
        
        # Check volatility limit
        if risk_metrics.get('annualized_volatility', 0) > self.limits.max_portfolio_volatility:
            violations.append({
                'type': 'volatility_breach',
                'current': risk_metrics['annualized_volatility'],
                'limit': self.limits.max_portfolio_volatility,
                'severity': 'high'
            })
        
        # Check drawdown limit
        if abs(risk_metrics.get('max_drawdown', 0)) > self.limits.max_drawdown:
            violations.append({
                'type': 'drawdown_breach',
                'current': abs(risk_metrics['max_drawdown']),
                'limit': self.limits.max_drawdown,
                'severity': 'critical'
            })
        
        # Check Sharpe ratio (warning if too low)
        if risk_metrics.get('sharpe_ratio', 0) < 0.5:
            violations.append({
                'type': 'low_risk_adjusted_return',
                'current': risk_metrics['sharpe_ratio'],
                'threshold': 0.5,
                'severity': 'medium'
            })
        
        return violations
    
    def _generate_risk_recommendations(self, portfolio_analysis: Dict,
                                     var_analysis: Dict,
                                     violations: List[Dict]) -> List[str]:
        """Generate risk management recommendations"""
        recommendations = []
        
        # High concentration risk
        max_weight = portfolio_analysis['portfolio_composition']['max_position_weight']
        if max_weight > 0.2:
            recommendations.append(
                f"Consider reducing concentration risk - largest position is {max_weight:.1%}"
            )
        
        # High correlation risk
        risk_clusters = portfolio_analysis['risk_clusters']
        if risk_clusters:
            recommendations.append(
                f"Identified {len(risk_clusters)} highly correlated asset clusters - consider diversification"
            )
        
        # VaR recommendations
        var_95 = var_analysis['var_analysis'].get('confidence_95', {})
        if var_95:
            historical_var = var_95.get('historical', {})
            if historical_var and historical_var.var > 0.05:  # 5% daily VaR
                recommendations.append(
                    f"High VaR detected ({historical_var.var:.2%}) - consider position sizing reduction"
                )
        
        # Stress test recommendations
        stress_results = var_analysis.get('stress_tests', {})
        for scenario, result in stress_results.items():
            if 'var_result' in result and result['var_result'].var > 0.15:  # 15% stress VaR
                recommendations.append(
                    f"Portfolio vulnerable to {scenario} scenario - consider hedging"
                )
        
        # Risk violations
        for violation in violations:
            if violation['severity'] == 'critical':
                recommendations.append(
                    f"CRITICAL: {violation['type']} - immediate action required"
                )
            elif violation['severity'] == 'high':
                recommendations.append(
                    f"HIGH RISK: {violation['type']} - review position sizing"
                )
        
        return recommendations
    
    def check_position_risk(self, symbol: str, quantity: float, price: float, 
                          portfolio_value: float) -> Dict[str, Any]: