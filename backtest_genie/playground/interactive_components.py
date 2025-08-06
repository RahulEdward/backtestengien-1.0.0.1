# backtest_genie/playground/interactive_components.py

import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Any

class InteractiveComponents:
    """Interactive components for playground demos"""
    
    @staticmethod
    def create_risk_dashboard_data(portfolio_data: Dict) -> Dict[str, Any]:
        """Create data for risk management dashboard"""
        
        # VaR calculation demo
        returns = np.random.normal(0.001, 0.02, 252)  # Mock returns
        var_95 = np.percentile(returns, 5) * -100  # Convert to positive percentage
        var_99 = np.percentile(returns, 1) * -100
        
        # Stress test scenarios
        stress_scenarios = {
            '2008_crisis': {'var': var_95 * 2.5, 'description': '2008 Financial Crisis'},
            'covid_crash': {'var': var_95 * 2.0, 'description': 'COVID-19 Market Crash'},
            'normal_market': {'var': var_95, 'description': 'Normal Market Conditions'}
        }
        
        # Correlation matrix (mock)
        symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'ICICIBANK']
        correlation_data = []
        for i, sym1 in enumerate(symbols):
            row = []
            for j, sym2 in enumerate(symbols):
                if i == j:
                    corr = 1.0
                else:
                    corr = np.random.uniform(0.2, 0.8)
                row.append(round(corr, 2))
            correlation_data.append(row)
        
        return {
            'var_metrics': {
                'var_95': round(var_95, 2),
                'var_99': round(var_99, 2),
                'cvar_95': round(var_95 * 1.3, 2)
            },
            'stress_scenarios': stress_scenarios,
            'correlation_matrix': {
                'symbols': symbols,
                'data': correlation_data
            },
            'drawdown_data': InteractiveComponents._generate_drawdown_data(),
            'risk_limits': {
                'max_position_size': 20,
                'max_portfolio_var': 5.0,
                'max_drawdown': 15.0
            }
        }
    
    @staticmethod
    def create_trading_interface_data() -> Dict[str, Any]:
        """Create data for trading interface demo"""
        
        symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'ICICIBANK']
        quotes = {}
        
        base_prices = {'RELIANCE': 2500, 'TCS': 3200, 'HDFCBANK': 1600, 
                      'INFY': 1400, 'ICICIBANK': 900}
        
        for symbol in symbols:
            base_price = base_prices[symbol]
            last_price = base_price * np.random.uniform(0.98, 1.02)
            
            quotes[symbol] = {
                'last_price': round(last_price, 2),
                'bid_price': round(last_price * 0.999, 2),
                'ask_price': round(last_price * 1.001, 2),
                'change': round(np.random.uniform(-50, 50), 2),
                'change_pct': round(np.random.uniform(-2, 2), 2),
                'volume': np.random.randint(100000, 1000000)
            }
        
        return {
            'quotes': quotes,
            'order_types': ['MARKET', 'LIMIT', 'STOP_LOSS'],
            'product_types': ['CNC', 'MIS', 'NRML'],
            'exchanges': ['NSE', 'BSE'],
            'quick_quantities': [1, 5, 10, 25, 50, 100]
        }
    
    @staticmethod
    def create_ml_demo_data() -> Dict[str, Any]:
        """Create data for ML demonstration"""
        
        # Generate sample prediction data
        dates = pd.date_range(start=datetime.now() - timedelta(days=30), 
                             periods=30, freq='D')
        
        actual_prices = []
        predicted_prices = []
        confidence_scores = []
        
        base_price = 2500
        for i in range(30):
            # Simulate actual price movement
            actual_price = base_price * (1 + np.random.normal(0, 0.02))
            actual_prices.append(actual_price)
            
            # Simulate ML prediction (with some accuracy)
            prediction_error = np.random.normal(0, 0.01)
            predicted_price = actual_price * (1 + prediction_error)
            predicted_prices.append(predicted_price)
            
            # Confidence score
            confidence = np.random.uniform(0.7, 0.95)
            confidence_scores.append(confidence)
            
            base_price = actual_price
        
        # Model performance metrics
        mse = np.mean([(a - p)**2 for a, p in zip(actual_prices, predicted_prices)])
        mae = np.mean([abs(a - p) for a, p in zip(actual_prices, predicted_prices)])
        directional_accuracy = np.mean([
            (a > actual_prices[i-1]) == (p > predicted_prices[i-1]) 
            for i, (a, p) in enumerate(zip(actual_prices[1:], predicted_prices[1:]), 1)
        ])
        
        return {
            'prediction_data': {
                'dates': [d.strftime('%Y-%m-%d') for d in dates],
                'actual_prices': [round(p, 2) for p in actual_prices],
                'predicted_prices': [round(p, 2) for p in predicted_prices],
                'confidence_scores': [round(c, 3) for c in confidence_scores]
            },
            'model_performance': {
                'mse': round(mse, 2),
                'mae': round(mae, 2),
                'directional_accuracy': round(directional_accuracy * 100, 1),
                'sharpe_ratio': round(np.random.uniform(1.2, 1.8), 2)
            },
            'available_models': [
                {'name': 'LSTM', 'accuracy': 85.2, 'status': 'trained'},
                {'name': 'GRU', 'accuracy': 83.7, 'status': 'trained'},
                {'name': 'Transformer', 'accuracy': 87.1, 'status': 'training'},
                {'name': 'Ensemble', 'accuracy': 89.3, 'status': 'trained'}
            ],
            'feature_importance': {
                'price_momentum': 0.25,
                'volume_profile': 0.18,
                'technical_indicators': 0.22,
                'market_sentiment': 0.15,
                'fundamental_data': 0.12,
                'macro_factors': 0.08
            }
        }
    
    @staticmethod
    def create_backtest_results() -> Dict[str, Any]:
        """Create sample backtest results"""
        
        # Generate performance curve
        dates = pd.date_range(start=datetime.now() - timedelta(days=252), 
                             periods=252, freq='D')
        
        portfolio_values = []
        benchmark_values = []
        
        portfolio_value = 1000000  # Start with 10L
        benchmark_value = 1000000
        
        for i in range(252):
            # Portfolio performance (slightly better than benchmark)
            portfolio_return = np.random.normal(0.0008, 0.018)  # 0.08% daily with 1.8% vol
            portfolio_value *= (1 + portfolio_return)
            portfolio_values.append(portfolio_value)
            
            # Benchmark performance
            benchmark_return = np.random.normal(0.0005, 0.015)  # 0.05% daily with 1.5% vol
            benchmark_value *= (1 + benchmark_return)
            benchmark_values.append(benchmark_value)
        
        # Calculate metrics
        portfolio_returns = pd.Series(portfolio_values).pct_change().dropna()
        benchmark_returns = pd.Series(benchmark_values).pct_change().dropna()
        
        total_return = (portfolio_values[-1] - portfolio_values[0]) / portfolio_values[0]
        benchmark_total_return = (benchmark_values[-1] - benchmark_values[0]) / benchmark_values[0]
        
        sharpe_ratio = portfolio_returns.mean() / portfolio_returns.std() * np.sqrt(252)
        max_drawdown = ((pd.Series(portfolio_values) / pd.Series(portfolio_values).expanding().max()) - 1).min()
        
        return {
            'performance_data': {
                'dates': [d.strftime('%Y-%m-%d') for d in dates],
                'portfolio_values': [round(v, 2) for v in portfolio_values],
                'benchmark_values': [round(v, 2) for v in benchmark_values]
            },
            'metrics': {
                'total_return': round(total_return * 100, 2),
                'benchmark_return': round(benchmark_total_return * 100, 2),
                'excess_return': round((total_return - benchmark_total_return) * 100, 2),
                'sharpe_ratio': round(sharpe_ratio, 2),
                'max_drawdown': round(max_drawdown * 100, 2),
                'win_rate': round(len(portfolio_returns[portfolio_returns > 0]) / len(portfolio_returns) * 100, 1),
                'total_trades': np.random.randint(150, 300),
                'avg_trade_duration': np.random.randint(3, 8)
            },
            'trade_analysis': {
                'best_trade': round(portfolio_returns.max() * 100, 2),
                'worst_trade': round(portfolio_returns.min() * 100, 2),
                'avg_win': round(portfolio_returns[portfolio_returns > 0].mean() * 100, 2),
                'avg_loss': round(portfolio_returns[portfolio_returns < 0].mean() * 100, 2)
            }
        }
    
    @staticmethod
    def _generate_drawdown_data() -> Dict[str, Any]:
        """Generate drawdown analysis data"""
        
        # Simulate portfolio value over time
        dates = pd.date_range(start=datetime.now() - timedelta(days=252), 
                             periods=252, freq='D')
        
        portfolio_values = []
        value = 1000000
        
        for i in range(252):
            daily_return = np.random.normal(0.0005, 0.02)
            value *= (1 + daily_return)
            portfolio_values.append(value)
        
        # Calculate drawdown
        portfolio_series = pd.Series(portfolio_values)
        running_max = portfolio_series.expanding().max()
        drawdown = (portfolio_series - running_max) / running_max * 100
        
        return {
            'dates': [d.strftime('%Y-%m-%d') for d in dates],
            'portfolio_values': [round(v, 2) for v in portfolio_values],
            'drawdown_pct': [round(d, 2) for d in drawdown.tolist()],
            'max_drawdown': round(drawdown.min(), 2),
            'current_drawdown': round(drawdown.iloc[-1], 2)
        }