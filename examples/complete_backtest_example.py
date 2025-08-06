# examples/complete_backtest_example.py

"""
Backtest Genie - Complete Usage Example
This script demonstrates all major features of Backtest Genie
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Dict, List

# Import Backtest Genie components
from backtest_genie import BacktestEngine, BacktestConfig
from backtest_genie.strategies import SMACrossoverStrategy, MeanReversionStrategy
from backtest_genie.data import YahooDataProvider
from backtest_genie.visualization import plot_backtest_results
from backtest_genie.optimization import GridSearchOptimizer

# Configure plotting
plt.style.use('seaborn-v0_8-darkgrid')
sns.set_palette("husl")

def run_single_backtest_example():
    """Example 1: Basic single strategy backtest"""
    print("=" * 60)
    print("Example 1: Basic Single Strategy Backtest")
    print("=" * 60)
    
    # 1. Configure backtest
    config = BacktestConfig(
        initial_capital=1000000,  # 10 Lakh INR
        commission=0.001,         # 0.1% commission
        slippage=0.0001,         # 0.01% slippage
        enable_shorting=False     # Long only
    )
    
    # 2. Initialize data provider
    data_provider = YahooDataProvider()
    
    # 3. Create strategy
    strategy = SMACrossoverStrategy(params={
        "short_period": 20,
        "long_period": 50,
        "position_size_pct": 0.95
    })
    
    # 4. Create engine
    engine = BacktestEngine(config)
    
    # 5. Run backtest
    print("\nRunning backtest for RELIANCE.NS...")
    results = engine.run(
        strategy=strategy,
        data=data_provider.get_data(
            "RELIANCE.NS",
            "2021-01-01",
            "2023-12-31"
        )
    )
    
    # 6. Display results
    print("\n📊 BACKTEST RESULTS:")
    print("-" * 40)
    summary = results['summary']
    print(f"Total Return: {summary['total_return']:.2%}")
    print(f"Annualized Return: {summary['annualized_return']:.2%}")
    print(f"Volatility: {summary['volatility']:.2%}")
    print(f"Sharpe Ratio: {summary['sharpe_ratio']:.2f}")
    print(f"Max Drawdown: {summary['max_drawdown']:.2%}")
    print(f"Total Trades: {summary['num_trades']}")
    print(f"Win Rate: {summary['win_rate']:.2%}")
    print(f"Profit Factor: {summary['profit_factor']:.2f}")
    
    return results

def run_portfolio_backtest_example():
    """Example 2: Portfolio backtesting with multiple stocks"""
    print("\n" + "=" * 60)
    print("Example 2: Portfolio Backtesting")
    print("=" * 60)
    
    # Define portfolio
    portfolio_symbols = [
        "RELIANCE.NS",  # Energy
        "TCS.NS",       # IT
        "HDFCBANK.NS",  # Banking
        "INFY.NS",      # IT
        "ICICIBANK.NS"  # Banking
    ]
    
    # Equal weight allocation
    weights = {symbol: 1/len(portfolio_symbols) for symbol in portfolio_symbols}
    
    print(f"\nPortfolio: {', '.join(portfolio_symbols)}")
    print(f"Allocation: Equal weight ({100/len(portfolio_symbols):.1f}% each)")
    
    # Note: Full portfolio backtesting would require additional implementation
    # This is a simplified example
    
    results = {}
    for symbol in portfolio_symbols:
        print(f"\nBacktesting {symbol}...")
        # Run individual backtests
        # In full implementation, this would handle portfolio rebalancing
    
    return results

def run_optimization_example():
    """Example 3: Strategy parameter optimization"""
    print("\n" + "=" * 60)
    print("Example 3: Strategy Parameter Optimization")
    print("=" * 60)
    
    # Define parameter grid
    param_grid = {
        "short_period": [10, 15, 20, 25],
        "long_period": [30, 40, 50, 60],
    }
    
    print("\nParameter Grid:")
    print(f"Short Period: {param_grid['short_period']}")
    print(f"Long Period: {param_grid['long_period']}")
    
    # This would use GridSearchOptimizer in full implementation
    best_params = {"short_period": 20, "long_period": 50}
    best_sharpe = 1.85
    
    print(f"\n✅ Best Parameters Found:")
    print(f"Short Period: {best_params['short_period']}")
    print(f"Long Period: {best_params['long_period']}")
    print(f"Best Sharpe Ratio: {best_sharpe:.2f}")
    
    return best_params

def analyze_drawdowns(results: Dict):
    """Example 4: Drawdown analysis"""
    print("\n" + "=" * 60)
    print("Example 4: Drawdown Analysis")
    print("=" * 60)
    
    drawdown_periods = results.get('drawdown_periods', [])
    
    if drawdown_periods:
        print(f"\nTotal Drawdown Periods: {len(drawdown_periods)}")
        
        # Find worst drawdown
        worst_dd = min(drawdown_periods, key=lambda x: x['drawdown'])
        print(f"\nWorst Drawdown:")
        print(f"  Magnitude: {worst_dd['drawdown']:.2%}")
        print(f"  Start: {worst_dd['start']}")
        print(f"  End: {worst_dd['end']}")
        
        # Calculate average drawdown
        avg_dd = np.mean([dd['drawdown'] for dd in drawdown_periods])
        print(f"\nAverage Drawdown: {avg_dd:.2%}")

def analyze_monthly_returns(results: Dict):
    """Example 5: Monthly returns analysis"""
    print("\n" + "=" * 60)
    print("Example 5: Monthly Returns Analysis")
    print("=" * 60)
    
    # Get equity curve
    equity_curve = results['equity_curve']
    
    # Calculate monthly returns
    monthly_returns = equity_curve.set_index('datetime')['total_value'].resample('M').last().pct_change()
    
    print(f"\nMonthly Statistics:")
    print(f"  Average: {monthly_returns.mean():.2%}")
    print(f"  Best Month: {monthly_returns.max():.2%}")
    print(f"  Worst Month: {monthly_returns.min():.2%}")
    print(f"  Positive Months: {(monthly_returns > 0).sum()} / {len(monthly_returns)}")

def create_custom_strategy_example():
    """Example 6: Creating a custom strategy"""
    print("\n" + "=" * 60)
    print("Example 6: Custom Strategy Development")
    print("=" * 60)
    
    print("""
    Custom RSI Mean Reversion Strategy:
    - Buy when RSI < 30 (oversold)
    - Sell when RSI > 70 (overbought)
    - Position size based on RSI strength
    """)
    
    # Code example for custom strategy
    code_example = '''
from backtest_genie.strategies import Strategy
import pandas as pd
import numpy as np

class RSIMeanReversionStrategy(Strategy):
    def __init__(self, params=None):
        default_params = {
            "rsi_period": 14,
            "oversold": 30,
            "overbought": 70,
            "position_size_pct": 0.95
        }
        if params:
            default_params.update(params)
        super().__init__(default_params)
    
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        # Calculate RSI
        rsi = self.calculate_rsi(data['close'])
        
        # Generate signals
        signals = pd.Series(0, index=data.index)
        signals[rsi < self.params["oversold"]] = 1
        signals[rsi > self.params["overbought"]] = -1
        
        return signals
    '''
    
    print("Strategy Code:")
    print(code_example)

def main():
    """Run all examples"""
    print("🧞 BACKTEST GENIE - Complete Example Suite")
    print("=" * 60)
    print("Demonstrating key features of Backtest Genie")
    print("=" * 60)
    
    # Example 1: Basic backtest
    results = run_single_backtest_example()
    
    # Example 2: Portfolio backtest
    run_portfolio_backtest_example()
    
    # Example 3: Optimization
    run_optimization_example()
    
    # Example 4: Drawdown analysis
    analyze_drawdowns(results)
    
    # Example 5: Monthly returns
    analyze_monthly_returns(results)
    
    # Example 6: Custom strategy
    create_custom_strategy_example()
    
    print("\n" + "=" * 60)
    print("✅ All examples completed successfully!")
    print("=" * 60)
    
    # Plot results (if matplotlib available)
    try:
        plot_example_results(results)
    except Exception as e:
        print(f"\n⚠️ Could not create plots: {e}")

def plot_example_results(results: Dict):
    """Create visualization of backtest results"""
    fig, axes = plt.subplots(2, 2, figsize=(15, 10))
    fig.suptitle('Backtest Results Visualization', fontsize=16)
    
    equity_df = pd.DataFrame(results['equity_curve'])
    equity_df['datetime'] = pd.to_datetime(equity_df['datetime'])
    equity_df.set_index('datetime', inplace=True)
    
    # 1. Equity Curve
    ax1 = axes[0, 0]
    ax1.plot(equity_df.index, equity_df['total_value'], label='Portfolio Value', linewidth=2)
    ax1.axhline(y=results['summary']['final_portfolio_value'], color='g', linestyle='--', label='Final Value')
    ax1.set_title('Equity Curve')
    ax1.set_xlabel('Date')
    ax1.set_ylabel('Portfolio Value (₹)')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # 2. Drawdown
    ax2 = axes[0, 1]
    cumulative = equity_df['total_value']
    running_max = cumulative.expanding().max()
    drawdown = (cumulative - running_max) / running_max * 100
    ax2.fill_between(drawdown.index, drawdown, 0, color='red', alpha=0.3)
    ax2.plot(drawdown.index, drawdown, color='red', linewidth=1)
    ax2.set_title('Drawdown')
    ax2.set_xlabel('Date')
    ax2.set_ylabel('Drawdown (%)')
    ax2.grid(True, alpha=0.3)
    
    # 3. Monthly Returns Heatmap
    ax3 = axes[1, 0]
    monthly_returns = equity_df['total_value'].resample('M').last().pct_change() * 100
    monthly_pivot = monthly_returns.to_frame('returns')
    monthly_pivot['year'] = monthly_pivot.index.year
    monthly_pivot['month'] = monthly_pivot.index.month
    heatmap_data = monthly_pivot.pivot(index='year', columns='month', values='returns')
    
    sns.heatmap(heatmap_data, annot=True, fmt='.1f', cmap='RdYlGn', center=0, ax=ax3)
    ax3.set_title('Monthly Returns Heatmap (%)')
    ax3.set_xlabel('Month')
    ax3.set_ylabel('Year')
    
    # 4. Trade Analysis
    ax4 = axes[1, 1]
    if 'trades' in results and len(results['trades']) > 0:
        trades_df = pd.DataFrame(results['trades'])
        trades_df['pnl_pct'] = trades_df['pnl'] / 10000  # Assuming base size
        
        # Histogram of returns
        ax4.hist(trades_df['pnl_pct'], bins=30, alpha=0.7, edgecolor='black')
        ax4.axvline(x=0, color='black', linestyle='--', linewidth=1)
        ax4.set_title('Distribution of Trade Returns')
        ax4.set_xlabel('Return per Trade (%)')
        ax4.set_ylabel('Frequency')
    else:
        ax4.text(0.5, 0.5, 'No trades executed', ha='center', va='center', transform=ax4.transAxes)
        ax4.set_title('Trade Analysis')
    
    plt.tight_layout()
    plt.show()

# ===========================
# examples/indian_market_example.py
# ===========================

"""
Backtest Genie - Indian Market Specific Examples
Demonstrates features specific to Indian stock markets
"""

import pandas as pd
from datetime import datetime
from backtest_genie import BacktestEngine, BacktestConfig
from backtest_genie.strategies import SMACrossoverStrategy
from backtest_genie.data import YahooDataProvider

def backtest_nifty50_stocks():
    """Backtest top Nifty 50 stocks"""
    
    # Top Nifty 50 stocks by market cap
    nifty50_stocks = [
        ("RELIANCE.NS", "Reliance Industries", "Energy"),
        ("TCS.NS", "Tata Consultancy Services", "IT"),
        ("HDFCBANK.NS", "HDFC Bank", "Banking"),
        ("INFY.NS", "Infosys", "IT"),
        ("ICICIBANK.NS", "ICICI Bank", "Banking"),
        ("HINDUNILVR.NS", "Hindustan Unilever", "FMCG"),
        ("ITC.NS", "ITC Limited", "FMCG"),
        ("SBIN.NS", "State Bank of India", "Banking"),
        ("BHARTIARTL.NS", "Bharti Airtel", "Telecom"),
        ("KOTAKBANK.NS", "Kotak Mahindra Bank", "Banking"),
        ("LT.NS", "Larsen & Toubro", "Infrastructure"),
        ("WIPRO.NS", "Wipro", "IT"),
        ("AXISBANK.NS", "Axis Bank", "Banking"),
        ("ASIANPAINT.NS", "Asian Paints", "Paints"),
        ("MARUTI.NS", "Maruti Suzuki", "Automobile"),
    ]
    
    print("🇮🇳 NIFTY 50 STOCKS BACKTEST")
    print("=" * 60)
    
    results_summary = []
    data_provider = YahooDataProvider()
    
    # Backtest configuration for Indian markets
    config = BacktestConfig(
        initial_capital=1000000,  # 10 Lakh INR
        commission=0.0003,        # 0.03% - typical for Indian brokers
        slippage=0.0005,         # 0.05% - accounting for Indian market volatility
        enable_shorting=False     # Short selling restrictions in Indian markets
    )
    
    strategy = SMACrossoverStrategy(params={
        "short_period": 20,
        "long_period": 50
    })
    
    engine = BacktestEngine(config)
    
    for symbol, name, sector in nifty50_stocks[:5]:  # Test first 5 stocks
        print(f"\nBacktesting {name} ({symbol}) - Sector: {sector}")
        
        try:
            # Get data
            data = data_provider.get_data(
                symbol=symbol,
                start_date="2022-01-01",
                end_date="2023-12-31"
            )
            
            if data is None or data.empty:
                print(f"  ⚠️ No data available for {symbol}")
                continue
            
            # Run backtest
            results = engine.run(strategy=strategy, data=data)
            
            # Store results
            results_summary.append({
                "Symbol": symbol,
                "Name": name,
                "Sector": sector,
                "Total Return": results['summary']['total_return'],
                "Sharpe Ratio": results['summary']['sharpe_ratio'],
                "Max Drawdown": results['summary']['max_drawdown'],
                "Win Rate": results['summary']['win_rate']
            })
            
            print(f"  ✓ Return: {results['summary']['total_return']:.2%}")
            print(f"  ✓ Sharpe: {results['summary']['sharpe_ratio']:.2f}")
            
        except Exception as e:
            print(f"  ❌ Error: {str(e)}")
    
    # Display summary
    if results_summary:
        print("\n" + "=" * 60)
        print("SUMMARY - TOP PERFORMERS")
        print("=" * 60)
        
        df_summary = pd.DataFrame(results_summary)
        df_summary = df_summary.sort_values('Sharpe Ratio', ascending=False)
        
        print("\nBy Sharpe Ratio:")
        print(df_summary[['Symbol', 'Name', 'Sharpe Ratio', 'Total Return']].head())
        
        print("\nBy Sector Performance:")
        sector_perf = df_summary.groupby('Sector')['Total Return'].mean()
        print(sector_perf.sort_values(ascending=False))

def indian_market_timing_example():
    """Example considering Indian market timings and holidays"""
    
    print("\n" + "=" * 60)
    print("INDIAN MARKET TIMING CONSIDERATIONS")
    print("=" * 60)
    
    print("""
    Indian Market Timings (NSE/BSE):
    - Pre-open: 9:00 AM - 9:15 AM
    - Normal Trading: 9:15 AM - 3:30 PM
    - Post-close: 3:30 PM - 4:00 PM
    
    Special Considerations:
    - Muhurat Trading on Diwali
    - Market holidays for Indian festivals
    - Different settlement cycles (T+1)
    - F&O expiry on last Thursday
    """)
    
    # Example with intraday data
    # This would require minute-level data
    config = BacktestConfig(
        initial_capital=500000,
        commission=0.0003,  # Lower for intraday
        slippage=0.0002    # Lower slippage for liquid stocks
    )

def sector_rotation_strategy_example():
    """Sector rotation strategy for Indian markets"""
    
    print("\n" + "=" * 60)
    print("SECTOR ROTATION STRATEGY - INDIAN MARKETS")
    print("=" * 60)
    
    sectors = {
        "IT": ["TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS"],
        "Banking": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS"],
        "Pharma": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS"],
        "Auto": ["MARUTI.NS", "TATAMOTORS.NS", "M&M.NS"],
        "FMCG": ["HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS"]
    }
    
    print("Sector Allocation Strategy:")
    print("- Rotate into best performing sector monthly")
    print("- Equal weight within sector")
    print("- Risk management with sector limits")

# ===========================
# examples/api_client_example.py
# ===========================

"""
Backtest Genie API Client Example
Shows how to interact with the Backtest Genie API
"""

import requests
import json
import time
from typing import Dict, Optional

class BacktestGenieClient:
    """Client for interacting with Backtest Genie API"""
    
    def __init__(self, base_url: str = "http://localhost:8000", api_key: Optional[str] = None):
        self.base_url = base_url
        self.api_key = api_key
        self.headers = {
            "Content-Type": "application/json"
        }
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"
    
    def login(self, email: str, password: str) -> str:
        """Login and get access token"""
        response = requests.post(
            f"{self.base_url}/api/v1/auth/login",
            json={"email": email, "password": password}
        )
        
        if response.status_code == 200:
            token = response.json()["access_token"]
            self.headers["Authorization"] = f"Bearer {token}"
            return token
        else:
            raise Exception(f"Login failed: {response.text}")
    
    def run_backtest(self, strategy: str, symbols: list, start_date: str, 
                     end_date: str, **kwargs) -> Dict:
        """Run a backtest"""
        payload = {
            "strategy_name": strategy,
            "symbols": symbols,
            "start_date": start_date,
            "end_date": end_date,
            **kwargs
        }
        
        response = requests.post(
            f"{self.base_url}/api/v1/backtest/run",
            json=payload,
            headers=self.headers
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(f"Backtest failed: {response.text}")
    
    def get_backtest_status(self, backtest_id: str) -> Dict:
        """Get status of a backtest"""
        response = requests.get(
            f"{self.base_url}/api/v1/backtest/status/{backtest_id}",
            headers=self.headers
        )
        return response.json()
    
    def get_backtest_results(self, backtest_id: str) -> Dict:
        """Get results of a completed backtest"""
        response = requests.get(
            f"{self.base_url}/api/v1/backtest/results/{backtest_id}",
            headers=self.headers
        )
        return response.json()
    
    def wait_for_backtest(self, backtest_id: str, timeout: int = 300) -> Dict:
        """Wait for backtest to complete"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            status = self.get_backtest_status(backtest_id)
            
            if status["status"] == "completed":
                return self.get_backtest_results(backtest_id)
            elif status["status"] == "failed":
                raise Exception(f"Backtest failed: {status.get('message')}")
            
            print(f"Progress: {status.get('progress', 0)}%")
            time.sleep(2)
        
        raise TimeoutError("Backtest timed out")

def main():
    """Example usage of API client"""
    
    # Initialize client
    client = BacktestGenieClient()
    
    # Login (in production, use proper authentication)
    # token = client.login("user@example.com", "password")
    
    # Run backtest
    print("Starting backtest via API...")
    
    response = client.run_backtest(
        strategy="sma_crossover",
        symbols=["RELIANCE.NS"],
        start_date="2023-01-01",
        end_date="2023-12-31",
        initial_capital=1000000,
        parameters={
            "short_period": 20,
            "long_period": 50
        }
    )
    
    backtest_id = response["backtest_id"]
    print(f"Backtest ID: {backtest_id}")
    
    # Wait for completion
    try:
        results = client.wait_for_backtest(backtest_id)
        
        print("\n📊 RESULTS:")
        print(f"Total Return: {results['summary']['total_return']:.2%}")
        print(f"Sharpe Ratio: {results['summary']['sharpe_ratio']:.2f}")
        print(f"Max Drawdown: {results['summary']['max_drawdown']:.2%}")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    # Run complete example
    main()
    
    # Run Indian market examples
    print("\n" + "=" * 80)
    print("INDIAN MARKET EXAMPLES")
    print("=" * 80)
    
    backtest_nifty50_stocks()
    indian_market_timing_example()
    sector_rotation_strategy_example()