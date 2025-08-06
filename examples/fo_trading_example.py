"""
Comprehensive F&O Trading Example with Backtest Genie.
Demonstrates options strategies, futures trading, margin calculations, and realistic costs.
"""

import pandas as pd
import numpy as np
from datetime import date, datetime, timedelta
import logging

# Import Backtest Genie modules
from backtest_genie.derivatives import (
    OptionContract, FuturesContract, OptionsChain, OptionsStrategyBuilder,
    AdvancedMarginCalculator, FuturesContractManager, FuturesRolloverManager
)
from backtest_genie.cost import (
    TransactionCostCalculator, TransactionCostConfig, TransactionType, Exchange, State
)

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_sample_options_chain():
    """Create a sample options chain for NIFTY."""
    logger.info("Creating sample NIFTY options chain...")
    
    options_chain = OptionsChain()
    
    # Sample NIFTY price
    nifty_price = 18500
    options_chain.update_underlying_price("NIFTY", nifty_price)
    
    # Create options contracts around current price
    expiry = date(2024, 1, 25)
    strikes = [17500, 18000, 18500, 19000, 19500]
    
    for strike in strikes:
        # Call options
        call_contract = OptionContract(
            symbol=f"NIFTY24JAN{int(strike)}CE",
            underlying="NIFTY",
            strike=strike,
            expiry=expiry,
            option_type="CE",
            lot_size=50
        )
        
        # Put options
        put_contract = OptionContract(
            symbol=f"NIFTY24JAN{int(strike)}PE",
            underlying="NIFTY",
            strike=strike,
            expiry=expiry,
            option_type="PE",
            lot_size=50
        )
        
        # Sample market data (in real scenario, this would come from data provider)
        call_price = max(nifty_price - strike + 100, 50)  # Simplified pricing
        put_price = max(strike - nifty_price + 100, 50)   # Simplified pricing
        
        call_market_data = {
            'ltp': call_price,
            'bid': call_price - 2.5,
            'ask': call_price + 2.5,
            'volume': np.random.randint(1000, 10000),
            'open_interest': np.random.randint(50000, 200000)
        }
        
        put_market_data = {
            'ltp': put_price,
            'bid': put_price - 2.5,
            'ask': put_price + 2.5,
            'volume': np.random.randint(1000, 10000),
            'open_interest': np.random.randint(50000, 200000)
        }
        
        options_chain.add_contract(call_contract, call_market_data)
        options_chain.add_contract(put_contract, put_market_data)
    
    return options_chain


def demonstrate_options_strategies():
    """Demonstrate various options strategies."""
    logger.info("Demonstrating options strategies...")
    
    # Create strategies
    expiry = date(2024, 1, 25)
    
    # 1. Long Straddle
    straddle = OptionsStrategyBuilder.create_straddle(
        underlying="NIFTY",
        strike=18500,
        expiry=expiry,
        call_price=300,
        put_price=280,
        lot_size=50,
        is_long=True
    )
    
    print(f"\n=== {straddle.name} ===")
    print(f"Net Premium: ₹{straddle.net_premium():,.2f}")
    print(f"Max Profit: ₹{straddle.max_profit:,.2f}" if straddle.max_profit else "Unlimited")
    print(f"Max Loss: ₹{straddle.max_loss:,.2f}")
    print(f"Breakeven Points: {[f'₹{be:,.0f}' for be in straddle.breakeven_points]}")
    
    # 2. Iron Condor
    iron_condor = OptionsStrategyBuilder.create_iron_condor(
        underlying="NIFTY",
        strikes=(17500, 18000, 19000, 19500),  # put_sell, put_buy, call_buy, call_sell
        expiry=expiry,
        prices=(150, 80, 120, 200),  # corresponding prices
        lot_size=50
    )
    
    print(f"\n=== {iron_condor.name} ===")
    print(f"Net Premium: ₹{iron_condor.net_premium():,.2f}")
    print(f"Max Profit: ₹{iron_condor.max_profit:,.2f}")
    print(f"Max Loss: ₹{iron_condor.max_loss:,.2f}")
    print(f"Breakeven Points: {[f'₹{be:,.0f}' for be in iron_condor.breakeven_points]}")
    
    # 3. Bull Call Spread
    bull_call = OptionsStrategyBuilder.create_bull_call_spread(
        underlying="NIFTY",
        lower_strike=18000,
        upper_strike=19000,
        expiry=expiry,
        lower_price=400,
        upper_price=120,
        lot_size=50
    )
    
    print(f"\n=== {bull_call.name} ===")
    print(f"Net Premium: ₹{bull_call.net_premium():,.2f}")
    print(f"Max Profit: ₹{bull_call.max_profit:,.2f}")
    print(f"Max Loss: ₹{bull_call.max_loss:,.2f}")
    print(f"Breakeven Points: {[f'₹{be:,.0f}' for be in bull_call.breakeven_points]}")
    
    return [straddle, iron_condor, bull_call]


def demonstrate_futures_trading():
    """Demonstrate futures trading with rollover."""
    logger.info("Demonstrating futures trading...")
    
    # Create futures contract manager
    manager = FuturesContractManager()
    
    # Add NIFTY futures contracts
    current_expiry = date(2024, 1, 25)
    next_expiry = date(2024, 2, 29)
    
    current_contract = FuturesContract(
        symbol="NIFTY24JAN",
        underlying="NIFTY",
        expiry=current_expiry,
        lot_size=50,
        tick_size=0.05,
        margin_percentage=0.10
    )
    
    next_contract = FuturesContract(
        symbol="NIFTY24FEB",
        underlying="NIFTY",
        expiry=next_expiry,
        lot_size=50,
        tick_size=0.05,
        margin_percentage=0.10
    )
    
    manager.add_contract(current_contract)
    manager.add_contract(next_contract)
    manager.set_rollover_rule("NIFTY", rollover_days=5)
    
    # Create a futures position
    from backtest_genie.derivatives.futures import FuturesPosition
    
    position = FuturesPosition(
        contract=current_contract,
        quantity=2,  # 2 lots long
        entry_price=18500,
        entry_date=date.today(),
        current_price=18600
    )
    
    print(f"\n=== Futures Position ===")
    print(f"Contract: {position.contract.symbol}")
    print(f"Quantity: {position.quantity} lots")
    print(f"Entry Price: ₹{position.entry_price:,.2f}")
    print(f"Current Price: ₹{position.current_price:,.2f}")
    print(f"Unrealized P&L: ₹{position.unrealized_pnl():,.2f}")
    print(f"Margin Blocked: ₹{position.margin_blocked:,.2f}")
    
    # Check if rollover is needed
    should_rollover = manager.should_rollover(current_contract)
    print(f"Should Rollover: {should_rollover}")
    
    # Demonstrate rollover
    if should_rollover:
        rollover_manager = FuturesRolloverManager(manager)
        new_position = rollover_manager.execute_rollover(
            position, 
            rollover_price_current=18600,
            rollover_price_next=18620
        )
        
        if new_position:
            print(f"\n=== After Rollover ===")
            print(f"New Contract: {new_position.contract.symbol}")
            print(f"New Entry Price: ₹{new_position.entry_price:,.2f}")
    
    return position


def demonstrate_margin_calculations(strategies, futures_position):
    """Demonstrate advanced margin calculations."""
    logger.info("Demonstrating margin calculations...")
    
    calculator = AdvancedMarginCalculator()
    
    # Calculate margin for options strategy
    strategy = strategies[0]  # Use straddle
    strategy_margin = calculator.calculate_strategy_margin(
        strategy, 18500, "NIFTY", 0.20
    )
    
    print(f"\n=== Options Strategy Margin ({strategy.name}) ===")
    print(f"SPAN Margin: ₹{strategy_margin['span_margin']:,.2f}")
    print(f"Exposure Margin: ₹{strategy_margin['exposure_margin']:,.2f}")
    print(f"Premium Margin: ₹{strategy_margin['premium_margin']:,.2f}")
    print(f"Total Margin: ₹{strategy_margin['total_margin']:,.2f}")
    print(f"Net Margin: ₹{strategy_margin['net_margin']:,.2f}")
    print(f"Margin Utilization: {strategy_margin['margin_utilization']:.2f}%")
    
    # Calculate margin for futures position
    futures_margin = calculator.calculate_portfolio_margin(
        [futures_position], 18600, "NIFTY", "INDEX", 0.20
    )
    
    print(f"\n=== Futures Position Margin ===")
    print(f"SPAN Margin: ₹{futures_margin['span_margin']:,.2f}")
    print(f"Exposure Margin: ₹{futures_margin['exposure_margin']:,.2f}")
    print(f"Total Margin: ₹{futures_margin['total_margin']:,.2f}")
    print(f"Margin Utilization: {futures_margin['margin_utilization']:.2f}%")


def demonstrate_transaction_costs():
    """Demonstrate realistic transaction cost calculations."""
    logger.info("Demonstrating transaction cost calculations...")
    
    # Create cost configuration
    config = TransactionCostConfig(
        equity_delivery_brokerage=0.0,  # Zero brokerage for delivery
        equity_intraday_brokerage=0.03,  # 0.03% or ₹20 cap
        futures_brokerage=0.03,  # 0.03% or ₹20 cap
        options_brokerage=20.0,  # Flat ₹20 per lot
        exchange=Exchange.NSE,
        state=State.MAHARASHTRA
    )
    
    calculator = TransactionCostCalculator(config)
    
    # 1. Equity delivery transaction
    equity_cost = calculator.calculate_round_trip_cost(
        TransactionType.EQUITY_DELIVERY,
        price=1000.0,
        quantity=100,
        lot_size=1,
        is_delivery=True
    )
    
    print(f"\n=== Equity Delivery Cost (₹1,00,000 turnover) ===")
    print(f"Buy Cost: ₹{equity_cost['buy'].total_cost:.2f}")
    print(f"Sell Cost: ₹{equity_cost['sell'].total_cost:.2f}")
    print(f"Total Cost: ₹{equity_cost['total'].total_cost:.2f}")
    print(f"Cost as % of turnover: {(equity_cost['total'].total_cost / 100000) * 100:.4f}%")
    
    # 2. Futures transaction
    futures_cost = calculator.calculate_round_trip_cost(
        TransactionType.FUTURES,
        price=18500.0,
        quantity=1,
        lot_size=50
    )
    
    print(f"\n=== Futures Cost (₹9,25,000 turnover) ===")
    print(f"Buy Cost: ₹{futures_cost['buy'].total_cost:.2f}")
    print(f"Sell Cost: ₹{futures_cost['sell'].total_cost:.2f}")
    print(f"Total Cost: ₹{futures_cost['total'].total_cost:.2f}")
    print(f"Cost as % of turnover: {(futures_cost['total'].total_cost / 925000) * 100:.4f}%")
    
    # 3. Options transaction
    options_cost = calculator.calculate_round_trip_cost(
        TransactionType.OPTIONS_BUY,
        price=300.0,
        quantity=2,  # 2 lots
        lot_size=50
    )
    
    print(f"\n=== Options Cost (₹30,000 premium) ===")
    print(f"Buy Cost: ₹{options_cost['buy'].total_cost:.2f}")
    print(f"Sell Cost: ₹{options_cost['sell'].total_cost:.2f}")
    print(f"Total Cost: ₹{options_cost['total'].total_cost:.2f}")
    print(f"Cost as % of premium: {(options_cost['total'].total_cost / 30000) * 100:.4f}%")
    
    # Detailed breakdown for options
    print(f"\n=== Options Cost Breakdown ===")
    breakdown = options_cost['total'].to_dict()
    for component, amount in breakdown.items():
        if amount > 0:
            print(f"{component.replace('_', ' ').title()}: ₹{amount:.2f}")


def demonstrate_greeks_calculation():
    """Demonstrate Greeks calculation and portfolio Greeks."""
    logger.info("Demonstrating Greeks calculations...")
    
    options_chain = create_sample_options_chain()
    
    # Get chain as DataFrame
    chain_df = options_chain.get_chain_dataframe("NIFTY")
    
    print(f"\n=== Options Chain with Greeks ===")
    print(chain_df[['strike', 'ce_ltp', 'ce_delta', 'ce_gamma', 'ce_theta', 
                   'pe_ltp', 'pe_delta', 'pe_gamma', 'pe_theta']].round(4))
    
    # Portfolio Greeks example
    sample_positions = [
        {
            'underlying': 'NIFTY',
            'strike': 18000,
            'option_type': 'CE',
            'quantity': 2  # 2 lots long
        },
        {
            'underlying': 'NIFTY',
            'strike': 19000,
            'option_type': 'CE',
            'quantity': -1  # 1 lot short
        }
    ]
    
    portfolio_greeks = options_chain.calculate_portfolio_greeks(sample_positions)
    
    print(f"\n=== Portfolio Greeks ===")
    for greek, value in portfolio_greeks.items():
        print(f"{greek.capitalize()}: {value:.2f}")


def main():
    """Main function to run all demonstrations."""
    print("=" * 60)
    print("BACKTEST GENIE - F&O TRADING DEMONSTRATION")
    print("=" * 60)
    
    try:
        # 1. Options Chain and Greeks
        options_chain = create_sample_options_chain()
        demonstrate_greeks_calculation()
        
        # 2. Options Strategies
        strategies = demonstrate_options_strategies()
        
        # 3. Futures Trading
        futures_position = demonstrate_futures_trading()
        
        # 4. Margin Calculations
        demonstrate_margin_calculations(strategies, futures_position)
        
        # 5. Transaction Costs
        demonstrate_transaction_costs()
        
        print(f"\n{'=' * 60}")
        print("DEMONSTRATION COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        
    except Exception as e:
        logger.error(f"Error in demonstration: {e}")
        raise


if __name__ == "__main__":
    main()