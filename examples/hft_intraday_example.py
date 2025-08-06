"""
Comprehensive HFT and Intraday Trading Example with Backtest Genie.
Demonstrates tick-by-tick processing, market microstructure, execution algorithms, and intraday strategies.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta, time
import logging
import asyncio

# Import Backtest Genie HFT modules
from backtest_genie.hft import (
    TickEngine, TickData, TickType, TickDataGenerator, OrderBook,
    MarketMicrostructureSimulator, Order, OrderSide, OrderType,
    VWAPExecutor, TWAPExecutor, POVExecutor, ExecutionTarget,
    TradingSessionHandler, SessionType, PreMarketHandler, PostMarketHandler,
    OpeningRangeBreakout, VWAPMeanReversion, MomentumScalping, PairsTradingHFT
)

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def demonstrate_tick_processing():
    """Demonstrate tick-by-tick data processing."""
    logger.info("=== Tick Processing Demonstration ===")
    
    # Create tick engine
    symbols = ["RELIANCE", "TCS", "INFY"]
    engine = TickEngine(symbols)
    
    # Generate sample tick data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(minutes=30)
    
    generator = TickDataGenerator()
    all_ticks = []
    
    for symbol in symbols:
        base_price = {"RELIANCE": 2500, "TCS": 3500, "INFY": 1800}[symbol]
        ticks = generator.generate_random_ticks(symbol, start_time, end_time, base_price)
        all_ticks.extend(ticks)
    
    # Add order book ticks
    for symbol in symbols:
        base_price = {"RELIANCE": 2500, "TCS": 3500, "INFY": 1800}[symbol]
        ob_ticks = generator.generate_order_book_ticks(symbol, start_time, 
                                                      start_time + timedelta(minutes=15), base_price)
        all_ticks.extend(ob_ticks)
    
    # Sort all ticks by timestamp
    all_ticks.sort(key=lambda x: x.timestamp)
    
    print(f"Generated {len(all_ticks)} ticks across {len(symbols)} symbols")
    
    # Add callback to monitor processing
    processed_count = 0
    def tick_callback(tick):
        nonlocal processed_count
        processed_count += 1
        if processed_count % 1000 == 0:
            indicators = engine.calculate_indicators(tick.symbol)
            print(f"Processed {processed_count} ticks - {tick.symbol}: "
                  f"VWAP={indicators.get('vwap', 0):.2f}, "
                  f"Volatility={indicators.get('volatility', 0):.4f}")
    
    engine.add_tick_callback(tick_callback)
    
    # Process ticks
    print("Processing tick stream...")
    engine.process_tick_stream(all_ticks[:5000])  # Process first 5000 ticks
    
    # Get results
    for symbol in symbols:
        ohlcv = engine.get_ohlcv_data(symbol)
        best_bid, best_ask = engine.get_best_prices(symbol)
        
        print(f"\n{symbol} Results:")
        print(f"  OHLCV bars generated: {len(ohlcv)}")
        print(f"  Best Bid/Ask: {best_bid}/{best_ask}")
        if not ohlcv.empty:
            print(f"  Price range: {ohlcv['low'].min():.2f} - {ohlcv['high'].max():.2f}")
            print(f"  Total volume: {ohlcv['volume'].sum():,}")
    
    return engine


def demonstrate_market_microstructure():
    """Demonstrate market microstructure simulation."""
    logger.info("=== Market Microstructure Demonstration ===")
    
    # Create simulator
    simulator = MarketMicrostructureSimulator(["RELIANCE"])
    
    # Create some test orders
    test_orders = [
        Order(
            order_id="test_buy_1",
            symbol="RELIANCE",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=100,
            price=2499.50,
            timestamp=datetime.now()
        ),
        Order(
            order_id="test_sell_1",
            symbol="RELIANCE",
            side=OrderSide.SELL,
            order_type=OrderType.LIMIT,
            quantity=150,
            price=2500.50,
            timestamp=datetime.now()
        ),
        Order(
            order_id="test_market_1",
            symbol="RELIANCE",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=50,
            timestamp=datetime.now()
        )
    ]
    
    # Submit orders
    for order in test_orders:
        order_id = simulator.submit_order(order)
        print(f"Submitted order {order_id}: {order.side.value} {order.quantity} @ {order.price}")
    
    # Generate market data and simulate interactions
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, 
                                          start_time + timedelta(minutes=10), 2500.0)
    
    # Create order book for market depth
    order_book = OrderBook("RELIANCE")
    
    print(f"\nProcessing {len(ticks)} market ticks...")
    for i, tick in enumerate(ticks[:100]):
        # Update order book
        if tick.tick_type == TickType.BID:
            order_book.update_bid(tick.price, tick.quantity)
        elif tick.tick_type == TickType.ASK:
            order_book.update_ask(tick.price, tick.quantity)
        
        # Get market depth
        market_depth = order_book.get_market_depth(tick.timestamp)
        
        # Process with simulator
        simulator.process_market_tick(tick, market_depth)
        
        if i % 20 == 0:
            stats = simulator.get_statistics()
            print(f"  Tick {i}: Active orders={stats['active_orders']}, "
                  f"Fills={stats['total_fills']}, Fill rate={stats['fill_rate']:.2%}")
    
    # Final statistics
    final_stats = simulator.get_statistics()
    print(f"\nFinal Microstructure Statistics:")
    for key, value in final_stats.items():
        print(f"  {key}: {value}")
    
    # Get fill history
    fills = simulator.get_fill_history()
    print(f"\nFill History ({len(fills)} fills):")
    for fill in fills[-3:]:  # Show last 3 fills
        print(f"  {fill['timestamp'].strftime('%H:%M:%S')} - "
              f"Order {fill['order_id']}: {fill['fill_details']}")
    
    return simulator


def demonstrate_execution_algorithms():
    """Demonstrate execution algorithms."""
    logger.info("=== Execution Algorithms Demonstration ===")
    
    # Create components
    from backtest_genie.hft.tick_engine import TickProcessor
    
    tick_processor = TickProcessor()
    market_simulator = MarketMicrostructureSimulator(["RELIANCE"])
    
    # Create execution target
    start_time = datetime.now().replace(hour=9, minute=30, second=0, microsecond=0)
    end_time = start_time + timedelta(minutes=60)
    
    target = ExecutionTarget(
        symbol="RELIANCE",
        side=OrderSide.BUY,
        total_quantity=5000,  # 5000 shares
        start_time=start_time,
        end_time=end_time,
        max_participation_rate=0.15,  # 15% max participation
        urgency=0.6
    )
    
    # Test different execution algorithms
    algorithms = {
        'VWAP': VWAPExecutor(target, market_simulator, tick_processor),
        'TWAP': TWAPExecutor(target, market_simulator, tick_processor, slice_interval_minutes=5),
        'POV': POVExecutor(target, market_simulator, tick_processor, target_participation_rate=0.1)
    }
    
    # Generate market data
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, end_time, 2500.0)
    
    print(f"Testing execution algorithms with {len(ticks)} ticks")
    
    for algo_name, executor in algorithms.items():
        print(f"\n--- {algo_name} Execution ---")
        
        # Start execution
        executor.start_execution()
        print(f"Created {len(executor.slices)} execution slices")
        
        # Process some ticks
        for tick in ticks[:200]:  # Process first 200 ticks
            tick_processor.add_tick(tick)
            executor.process_tick(tick)
        
        # Get summary
        summary = executor.get_execution_summary()
        print(f"Execution Summary:")
        for key, value in summary.items():
            if isinstance(value, float):
                print(f"  {key}: {value:.4f}")
            else:
                print(f"  {key}: {value}")
        
        print(f"Execution History: {len(executor.execution_history)} events")
    
    return algorithms


def demonstrate_session_handling():
    """Demonstrate trading session handling."""
    logger.info("=== Session Handling Demonstration ===")
    
    # Create session handler
    session_handler = TradingSessionHandler()
    
    # Add some holidays
    from datetime import date
    session_handler.add_holiday(date(2024, 1, 26))  # Republic Day
    session_handler.add_holiday(date(2024, 8, 15))  # Independence Day
    
    # Test different times
    test_times = [
        datetime(2024, 1, 15, 9, 5),    # Pre-market
        datetime(2024, 1, 15, 10, 30),  # Regular session
        datetime(2024, 1, 15, 15, 45),  # Post-market
        datetime(2024, 1, 15, 18, 0),   # Closed
        datetime(2024, 1, 13, 10, 0),   # Weekend
        datetime(2024, 1, 26, 10, 0),   # Holiday
    ]
    
    print("Session Type Detection:")
    for test_time in test_times:
        session = session_handler.get_session_type(test_time)
        is_open = session_handler.is_market_open(test_time)
        print(f"  {test_time.strftime('%Y-%m-%d %H:%M')} -> {session.value} (Open: {is_open})")
    
    # Simulate trading sessions
    print(f"\nSimulating trading sessions...")
    
    # Pre-market handler
    pre_market_handler = PreMarketHandler(session_handler)
    
    # Simulate pre-market activity
    pre_market_start = datetime(2024, 1, 15, 9, 0)
    for i in range(15):  # 15 minutes of pre-market
        timestamp = pre_market_start + timedelta(minutes=i)
        price = 2500 + np.random.normal(0, 2)
        quantity = np.random.randint(100, 1000)
        
        pre_market_handler.process_pre_market_tick("RELIANCE", timestamp, price, quantity)
    
    # Get opening indicators
    opening_indicators = pre_market_handler.calculate_opening_indicators("RELIANCE")
    print(f"\nOpening Indicators for RELIANCE:")
    for key, value in opening_indicators.items():
        print(f"  {key}: {value:.2f}")
    
    # Post-market handler
    post_market_handler = PostMarketHandler(session_handler)
    
    # Simulate post-market activity
    post_market_start = datetime(2024, 1, 15, 15, 40)
    for i in range(20):  # 20 minutes of post-market
        timestamp = post_market_start + timedelta(minutes=i)
        price = 2505 + np.random.normal(0, 1)
        quantity = np.random.randint(50, 500)
        
        post_market_handler.process_post_market_tick("RELIANCE", timestamp, price, quantity)
    
    # Get closing indicators
    closing_indicators = post_market_handler.calculate_closing_indicators("RELIANCE")
    print(f"\nClosing Indicators for RELIANCE:")
    for key, value in closing_indicators.items():
        print(f"  {key}: {value:.2f}")
    
    # Get session summary
    session_summary = session_handler.get_session_summary("RELIANCE", date(2024, 1, 15))
    print(f"\nSession Summary for 2024-01-15:")
    for session_type, stats in session_summary.items():
        print(f"  {session_type.value}: Volume={stats['volume']}, "
              f"VWAP={stats['vwap']:.2f}, Range={stats['low']:.2f}-{stats['high']:.2f}")
    
    return session_handler


def demonstrate_intraday_strategies():
    """Demonstrate intraday trading strategies."""
    logger.info("=== Intraday Strategies Demonstration ===")
    
    # Create components
    from backtest_genie.hft.tick_engine import TickProcessor
    
    symbols = ["RELIANCE", "TCS"]
    tick_processor = TickProcessor()
    session_handler = TradingSessionHandler()
    market_simulator = MarketMicrostructureSimulator(symbols)
    
    # Create strategies
    strategies = {
        'Opening Range Breakout': OpeningRangeBreakout(
            symbols, tick_processor, session_handler, market_simulator, opening_range_minutes=15
        ),
        'VWAP Mean Reversion': VWAPMeanReversion(
            symbols, tick_processor, session_handler, market_simulator, 
            vwap_period_minutes=30, deviation_threshold=0.005
        ),
        'Momentum Scalping': MomentumScalping(
            symbols, tick_processor, session_handler, market_simulator,
            momentum_window=10, momentum_threshold=0.002
        ),
        'Pairs Trading': PairsTradingHFT(
            [("RELIANCE", "TCS")], tick_processor, session_handler, market_simulator,
            lookback_window=50, entry_threshold=2.0
        )
    }
    
    # Generate market data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=2)
    
    generator = TickDataGenerator()
    all_ticks = []
    
    for symbol in symbols:
        base_price = {"RELIANCE": 2500, "TCS": 3500}[symbol]
        ticks = generator.generate_random_ticks(symbol, start_time, end_time, base_price)
        all_ticks.extend(ticks)
    
    # Sort ticks by timestamp
    all_ticks.sort(key=lambda x: x.timestamp)
    
    print(f"Testing {len(strategies)} strategies with {len(all_ticks)} ticks")
    
    # Process ticks through all strategies
    for i, tick in enumerate(all_ticks[:1000]):  # Process first 1000 ticks
        tick_processor.add_tick(tick)
        
        # Update session stats
        session_handler.update_session_stats(tick.symbol, tick.timestamp, tick.price, tick.quantity)
        
        # Process through each strategy
        for strategy_name, strategy in strategies.items():
            strategy.process_tick(tick)
        
        # Print progress
        if i % 200 == 0:
            print(f"Processed {i} ticks...")
    
    # Print strategy performance
    print(f"\n{'='*80}")
    print("STRATEGY PERFORMANCE SUMMARY")
    print(f"{'='*80}")
    
    for strategy_name, strategy in strategies.items():
        print(f"\n--- {strategy_name} ---")
        
        summary = strategy.get_performance_summary()
        for key, value in summary.items():
            if isinstance(value, float):
                print(f"  {key}: {value:.4f}")
            else:
                print(f"  {key}: {value}")
        
        # Show recent signals
        recent_signals = strategy.signals_history[-3:]
        if recent_signals:
            print(f"  Recent Signals:")
            for signal in recent_signals:
                print(f"    {signal.timestamp.strftime('%H:%M:%S')} - "
                      f"{signal.signal_type.value} {signal.symbol} @ {signal.price:.2f} "
                      f"(Confidence: {signal.confidence:.2f}) - {signal.reason}")
        
        # Show active positions
        if strategy.positions:
            print(f"  Active Positions:")
            for symbol, position in strategy.positions.items():
                pnl = position.unrealized_pnl()
                print(f"    {symbol}: {position.side.value} {position.quantity} @ {position.entry_price:.2f} "
                      f"(Current: {position.current_price:.2f}, P&L: {pnl:.2f})")
    
    return strategies


async def demonstrate_async_processing():
    """Demonstrate asynchronous tick processing."""
    logger.info("=== Asynchronous Processing Demonstration ===")
    
    # Create tick engine
    engine = TickEngine(["RELIANCE"])
    
    # Generate sample data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(minutes=15)
    
    generator = TickDataGenerator()
    ticks = generator.generate_random_ticks("RELIANCE", start_time, end_time, 2500.0, tick_frequency=100)
    
    print(f"Processing {len(ticks)} ticks asynchronously...")
    
    # Add async callback
    processed_count = 0
    async def async_callback(tick):
        nonlocal processed_count
        processed_count += 1
        if processed_count % 500 == 0:
            print(f"Async processed {processed_count} ticks")
            await asyncio.sleep(0.001)  # Simulate async work
    
    # Process asynchronously
    start_time_proc = datetime.now()
    await engine.process_tick_stream_async(ticks)
    end_time_proc = datetime.now()
    
    processing_time = (end_time_proc - start_time_proc).total_seconds()
    print(f"Processed {len(ticks)} ticks in {processing_time:.3f} seconds")
    print(f"Processing rate: {len(ticks)/processing_time:.0f} ticks/second")
    
    # Get final results
    ohlcv = engine.get_ohlcv_data("RELIANCE")
    print(f"Generated {len(ohlcv)} OHLCV bars")
    
    return engine


def main():
    """Main function to run all demonstrations."""
    print("=" * 80)
    print("BACKTEST GENIE - HFT & INTRADAY TRADING DEMONSTRATION")
    print("=" * 80)
    
    try:
        # 1. Tick Processing
        tick_engine = demonstrate_tick_processing()
        
        print("\n" + "=" * 80)
        
        # 2. Market Microstructure
        microstructure_sim = demonstrate_market_microstructure()
        
        print("\n" + "=" * 80)
        
        # 3. Execution Algorithms
        execution_algos = demonstrate_execution_algorithms()
        
        print("\n" + "=" * 80)
        
        # 4. Session Handling
        session_handler = demonstrate_session_handling()
        
        print("\n" + "=" * 80)
        
        # 5. Intraday Strategies
        strategies = demonstrate_intraday_strategies()
        
        print("\n" + "=" * 80)
        
        # 6. Async Processing
        print("Running async processing demonstration...")
        asyncio.run(demonstrate_async_processing())
        
        print("\n" + "=" * 80)
        print("ALL DEMONSTRATIONS COMPLETED SUCCESSFULLY!")
        print("=" * 80)
        
        # Summary statistics
        print("\nSUMMARY STATISTICS:")
        print(f"• Tick processing: ✓ Multi-symbol real-time processing")
        print(f"• Market microstructure: ✓ Order book dynamics and partial fills")
        print(f"• Execution algorithms: ✓ VWAP, TWAP, POV implementations")
        print(f"• Session handling: ✓ Pre-market, regular, post-market sessions")
        print(f"• Intraday strategies: ✓ ORB, VWAP reversion, momentum, pairs trading")
        print(f"• Async processing: ✓ High-frequency tick processing")
        
        print(f"\nKEY FEATURES DEMONSTRATED:")
        print(f"• Tick-by-tick data processing at microsecond precision")
        print(f"• Realistic order book dynamics with queue position modeling")
        print(f"• Professional execution algorithms with market impact")
        print(f"• Complete session lifecycle management")
        print(f"• Multiple intraday strategy implementations")
        print(f"• Asynchronous processing for high-frequency scenarios")
        
    except Exception as e:
        logger.error(f"Error in demonstration: {e}")
        raise


if __name__ == "__main__":
    main()