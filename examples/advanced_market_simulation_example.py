"""
Comprehensive Advanced Market Simulation Example with Backtest Genie.
Demonstrates circuit breakers, trading halts, liquidity modeling, dark pools, and corporate actions.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta, date
import logging

# Import Backtest Genie market simulation modules
from backtest_genie.market_simulation import (
    AdvancedMarketSimulator, SimulationConfig, MarketState,
    CircuitBreakerManager, TradingHaltManager, HistoricalLiquidityModel,
    DarkPoolSimulator, CorporateActionManager,
    StockSplit, Dividend, BonusIssue, CorporateActionType
)

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def demonstrate_circuit_breakers():
    """Demonstrate circuit breaker functionality."""
    logger.info("=== Circuit Breaker Demonstration ===")
    
    # Create circuit breaker manager
    cb_manager = CircuitBreakerManager()
    
    # Add stock circuit breakers
    stocks = {
        "RELIANCE": {"group": "A", "price": 2500.0},
        "TCS": {"group": "A", "price": 3500.0},
        "SMALLCAP": {"group": "B", "price": 100.0}
    }
    
    for symbol, info in stocks.items():
        cb_manager.add_stock_breaker(symbol, info["group"], info["price"])
    
    # Add index circuit breaker
    cb_manager.add_index_breaker("NIFTY50", 18500.0)
    
    print("Circuit Breaker Limits:")
    for symbol in stocks.keys():
        limits = cb_manager.get_circuit_prices(symbol)
        if limits:
            lower, upper = limits
            print(f"  {symbol}: {lower:.2f} - {upper:.2f}")
    
    # Test circuit breaker triggers
    test_time = datetime.now().replace(hour=11, minute=30)
    
    # Test upper circuit for RELIANCE (20% above 2500)
    upper_price = 3000.0
    events = cb_manager.check_all_breakers("RELIANCE", upper_price, test_time)
    
    if events:
        print(f"\nCircuit breaker triggered for RELIANCE at ₹{upper_price}")
        print(f"Can trade: {cb_manager.can_trade_symbol('RELIANCE', test_time)}")
        
        # Test after cooling period
        resume_time = test_time + timedelta(minutes=16)
        print(f"Can trade after cooling: {cb_manager.can_trade_symbol('RELIANCE', resume_time)}")
    
    # Test index circuit breaker (10% decline)
    index_price = 16650.0  # 10% below 18500
    index_events = cb_manager.check_all_breakers("NIFTY50", index_price, test_time)
    
    if index_events:
        print(f"\nIndex circuit breaker triggered at {index_price}")
        print(f"Market-wide halt: {cb_manager.market_wide_halt}")
    
    # Get statistics
    stats = cb_manager.get_statistics()
    print(f"\nCircuit Breaker Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    return cb_manager


def demonstrate_trading_halts():
    """Demonstrate trading halt functionality."""
    logger.info("=== Trading Halt Demonstration ===")
    
    # Create halt manager
    halt_manager = TradingHaltManager()
    
    # Add sector mappings
    sectors = {
        "RELIANCE": "Energy", "ONGC": "Energy",
        "TCS": "IT", "INFY": "IT", "WIPRO": "IT",
        "HDFC": "Banking", "ICICI": "Banking"
    }
    
    for symbol, sector in sectors.items():
        halt_manager.add_sector_mapping(symbol, sector)
    
    test_time = datetime.now().replace(hour=12, minute=0)
    
    # Test stock-specific halt
    halt_id = halt_manager.trigger_halt(
        symbol="RELIANCE",
        halt_reason=halt_manager.HaltReason.NEWS_PENDING,
        halt_type=halt_manager.HaltType.STOCK_SPECIFIC,
        timestamp=test_time,
        duration_minutes=30,
        message="Pending quarterly results"
    )
    
    print(f"Stock halt triggered: {halt_id}")
    print(f"RELIANCE halted: {halt_manager.is_trading_halted('RELIANCE', test_time)}")
    
    # Test sector-wide halt
    sector_halt = halt_manager.trigger_halt(
        symbol="TCS",
        halt_reason=halt_manager.HaltReason.REGULATORY_ACTION,
        halt_type=halt_manager.HaltType.SECTOR_WIDE,
        timestamp=test_time,
        message="IT sector review"
    )
    
    print(f"\nSector halt triggered: {sector_halt}")
    for symbol in ["TCS", "INFY", "WIPRO"]:
        halted = halt_manager.is_trading_halted(symbol, test_time)
        print(f"  {symbol} halted: {halted}")
    
    # Test volatility halt
    price_moves = [0.02, -0.01, 0.03, -0.04, 0.06, -0.02, 0.08, -0.05]
    vol_halt = halt_manager.trigger_volatility_halt(
        symbol="SMALLCAP", price_moves=price_moves, timestamp=test_time
    )
    
    if vol_halt:
        print(f"\nVolatility halt triggered: {vol_halt}")
    
    # Get active halts
    active_halts = halt_manager.get_active_halts(test_time)
    print(f"\nActive halts: {len(active_halts)}")
    for halt in active_halts:
        print(f"  {halt.symbol}: {halt.halt_reason.value}")
    
    # Get statistics
    stats = halt_manager.get_halt_statistics()
    print(f"\nTrading Halt Statistics:")
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"  {key}:")
            for k, v in value.items():
                print(f"    {k}: {v}")
        else:
            print(f"  {key}: {value}")
    
    return halt_manager


def demonstrate_liquidity_modeling():
    """Demonstrate liquidity modeling."""
    logger.info("=== Liquidity Modeling Demonstration ===")
    
    # Create liquidity model
    liquidity_model = HistoricalLiquidityModel()
    
    # Generate sample historical data
    dates = pd.date_range('2023-01-01', '2023-12-31', freq='1min')
    dates = dates[(dates.hour >= 9) & (dates.hour <= 15)]
    
    np.random.seed(42)
    sample_data = pd.DataFrame({
        'timestamp': dates,
        'open': 2500 + np.random.normal(0, 10, len(dates)),
        'high': 2500 + np.random.normal(5, 10, len(dates)),
        'low': 2500 + np.random.normal(-5, 10, len(dates)),
        'close': 2500 + np.random.normal(0, 10, len(dates)),
        'volume': np.random.lognormal(8, 1, len(dates)).astype(int),
        'bid': 2500 + np.random.normal(-0.5, 10, len(dates)),
        'ask': 2500 + np.random.normal(0.5, 10, len(dates))
    })
    
    # Add historical data
    liquidity_model.add_historical_data("RELIANCE", sample_data)
    
    # Test liquidity metrics
    test_time = datetime.now().replace(hour=11, minute=30)
    metrics = liquidity_model.calculate_liquidity_metrics(
        "RELIANCE", test_time, 2500.0, 5000
    )
    
    print("Liquidity Metrics for RELIANCE:")
    for key, value in metrics.to_dict().items():
        if isinstance(value, float):
            print(f"  {key}: {value:.4f}")
        else:
            print(f"  {key}: {value}")
    
    # Test market impact
    impact = liquidity_model.estimate_market_impact(
        "RELIANCE", 10000, "buy", test_time
    )
    print(f"\nMarket Impact (10,000 shares buy): {impact:.4f}")
    
    # Test different order sizes
    order_sizes = [1000, 5000, 10000, 25000, 50000]
    print(f"\nMarket Impact by Order Size:")
    for size in order_sizes:
        impact = liquidity_model.estimate_market_impact("RELIANCE", size, "buy", test_time)
        print(f"  {size:,} shares: {impact:.4f}")
    
    return liquidity_model


def demonstrate_dark_pools():
    """Demonstrate dark pool functionality."""
    logger.info("=== Dark Pool Demonstration ===")
    
    from backtest_genie.market_simulation.dark_pools import (
        DarkPoolSimulator, DarkPoolType, MatchingAlgorithm, DarkPoolOrder,
        BlockDealSimulator, CrossingNetwork
    )
    
    # Create dark pool
    dark_pool = DarkPoolSimulator(
        pool_id="INSTITUTIONAL_POOL",
        pool_type=DarkPoolType.CROSSING_NETWORK,
        matching_algorithm=MatchingAlgorithm.MIDPOINT
    )
    
    # Update market data
    dark_pool.update_market_data("RELIANCE", 2500.0, 1.0)
    
    # Create sample orders
    orders = [
        DarkPoolOrder(
            order_id="buy_001", symbol="RELIANCE", side="buy", quantity=5000,
            order_type="midpoint", client_id="PENSION_FUND_A"
        ),
        DarkPoolOrder(
            order_id="sell_001", symbol="RELIANCE", side="sell", quantity=3000,
            order_type="midpoint", client_id="INSURANCE_CO_B"
        ),
        DarkPoolOrder(
            order_id="buy_002", symbol="RELIANCE", side="buy", quantity=15000,
            order_type="midpoint", client_id="MUTUAL_FUND_C"
        ),
        DarkPoolOrder(
            order_id="sell_002", symbol="RELIANCE", side="sell", quantity=12000,
            order_type="midpoint", client_id="HEDGE_FUND_D"
        )
    ]
    
    # Add orders to dark pool
    print("Dark Pool Order Matching:")
    for order in orders:
        matched = dark_pool.add_order(order)
        print(f"  {order.order_id}: {order.side} {order.quantity} - Matched: {matched}")
    
    # Get statistics
    stats = dark_pool.get_statistics()
    print(f"\nDark Pool Statistics:")
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key}: {value:.2f}")
        else:
            print(f"  {key}: {value}")
    
    # Test block deals
    print(f"\n--- Block Deal Simulation ---")
    block_simulator = BlockDealSimulator()
    
    deal1 = block_simulator.create_block_deal(
        symbol="TCS", quantity=1000, price=3500.0,
        buyer_id="MUTUAL_FUND_A", seller_id="INSURANCE_CO_B"
    )
    
    deal2 = block_simulator.create_block_deal(
        symbol="RELIANCE", quantity=2000, price=2500.0,
        buyer_id="PENSION_FUND_C", seller_id="HEDGE_FUND_D"
    )
    
    block_stats = block_simulator.get_block_deal_statistics()
    print(f"Block Deal Statistics:")
    for key, value in block_stats.items():
        if isinstance(value, dict):
            print(f"  {key}: {len(value)} items")
        else:
            print(f"  {key}: {value}")
    
    # Test crossing network
    print(f"\n--- Crossing Network ---")
    crossing_network = CrossingNetwork("INSTITUTIONAL_CROSSING")
    
    crossing_orders = [
        DarkPoolOrder(
            order_id="cross_buy_001", symbol="RELIANCE", side="buy", quantity=8000,
            order_type="market", client_id="PENSION_FUND_A"
        ),
        DarkPoolOrder(
            order_id="cross_sell_001", symbol="RELIANCE", side="sell", quantity=6000,
            order_type="market", client_id="INSURANCE_CO_A"
        )
    ]
    
    for order in crossing_orders:
        crossing_network.add_crossing_order(order)
    
    # Execute crossing session
    session_time = datetime.now().replace(hour=10, minute=30)
    crosses = crossing_network.execute_crossing_session(
        session_time, {"RELIANCE": 2500.0}
    )
    
    print(f"Crossing session executed: {len(crosses)} crosses")
    for cross in crosses:
        print(f"  {cross['crossing_quantity']} {cross['symbol']} @ ₹{cross['crossing_price']:.2f}")
    
    return dark_pool, block_simulator, crossing_network


def demonstrate_corporate_actions():
    """Demonstrate corporate action handling."""
    logger.info("=== Corporate Action Demonstration ===")
    
    # Create corporate action manager
    ca_manager = CorporateActionManager()
    
    # Create sample corporate actions
    stock_split = StockSplit(
        action_id="RELIANCE_SPLIT_2024",
        symbol="RELIANCE",
        action_type=CorporateActionType.STOCK_SPLIT,
        announcement_date=date(2024, 1, 15),
        record_date=date(2024, 2, 1),
        ex_date=date(2024, 2, 5),
        execution_date=date(2024, 2, 5),
        split_ratio_from=1,
        split_ratio_to=2
    )
    
    bonus_issue = BonusIssue(
        action_id="TCS_BONUS_2024",
        symbol="TCS",
        action_type=CorporateActionType.BONUS_ISSUE,
        announcement_date=date(2024, 3, 1),
        record_date=date(2024, 3, 15),
        ex_date=date(2024, 3, 20),
        execution_date=date(2024, 3, 20),
        bonus_ratio_from=1,
        bonus_ratio_to=1
    )
    
    dividend = Dividend(
        action_id="INFY_DIV_2024",
        symbol="INFY",
        action_type=CorporateActionType.DIVIDEND,
        announcement_date=date(2024, 4, 1),
        record_date=date(2024, 4, 15),
        ex_date=date(2024, 4, 20),
        execution_date=date(2024, 4, 25),
        dividend_per_share=25.0,
        tax_rate=0.1
    )
    
    # Add corporate actions
    ca_manager.add_corporate_action(stock_split)
    ca_manager.add_corporate_action(bonus_issue)
    ca_manager.add_corporate_action(dividend)
    
    # Test portfolio adjustment
    portfolio = {
        "RELIANCE": {"quantity": 100, "avg_price": 2500.0},
        "TCS": {"quantity": 50, "avg_price": 3500.0},
        "INFY": {"quantity": 200, "avg_price": 1800.0}
    }
    
    print("Original Portfolio:")
    for symbol, position in portfolio.items():
        value = position['quantity'] * position['avg_price']
        print(f"  {symbol}: {position['quantity']} @ ₹{position['avg_price']:.2f} = ₹{value:,.0f}")
    
    # Process corporate actions
    stock_split.status = stock_split.CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(stock_split, portfolio)
    
    bonus_issue.status = bonus_issue.CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(bonus_issue, portfolio)
    
    dividend.status = dividend.CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(dividend, portfolio)
    
    print(f"\nAdjusted Portfolio:")
    for symbol, position in portfolio.items():
        value = position['quantity'] * position['avg_price']
        print(f"  {symbol}: {position['quantity']} @ ₹{position['avg_price']:.2f} = ₹{value:,.0f}")
    
    # Get corporate action calendar
    calendar = ca_manager.get_corporate_action_calendar(
        start_date=date(2024, 1, 1), end_date=date(2024, 12, 31)
    )
    
    print(f"\nCorporate Action Calendar:")
    if not calendar.empty:
        print(calendar[['symbol', 'action_type', 'ex_date', 'description']].to_string(index=False))
    
    return ca_manager


def demonstrate_integrated_simulation():
    """Demonstrate integrated market simulation."""
    logger.info("=== Integrated Market Simulation ===")
    
    # Create simulation configuration
    config = SimulationConfig(
        enable_circuit_breakers=True,
        enable_trading_halts=True,
        enable_liquidity_modeling=True,
        enable_dark_pools=True,
        enable_corporate_actions=True,
        enable_market_stress=True,
        dark_pool_participation_rate=0.20,
        stress_event_probability=0.01
    )
    
    # Create market simulator
    symbols = ["RELIANCE", "TCS", "INFY", "HDFC", "ICICI"]
    simulator = AdvancedMarketSimulator(symbols, config)
    
    # Base prices
    base_prices = {
        "RELIANCE": 2500.0,
        "TCS": 3500.0,
        "INFY": 1800.0,
        "HDFC": 1600.0,
        "ICICI": 900.0
    }
    
    # Add some corporate actions
    stock_split = StockSplit(
        action_id="RELIANCE_SPLIT_SIM",
        symbol="RELIANCE",
        action_type=CorporateActionType.STOCK_SPLIT,
        announcement_date=date.today(),
        record_date=date.today() + timedelta(days=15),
        ex_date=date.today() + timedelta(days=20),
        execution_date=date.today() + timedelta(days=20),
        split_ratio_from=1,
        split_ratio_to=2
    )
    
    simulator.add_corporate_action(stock_split)
    
    # Simulate market activity
    print("Running integrated market simulation...")
    base_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    all_events = []
    
    # Simulate 500 ticks
    for i in range(500):
        timestamp = base_time + timedelta(seconds=i * 60)  # Every minute
        
        for symbol in symbols:
            # Generate realistic price movement
            base_price = base_prices[symbol]
            
            # Add some volatility clustering
            if i > 0 and np.random.random() < 0.1:  # 10% chance of high volatility
                volatility = 0.005  # 0.5%
            else:
                volatility = 0.001  # 0.1%
            
            price_change = np.random.normal(0, base_price * volatility)
            current_price = max(base_price + price_change, base_price * 0.8)  # Floor at 20% down
            
            # Generate volume with intraday pattern
            hour = timestamp.hour
            if hour == 9:  # Market open
                volume_multiplier = 2.0
            elif hour in [12, 13]:  # Lunch time
                volume_multiplier = 0.5
            elif hour == 15:  # Market close
                volume_multiplier = 1.5
            else:
                volume_multiplier = 1.0
            
            base_volume = int(np.random.lognormal(8, 1))
            volume = int(base_volume * volume_multiplier)
            
            # Process tick through simulator
            events = simulator.process_market_tick(symbol, current_price, volume, timestamp)
            all_events.extend(events)
            
            # Update base price occasionally
            if np.random.random() < 0.1:  # 10% chance
                base_prices[symbol] = current_price * 0.9 + base_prices[symbol] * 0.1
        
        # Print progress
        if i % 100 == 0:
            print(f"  Processed {i} time steps, {len(all_events)} events generated")
    
    print(f"Simulation completed: {len(all_events)} total events")
    
    # Get comprehensive summary
    summary = simulator.get_simulation_summary()
    
    print(f"\n=== Integrated Simulation Summary ===")
    print(f"Market State: {summary['market_state']}")
    print(f"Total Events: {summary['total_events']}")
    print(f"Symbols Tracked: {summary['symbols_tracked']}")
    
    print(f"\nEvent Breakdown:")
    sim_stats = summary['simulation_stats']
    for event_type, count in sim_stats.items():
        if count > 0:
            print(f"  {event_type}: {count}")
    
    # Circuit breaker summary
    if summary['circuit_breaker_stats']:
        cb_stats = summary['circuit_breaker_stats']
        print(f"\nCircuit Breaker Summary:")
        print(f"  Total events: {cb_stats.get('total_events', 0)}")
        print(f"  Stock events: {cb_stats.get('stock_events', 0)}")
        print(f"  Index events: {cb_stats.get('index_events', 0)}")
    
    # Trading halt summary
    if summary['trading_halt_stats']:
        halt_stats = summary['trading_halt_stats']
        print(f"\nTrading Halt Summary:")
        print(f"  Total halts: {halt_stats.get('total_halts', 0)}")
        print(f"  Active halts: {halt_stats.get('active_halts', 0)}")
        print(f"  Average duration: {halt_stats.get('average_duration_minutes', 0):.1f} minutes")
    
    # Dark pool summary
    if summary['dark_pool_stats']:
        print(f"\nDark Pool Summary:")
        for pool_id, pool_stats in summary['dark_pool_stats'].items():
            if pool_stats:
                print(f"  {pool_id}:")
                print(f"    Executions: {pool_stats.get('total_executions', 0)}")
                print(f"    Volume: {pool_stats.get('total_volume', 0):,.0f}")
                print(f"    Block trades: {pool_stats.get('block_trades', 0)}")
    
    # Test current market conditions
    print(f"\n=== Current Market Conditions ===")
    test_time = datetime.now()
    
    for symbol in symbols[:3]:
        can_trade = simulator.can_trade_symbol(symbol, test_time)
        impact = simulator.get_market_impact(symbol, 5000, "buy", test_time)
        liquidity = simulator.get_liquidity_metrics(symbol, test_time)
        
        print(f"{symbol}:")
        print(f"  Tradeable: {can_trade}")
        print(f"  Market impact (5000 shares): {impact:.4f}")
        if liquidity:
            print(f"  Liquidity score: {liquidity.liquidity_score:.3f}")
            print(f"  Regime: {liquidity.regime.value}")
    
    # Export events for analysis
    events_df = simulator.export_events_to_dataframe()
    if not events_df.empty:
        print(f"\n=== Event Analysis ===")
        event_summary = events_df.groupby(['event_type', 'severity']).size().reset_index(name='count')
        print("Event Summary by Type and Severity:")
        print(event_summary.to_string(index=False))
        
        # Show recent high-severity events
        high_severity = events_df[events_df['severity'].isin(['high', 'critical'])]
        if not high_severity.empty:
            print(f"\nHigh Severity Events:")
            recent_high = high_severity.tail(5)[['timestamp', 'event_type', 'affected_symbols', 'description']]
            print(recent_high.to_string(index=False))
    
    return simulator


def main():
    """Main function to run all demonstrations."""
    print("=" * 80)
    print("BACKTEST GENIE - ADVANCED MARKET SIMULATION DEMONSTRATION")
    print("=" * 80)
    
    try:
        # 1. Circuit Breakers
        cb_manager = demonstrate_circuit_breakers()
        
        print("\n" + "=" * 80)
        
        # 2. Trading Halts
        halt_manager = demonstrate_trading_halts()
        
        print("\n" + "=" * 80)
        
        # 3. Liquidity Modeling
        liquidity_model = demonstrate_liquidity_modeling()
        
        print("\n" + "=" * 80)
        
        # 4. Dark Pools
        dark_pool, block_sim, crossing_net = demonstrate_dark_pools()
        
        print("\n" + "=" * 80)
        
        # 5. Corporate Actions
        ca_manager = demonstrate_corporate_actions()
        
        print("\n" + "=" * 80)
        
        # 6. Integrated Simulation
        simulator = demonstrate_integrated_simulation()
        
        print("\n" + "=" * 80)
        print("ALL DEMONSTRATIONS COMPLETED SUCCESSFULLY!")
        print("=" * 80)
        
        # Summary of capabilities
        print(f"\nADVANCED MARKET SIMULATION CAPABILITIES DEMONSTRATED:")
        print(f"• Circuit Breakers: ✓ Stock and index level with NSE/BSE rules")
        print(f"• Trading Halts: ✓ News, volatility, regulatory, and technical halts")
        print(f"• Liquidity Modeling: ✓ Historical patterns and market impact functions")
        print(f"• Dark Pools: ✓ Institutional crossing, block deals, and matching algorithms")
        print(f"• Corporate Actions: ✓ Splits, bonuses, dividends with portfolio adjustments")
        print(f"• Market Stress: ✓ Crisis simulation and liquidity drought modeling")
        print(f"• Integration: ✓ All components working together in unified simulation")
        
        print(f"\nKEY FEATURES:")
        print(f"• Realistic market microstructure with order book dynamics")
        print(f"• Professional-grade risk management with circuit breakers")
        print(f"• Institutional trading simulation with dark pools")
        print(f"• Complete corporate action lifecycle management")
        print(f"• Market stress testing and crisis simulation")
        print(f"• Comprehensive event logging and analysis")
        
    except Exception as e:
        logger.error(f"Error in demonstration: {e}")
        raise


if __name__ == "__main__":
    main()