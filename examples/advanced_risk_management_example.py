#!/usr/bin/env python3
"""
Advanced Risk Management and Data Integration Example

This example demonstrates the comprehensive risk management and professional
data management features of backtest_genie, including:

1. Advanced Risk Management:
   - Value at Risk (VaR) - Historical, Parametric, Monte Carlo
   - Conditional VaR (CVaR/Expected Shortfall)
   - Stress testing scenarios
   - Portfolio heat maps with correlation matrices
   - Maximum drawdown duration analysis
   - Risk-adjusted position sizing algorithms
   - Kelly Criterion implementation
   - Risk parity portfolio construction

2. Professional Data Management:
   - Multiple data source integration with conflict resolution
   - Corporate actions database with automatic adjustments
   - Fundamental data integration
   - News sentiment analysis
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime, timedelta
import asyncio
import warnings
warnings.filterwarnings('ignore')

# Import backtest_genie modules
from backtest_genie.risk.var_models import VaRCalculator, StressTesting, VaRMethod
from backtest_genie.risk.portfolio_analytics import (
    PortfolioAnalytics, KellyCriterion, RiskParityOptimizer, DrawdownAnalysis
)
from backtest_genie.risk.manager import RiskManager, RiskLimits
from backtest_genie.data.multi_source_manager import (
    MultiSourceDataManager, DataSourceConfig, DataSource, ConflictResolutionStrategy
)
from backtest_genie.data.corporate_actions_db import (
    CorporateActionsDatabase, CorporateAction, CorporateActionType
)
from backtest_genie.data.fundamental_data import (
    FundamentalDataManager, AlphaVantageProvider, FundamentalMetric
)
from backtest_genie.data.sentiment_analysis import (
    SentimentDataManager, NewsDataProvider, TwitterDataProvider, SentimentSource
)


def generate_sample_data(symbols: list, days: int = 252) -> pd.DataFrame:
    """Generate sample return data for demonstration"""
    np.random.seed(42)
    
    # Create correlated returns to demonstrate risk clustering
    base_returns = np.random.normal(0.001, 0.02, days)  # Market factor
    
    returns_data = {}
    correlations = {
        'AAPL': 0.7, 'MSFT': 0.6, 'GOOGL': 0.65,  # Tech cluster
        'JPM': 0.3, 'BAC': 0.4, 'WFC': 0.35,      # Financial cluster
        'XOM': 0.2, 'CVX': 0.25,                   # Energy cluster
        'JNJ': 0.1, 'PFE': 0.15                    # Healthcare cluster
    }
    
    for symbol in symbols:
        # Create returns with varying correlation to market
        correlation = correlations.get(symbol, 0.3)
        idiosyncratic = np.random.normal(0, 0.015, days)
        
        returns = correlation * base_returns + np.sqrt(1 - correlation**2) * idiosyncratic
        
        # Add some volatility clustering
        for i in range(1, len(returns)):
            if abs(returns[i-1]) > 0.03:  # High volatility day
                returns[i] *= 1.5
        
        returns_data[symbol] = returns
    
    # Create date index
    dates = pd.date_range(start='2023-01-01', periods=days, freq='D')
    
    return pd.DataFrame(returns_data, index=dates)


async def demonstrate_advanced_risk_management():
    """Demonstrate advanced risk management features"""
    
    print("=" * 80)
    print("ADVANCED RISK MANAGEMENT DEMONSTRATION")
    print("=" * 80)
    
    # Generate sample portfolio data
    symbols = ['AAPL', 'MSFT', 'GOOGL', 'JPM', 'BAC', 'WFC', 'XOM', 'CVX', 'JNJ', 'PFE']
    returns_data = generate_sample_data(symbols, days=252)
    
    print(f"\nGenerated sample data for {len(symbols)} assets over {len(returns_data)} days")
    print(f"Date range: {returns_data.index[0].date()} to {returns_data.index[-1].date()}")
    
    # Initialize risk management components
    risk_manager = RiskManager()
    var_calculator = VaRCalculator()
    stress_tester = StressTesting()
    portfolio_analytics = PortfolioAnalytics()
    kelly_calculator = KellyCriterion()
    risk_parity_optimizer = RiskParityOptimizer()
    
    # Equal weight portfolio for demonstration
    equal_weights = np.ones(len(symbols)) / len(symbols)
    portfolio_returns = (returns_data * equal_weights).sum(axis=1)
    
    print(f"\nPortfolio Statistics:")
    print(f"  Annual Return: {portfolio_returns.mean() * 252:.2%}")
    print(f"  Annual Volatility: {portfolio_returns.std() * np.sqrt(252):.2%}")
    print(f"  Sharpe Ratio: {portfolio_returns.mean() / portfolio_returns.std() * np.sqrt(252):.2f}")
    
    # 1. VALUE AT RISK ANALYSIS
    print("\n" + "="*50)
    print("1. VALUE AT RISK ANALYSIS")
    print("="*50)
    
    confidence_levels = [0.95, 0.99, 0.999]
    
    for confidence_level in confidence_levels:
        print(f"\nVaR Analysis at {confidence_level:.1%} confidence level:")
        
        # Calculate VaR using all methods
        var_results = var_calculator.calculate_all_var_methods(
            portfolio_returns, confidence_level, horizon_days=1
        )
        
        for method_name, result in var_results.items():
            print(f"  {method_name:20}: VaR = {result.var:.2%}, CVaR = {result.cvar:.2%}")
    
    # 2. STRESS TESTING
    print("\n" + "="*50)
    print("2. STRESS TESTING SCENARIOS")
    print("="*50)
    
    stress_results = stress_tester.run_all_stress_tests(portfolio_returns)
    
    for scenario_name, result in stress_results.items():
        if 'var_result' in result:
            var_result = result['var_result']
            scenario_info = result['scenario']
            print(f"\n{scenario_info['name']}:")
            print(f"  Equity Shock: {scenario_info['equity_shock']:.1%}")
            print(f"  Duration: {scenario_info['duration_days']} days")
            print(f"  Stressed VaR: {var_result.var:.2%}")
            print(f"  Stressed CVaR: {var_result.cvar:.2%}")
    
    # 3. PORTFOLIO ANALYTICS
    print("\n" + "="*50)
    print("3. PORTFOLIO ANALYTICS")
    print("="*50)
    
    # Drawdown analysis
    portfolio_values = (1 + portfolio_returns).cumprod()
    drawdown_analysis = portfolio_analytics.calculate_drawdown_analysis(portfolio_values)
    
    print(f"\nDrawdown Analysis:")
    print(f"  Maximum Drawdown: {drawdown_analysis.max_drawdown:.2%}")
    print(f"  Max Drawdown Duration: {drawdown_analysis.max_drawdown_duration} days")
    print(f"  Current Drawdown: {drawdown_analysis.current_drawdown:.2%}")
    print(f"  Number of Drawdown Periods: {len(drawdown_analysis.drawdown_periods)}")
    
    # Correlation analysis
    correlation_matrix = portfolio_analytics.calculate_correlation_matrix(returns_data)
    risk_clusters = portfolio_analytics.identify_risk_clusters(correlation_matrix, threshold=0.6)
    
    print(f"\nCorrelation Analysis:")
    print(f"  Average Correlation: {correlation_matrix.values[np.triu_indices_from(correlation_matrix.values, k=1)].mean():.3f}")
    print(f"  Risk Clusters Identified: {len(risk_clusters)}")
    
    for cluster_name, assets in risk_clusters.items():
        print(f"    {cluster_name}: {', '.join(assets)}")
    
    # Risk-adjusted metrics
    risk_metrics = portfolio_analytics.calculate_risk_adjusted_metrics(portfolio_returns)
    
    print(f"\nRisk-Adjusted Metrics:")
    for metric, value in risk_metrics.items():
        if isinstance(value, float):
            if 'ratio' in metric.lower():
                print(f"  {metric.replace('_', ' ').title()}: {value:.3f}")
            elif 'return' in metric.lower() or 'volatility' in metric.lower():
                print(f"  {metric.replace('_', ' ').title()}: {value:.2%}")
            else:
                print(f"  {metric.replace('_', ' ').title()}: {value:.4f}")
    
    # 4. KELLY CRITERION ANALYSIS
    print("\n" + "="*50)
    print("4. KELLY CRITERION POSITION SIZING")
    print("="*50)
    
    print(f"\nKelly Criterion Analysis (Individual Assets):")
    kelly_results = {}
    
    for symbol in symbols[:5]:  # Show first 5 for brevity
        asset_returns = returns_data[symbol].dropna()
        kelly_result = kelly_calculator.calculate_from_returns(asset_returns)
        kelly_results[symbol] = kelly_result
        
        print(f"\n{symbol}:")
        print(f"  Kelly Fraction: {kelly_result['kelly_fraction']:.2%}")
        print(f"  Win Probability: {kelly_result['win_probability']:.2%}")
        print(f"  Win/Loss Ratio: {kelly_result['win_loss_ratio']:.2f}")
        print(f"  Total Trades: {kelly_result['total_trades']}")
    
    # 5. RISK PARITY OPTIMIZATION
    print("\n" + "="*50)
    print("5. RISK PARITY PORTFOLIO OPTIMIZATION")
    print("="*50)
    
    # Calculate risk parity weights
    rp_weights = risk_parity_optimizer.calculate_risk_parity_weights(returns_data)
    
    print(f"\nRisk Parity vs Equal Weight Comparison:")
    print(f"{'Asset':<8} {'Equal Weight':<12} {'Risk Parity':<12} {'Difference':<12}")
    print("-" * 50)
    
    for i, symbol in enumerate(symbols):
        eq_weight = equal_weights[i]
        rp_weight = rp_weights[i]
        diff = rp_weight - eq_weight
        print(f"{symbol:<8} {eq_weight:>10.1%} {rp_weight:>10.1%} {diff:>+10.1%}")
    
    # Compare performance
    rp_returns = (returns_data * rp_weights).sum(axis=1)
    eq_returns = (returns_data * equal_weights).sum(axis=1)
    
    rp_metrics = portfolio_analytics.calculate_risk_adjusted_metrics(rp_returns)
    eq_metrics = portfolio_analytics.calculate_risk_adjusted_metrics(eq_returns)
    
    print(f"\nPerformance Comparison:")
    print(f"{'Metric':<25} {'Equal Weight':<15} {'Risk Parity':<15} {'Improvement':<15}")
    print("-" * 70)
    
    key_metrics = ['annualized_return', 'annualized_volatility', 'sharpe_ratio', 'max_drawdown']
    for metric in key_metrics:
        eq_val = eq_metrics.get(metric, 0)
        rp_val = rp_metrics.get(metric, 0)
        improvement = rp_val - eq_val
        
        if 'return' in metric or 'volatility' in metric or 'drawdown' in metric:
            print(f"{metric.replace('_', ' ').title():<25} {eq_val:>13.2%} {rp_val:>13.2%} {improvement:>+13.2%}")
        else:
            print(f"{metric.replace('_', ' ').title():<25} {eq_val:>13.3f} {rp_val:>13.3f} {improvement:>+13.3f}")
    
    # 6. COMPREHENSIVE RISK REPORT
    print("\n" + "="*50)
    print("6. COMPREHENSIVE RISK REPORT")
    print("="*50)
    
    # Set custom risk limits
    risk_limits = RiskLimits(
        max_portfolio_volatility=0.20,  # 20% annual volatility limit
        max_drawdown=0.15,              # 15% maximum drawdown
        max_position_size=0.15          # 15% per position
    )
    
    risk_manager_custom = RiskManager(risk_limits)
    risk_report = risk_manager_custom.generate_risk_report(returns_data, equal_weights)
    
    print(f"\nPortfolio Summary:")
    summary = risk_report['portfolio_summary']
    for key, value in summary.items():
        if isinstance(value, float) and 'weight' in key:
            print(f"  {key.replace('_', ' ').title()}: {value:.1%}")
        else:
            print(f"  {key.replace('_', ' ').title()}: {value}")
    
    print(f"\nRisk Violations:")
    violations = risk_report['risk_violations']
    if violations:
        for violation in violations:
            print(f"  {violation['type'].upper()} ({violation['severity']})")
            if 'current' in violation and 'limit' in violation:
                current = violation['current']
                limit = violation['limit']
                if isinstance(current, float) and current < 1:
                    print(f"    Current: {current:.2%}, Limit: {limit:.2%}")
                else:
                    print(f"    Current: {current:.3f}, Limit: {limit:.3f}")
    else:
        print("  No risk limit violations detected")
    
    print(f"\nRisk Management Recommendations:")
    recommendations = risk_report['recommendations']
    if recommendations:
        for i, rec in enumerate(recommendations, 1):
            print(f"  {i}. {rec}")
    else:
        print("  No specific recommendations at this time")
    
    # 7. VISUALIZATION
    print("\n" + "="*50)
    print("7. RISK VISUALIZATION")
    print("="*50)
    
    # Create visualizations
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))
    fig.suptitle('Advanced Risk Management Dashboard', fontsize=16, fontweight='bold')
    
    # Portfolio correlation heatmap
    ax1 = axes[0, 0]
    mask = np.triu(np.ones_like(correlation_matrix, dtype=bool))
    sns.heatmap(correlation_matrix, mask=mask, annot=True, cmap='RdYlBu_r', 
                center=0, square=True, fmt='.2f', ax=ax1)
    ax1.set_title('Asset Correlation Matrix')
    
    # Drawdown chart
    ax2 = axes[0, 1]
    drawdown_series = drawdown_analysis.underwater_curve
    ax2.fill_between(drawdown_series.index, drawdown_series.values, 0, 
                     alpha=0.7, color='red', label='Drawdown')
    ax2.set_title('Portfolio Drawdown Over Time')
    ax2.set_ylabel('Drawdown %')
    ax2.legend()
    
    # VaR comparison
    ax3 = axes[1, 0]
    var_methods = ['historical', 'parametric_normal', 'monte_carlo']
    var_values = []
    
    for method in var_methods:
        if method in var_results:
            var_values.append(var_results[method].var * 100)
        else:
            var_values.append(0)
    
    bars = ax3.bar(var_methods, var_values, color=['skyblue', 'lightgreen', 'salmon'])
    ax3.set_title('VaR Comparison (95% Confidence)')
    ax3.set_ylabel('VaR (%)')
    ax3.tick_params(axis='x', rotation=45)
    
    # Add value labels on bars
    for bar, value in zip(bars, var_values):
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01,
                f'{value:.2f}%', ha='center', va='bottom')
    
    # Weight comparison
    ax4 = axes[1, 1]
    x = np.arange(len(symbols))
    width = 0.35
    
    bars1 = ax4.bar(x - width/2, equal_weights * 100, width, label='Equal Weight', alpha=0.7)
    bars2 = ax4.bar(x + width/2, rp_weights * 100, width, label='Risk Parity', alpha=0.7)
    
    ax4.set_title('Portfolio Weight Comparison')
    ax4.set_ylabel('Weight (%)')
    ax4.set_xticks(x)
    ax4.set_xticklabels(symbols, rotation=45)
    ax4.legend()
    
    plt.tight_layout()
    plt.savefig('advanced_risk_dashboard.png', dpi=300, bbox_inches='tight')
    print("\nRisk dashboard saved as 'advanced_risk_dashboard.png'")
    
    return risk_report


async def demonstrate_data_management():
    """Demonstrate professional data management features"""
    
    print("\n\n" + "=" * 80)
    print("PROFESSIONAL DATA MANAGEMENT DEMONSTRATION")
    print("=" * 80)
    
    # 1. MULTI-SOURCE DATA MANAGEMENT
    print("\n" + "="*50)
    print("1. MULTI-SOURCE DATA INTEGRATION")
    print("="*50)
    
    # Configure data sources
    data_sources = [
        DataSourceConfig(
            name="yahoo_finance",
            source_type=DataSource.YAHOO,
            priority=1,
            quality_score=0.8,
            enabled=True
        ),
        DataSourceConfig(
            name="alpha_vantage",
            source_type=DataSource.ALPHA_VANTAGE,
            api_key="demo",  # Would use real API key
            priority=2,
            quality_score=0.9,
            enabled=False  # Disabled for demo
        )
    ]
    
    data_manager = MultiSourceDataManager(data_sources)
    
    print(f"Configured {len(data_sources)} data sources:")
    for source in data_sources:
        status = "Enabled" if source.enabled else "Disabled"
        print(f"  {source.name}: {source.source_type.value} (Priority: {source.priority}, {status})")
    
    # 2. CORPORATE ACTIONS DATABASE
    print("\n" + "="*50)
    print("2. CORPORATE ACTIONS DATABASE")
    print("="*50)
    
    # Initialize corporate actions database
    corp_actions_db = CorporateActionsDatabase("demo_corporate_actions.db")
    
    # Add sample corporate actions
    sample_actions = [
        CorporateAction(
            symbol="AAPL",
            action_type=CorporateActionType.DIVIDEND,
            ex_date=datetime(2023, 8, 11),
            payment_date=datetime(2023, 8, 17),
            dividend_amount=0.24,
            description="Quarterly dividend payment"
        ),
        CorporateAction(
            symbol="AAPL",
            action_type=CorporateActionType.STOCK_SPLIT,
            ex_date=datetime(2020, 8, 31),
            split_ratio=(4, 1),  # 4-for-1 split
            description="4-for-1 stock split"
        ),
        CorporateAction(
            symbol="TSLA",
            action_type=CorporateActionType.STOCK_SPLIT,
            ex_date=datetime(2022, 8, 25),
            split_ratio=(3, 1),  # 3-for-1 split
            description="3-for-1 stock split"
        )
    ]
    
    print(f"Adding {len(sample_actions)} sample corporate actions...")
    for action in sample_actions:
        corp_actions_db.add_corporate_action(action)
    
    # Retrieve and display corporate actions
    aapl_actions = corp_actions_db.get_corporate_actions(
        symbol="AAPL",
        start_date=datetime(2020, 1, 1),
        end_date=datetime(2024, 1, 1)
    )
    
    print(f"\nCorporate Actions for AAPL:")
    for action in aapl_actions:
        print(f"  {action.ex_date.date()}: {action.action_type.value.title()}")
        if action.dividend_amount:
            print(f"    Dividend: ${action.dividend_amount}")
        if action.split_ratio:
            print(f"    Split Ratio: {action.split_ratio[0]}:{action.split_ratio[1]}")
    
    # Demonstrate price adjustment
    print(f"\nDemonstrating price adjustment for corporate actions...")
    
    # Create sample price data
    dates = pd.date_range('2020-08-01', '2020-09-30', freq='D')
    # Simulate pre-split prices around $120, post-split around $30
    pre_split_days = (datetime(2020, 8, 31) - dates[0]).days
    prices = []
    
    for i, date in enumerate(dates):
        if i < pre_split_days:
            # Pre-split price (around $120)
            price = 120 + np.random.normal(0, 2)
        else:
            # Post-split price (around $30, but we'll adjust it)
            price = 30 + np.random.normal(0, 0.5)
        prices.append(max(price, 1))  # Ensure positive prices
    
    price_data = pd.DataFrame({
        'Open': prices,
        'High': [p * 1.02 for p in prices],
        'Low': [p * 0.98 for p in prices],
        'Close': prices,
        'Volume': [1000000 + np.random.randint(-100000, 100000) for _ in prices]
    }, index=dates)
    
    print(f"Sample price data before adjustment:")
    print(f"  Pre-split average: ${price_data.loc[price_data.index < '2020-08-31', 'Close'].mean():.2f}")
    print(f"  Post-split average: ${price_data.loc[price_data.index >= '2020-08-31', 'Close'].mean():.2f}")
    
    # Apply corporate action adjustments
    adjusted_data = corp_actions_db.apply_price_adjustments(price_data, "AAPL")
    
    print(f"\nAfter corporate action adjustment:")
    print(f"  Pre-split average: ${adjusted_data.loc[adjusted_data.index < '2020-08-31', 'Close'].mean():.2f}")
    print(f"  Post-split average: ${adjusted_data.loc[adjusted_data.index >= '2020-08-31', 'Close'].mean():.2f}")
    
    # 3. FUNDAMENTAL DATA INTEGRATION
    print("\n" + "="*50)
    print("3. FUNDAMENTAL DATA INTEGRATION")
    print("="*50)
    
    # Initialize fundamental data manager
    fundamental_manager = FundamentalDataManager("demo_fundamental_data.db")
    
    # Add sample fundamental data (normally would come from API)
    sample_fundamental_data = {
        'AAPL': {
            FundamentalMetric.PE_RATIO.value: 28.5,
            FundamentalMetric.PB_RATIO.value: 45.2,
            FundamentalMetric.ROE.value: 0.175,
            FundamentalMetric.DEBT_TO_EQUITY.value: 1.73,
            FundamentalMetric.CURRENT_RATIO.value: 0.94,
            FundamentalMetric.GROSS_MARGIN.value: 0.44,
            FundamentalMetric.NET_MARGIN.value: 0.25
        },
        'MSFT': {
            FundamentalMetric.PE_RATIO.value: 32.1,
            FundamentalMetric.PB_RATIO.value: 12.8,
            FundamentalMetric.ROE.value: 0.42,
            FundamentalMetric.DEBT_TO_EQUITY.value: 0.35,
            FundamentalMetric.CURRENT_RATIO.value: 1.77,
            FundamentalMetric.GROSS_MARGIN.value: 0.69,
            FundamentalMetric.NET_MARGIN.value: 0.36
        }
    }
    
    print(f"Adding sample fundamental data...")
    
    from backtest_genie.data.fundamental_data import FundamentalData
    
    for symbol, metrics in sample_fundamental_data.items():
        for metric_name, value in metrics.items():
            fundamental_data = FundamentalData(
                symbol=symbol,
                metric=FundamentalMetric(metric_name),
                value=value,
                period="TTM",
                period_end_date=datetime.now(),
                report_date=datetime.now(),
                source="demo"
            )
            fundamental_manager._store_fundamental_data(fundamental_data)
    
    # Retrieve and display fundamental data
    print(f"\nFundamental Data Comparison:")
    print(f"{'Metric':<20} {'AAPL':<10} {'MSFT':<10}")
    print("-" * 40)
    
    for symbol in ['AAPL', 'MSFT']:
        df = fundamental_manager.get_fundamental_data(symbol)
        if not df.empty:
            latest_data = df.groupby('metric')['value'].last()
            
            if symbol == 'AAPL':
                # Print metric names for first symbol
                for metric in latest_data.index:
                    metric_display = metric.replace('_', ' ').title()
                    if metric in ['pe_ratio', 'pb_ratio']:
                        print(f"{metric_display:<20} {latest_data[metric]:>8.1f}x", end="")
                    elif 'ratio' in metric:
                        print(f"{metric_display:<20} {latest_data[metric]:>8.2f}", end="")
                    elif 'margin' in metric or 'roe' in metric:
                        print(f"{metric_display:<20} {latest_data[metric]:>8.1%}", end="")
                    else:
                        print(f"{metric_display:<20} {latest_data[metric]:>8.2f}", end="")
                    
                    # Add MSFT data
                    msft_df = fundamental_manager.get_fundamental_data('MSFT')
                    if not msft_df.empty:
                        msft_data = msft_df.groupby('metric')['value'].last()
                        if metric in msft_data.index:
                            if metric in ['pe_ratio', 'pb_ratio']:
                                print(f" {msft_data[metric]:>8.1f}x")
                            elif 'ratio' in metric:
                                print(f" {msft_data[metric]:>8.2f}")
                            elif 'margin' in metric or 'roe' in metric:
                                print(f" {msft_data[metric]:>8.1%}")
                            else:
                                print(f" {msft_data[metric]:>8.2f}")
                        else:
                            print(" N/A")
                    else:
                        print(" N/A")
                break
    
    # 4. SENTIMENT ANALYSIS
    print("\n" + "="*50)
    print("4. SENTIMENT ANALYSIS")
    print("="*50)
    
    # Initialize sentiment data manager
    sentiment_manager = SentimentDataManager("demo_sentiment_data.db")
    
    # Add sample sentiment data
    sample_sentiment_texts = {
        'AAPL': [
            ("Apple reports strong quarterly earnings, beating expectations", 0.7),
            ("iPhone sales decline in key markets, concerns about growth", -0.4),
            ("Apple's new AI features could drive next upgrade cycle", 0.6),
            ("Supply chain issues may impact production", -0.3),
            ("Strong services revenue growth continues", 0.5)
        ],
        'MSFT': [
            ("Microsoft Azure growth accelerates, cloud dominance continues", 0.8),
            ("Strong demand for AI and cloud services", 0.7),
            ("Microsoft beats earnings expectations across all segments", 0.6),
            ("Concerns about increased competition in cloud market", -0.2),
            ("Positive outlook for enterprise software demand", 0.4)
        ]
    }
    
    print(f"Adding sample sentiment data...")
    
    from backtest_genie.data.sentiment_analysis import SentimentData, SentimentPolarity
    
    for symbol, texts in sample_sentiment_texts.items():
        for i, (text, score) in enumerate(texts):
            # Classify polarity based on score
            if score >= 0.6:
                polarity = SentimentPolarity.VERY_POSITIVE
            elif score >= 0.2:
                polarity = SentimentPolarity.POSITIVE
            elif score <= -0.6:
                polarity = SentimentPolarity.VERY_NEGATIVE
            elif score <= -0.2:
                polarity = SentimentPolarity.NEGATIVE
            else:
                polarity = SentimentPolarity.NEUTRAL
            
            sentiment_data = SentimentData(
                symbol=symbol,
                source=SentimentSource.NEWS,
                timestamp=datetime.now() - timedelta(days=i),
                text=text,
                sentiment_score=score,
                polarity=polarity,
                confidence=0.8,
                volume=1
            )
            
            sentiment_manager._store_sentiment_data(sentiment_data)
    
    # Aggregate and display sentiment
    sentiment_manager._aggregate_daily_sentiment('AAPL')
    sentiment_manager._aggregate_daily_sentiment('MSFT')
    
    print(f"\nSentiment Analysis Summary:")
    
    for symbol in ['AAPL', 'MSFT']:
        summary = sentiment_manager.get_sentiment_summary(symbol, days=7)
        if 'error' not in summary:
            print(f"\n{symbol}:")
            print(f"  Average Sentiment: {summary['avg_sentiment']:+.3f}")
            print(f"  Weighted Sentiment: {summary['weighted_sentiment']:+.3f}")
            print(f"  Total Volume: {summary['total_volume']}")
            print(f"  Sentiment Distribution:")
            dist = summary['sentiment_distribution']
            print(f"    Positive: {dist['positive_pct']:.1f}%")
            print(f"    Neutral:  {dist['neutral_pct']:.1f}%")
            print(f"    Negative: {dist['negative_pct']:.1f}%")
            print(f"  Trend: {summary['trend_direction'].title()}")
    
    # Clean up demo databases
    corp_actions_db.close()
    fundamental_manager.close()
    sentiment_manager.close()
    
    # Remove demo database files
    import os
    for db_file in ["demo_corporate_actions.db", "demo_fundamental_data.db", "demo_sentiment_data.db"]:
        if os.path.exists(db_file):
            os.remove(db_file)
    
    print(f"\nDemo databases cleaned up.")


async def main():
    """Main demonstration function"""
    
    print("BACKTEST GENIE - ADVANCED FEATURES DEMONSTRATION")
    print("=" * 80)
    print("This example demonstrates the advanced risk management and")
    print("professional data management capabilities of backtest_genie.")
    print("=" * 80)
    
    try:
        # Run risk management demonstration
        risk_report = await demonstrate_advanced_risk_management()
        
        # Run data management demonstration
        await demonstrate_data_management()
        
        print("\n" + "=" * 80)
        print("DEMONSTRATION COMPLETED SUCCESSFULLY")
        print("=" * 80)
        print("\nKey Features Demonstrated:")
        print("✓ Value at Risk (VaR) - Historical, Parametric, Monte Carlo")
        print("✓ Conditional VaR (CVaR/Expected Shortfall)")
        print("✓ Stress testing scenarios")
        print("✓ Portfolio correlation analysis and risk clustering")
        print("✓ Maximum drawdown duration analysis")
        print("✓ Kelly Criterion position sizing")
        print("✓ Risk parity portfolio construction")
        print("✓ Multi-source data integration with conflict resolution")
        print("✓ Corporate actions database with automatic adjustments")
        print("✓ Fundamental data integration")
        print("✓ News sentiment analysis")
        print("\nFiles Generated:")
        print("• advanced_risk_dashboard.png - Risk management visualization")
        print("\nNext Steps:")
        print("• Integrate with real data sources (API keys required)")
        print("• Customize risk limits and parameters")
        print("• Implement automated risk monitoring")
        print("• Add more sophisticated sentiment analysis models")
        
    except Exception as e:
        print(f"\nError during demonstration: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Run the demonstration
    asyncio.run(main())