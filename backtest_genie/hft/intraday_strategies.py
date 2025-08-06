"""
Intraday and HFT trading strategies.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from enum import Enum
from abc import ABC, abstractmethod
import logging

from .tick_engine import TickData, TickProcessor, TickType
from .market_microstructure import Order, OrderSide, OrderType, MarketMicrostructureSimulator
from .session_handler import TradingSessionHandler, SessionType
from .execution_algos import ExecutionTarget, VWAPExecutor

logger = logging.getLogger(__name__)


class SignalType(Enum):
    """Types of trading signals."""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE_LONG = "close_long"
    CLOSE_SHORT = "close_short"


@dataclass
class TradingSignal:
    """Represents a trading signal."""
    symbol: str
    signal_type: SignalType
    timestamp: datetime
    price: float
    quantity: int
    confidence: float = 0.5  # 0 to 1
    reason: str = ""
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    
    def __post_init__(self):
        if not 0 <= self.confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1")


@dataclass
class Position:
    """Represents a trading position."""
    symbol: str
    side: OrderSide
    quantity: int
    entry_price: float
    entry_time: datetime
    current_price: float = 0.0
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    
    def unrealized_pnl(self) -> float:
        """Calculate unrealized P&L."""
        if self.current_price == 0:
            return 0.0
        
        if self.side == OrderSide.BUY:
            return (self.current_price - self.entry_price) * self.quantity
        else:
            return (self.entry_price - self.current_price) * self.quantity
    
    def update_price(self, new_price: float):
        """Update current price."""
        self.current_price = new_price


class IntradayStrategy(ABC):
    """Base class for intraday trading strategies."""
    
    def __init__(self, symbols: List[str], 
                 tick_processor: TickProcessor,
                 session_handler: TradingSessionHandler,
                 market_simulator: MarketMicrostructureSimulator):
        
        self.symbols = symbols
        self.tick_processor = tick_processor
        self.session_handler = session_handler
        self.market_simulator = market_simulator
        
        self.positions: Dict[str, Position] = {}
        self.signals_history: List[TradingSignal] = []
        self.performance_metrics: Dict[str, float] = {}
        
        # Strategy parameters
        self.max_position_size = 1000
        self.risk_per_trade = 0.02  # 2% risk per trade
        self.max_daily_loss = 0.05  # 5% max daily loss
        
        # State tracking
        self.daily_pnl = 0.0
        self.total_trades = 0
        self.winning_trades = 0
        
    @abstractmethod
    def generate_signal(self, tick: TickData) -> Optional[TradingSignal]:
        """Generate trading signal based on tick data."""
        pass
    
    def process_tick(self, tick: TickData):
        """Process incoming tick data."""
        
        # Update positions
        if tick.symbol in self.positions:
            self.positions[tick.symbol].update_price(tick.price)
        
        # Check for exit conditions
        self._check_exit_conditions(tick)
        
        # Generate new signals
        signal = self.generate_signal(tick)
        if signal:
            self._process_signal(signal)
    
    def _check_exit_conditions(self, tick: TickData):
        """Check if any positions should be closed."""
        
        if tick.symbol not in self.positions:
            return
        
        position = self.positions[tick.symbol]
        
        # Stop loss check
        if position.stop_loss:
            if ((position.side == OrderSide.BUY and tick.price <= position.stop_loss) or
                (position.side == OrderSide.SELL and tick.price >= position.stop_loss)):
                
                self._close_position(position, tick.price, "Stop Loss")
                return
        
        # Take profit check
        if position.take_profit:
            if ((position.side == OrderSide.BUY and tick.price >= position.take_profit) or
                (position.side == OrderSide.SELL and tick.price <= position.take_profit)):
                
                self._close_position(position, tick.price, "Take Profit")
                return
        
        # End of day close
        session_type = self.session_handler.get_session_type(tick.timestamp)
        if session_type == SessionType.REGULAR:
            # Close 15 minutes before market close
            market_close = time(15, 15)  # 3:15 PM
            if tick.timestamp.time() >= market_close:
                self._close_position(position, tick.price, "End of Day")
    
    def _process_signal(self, signal: TradingSignal):
        """Process a trading signal."""
        
        # Risk management checks
        if not self._risk_check(signal):
            return
        
        # Execute signal
        if signal.signal_type in [SignalType.BUY, SignalType.SELL]:
            self._open_position(signal)
        elif signal.signal_type in [SignalType.CLOSE_LONG, SignalType.CLOSE_SHORT]:
            if signal.symbol in self.positions:
                self._close_position(self.positions[signal.symbol], 
                                   signal.price, "Signal Close")
        
        # Record signal
        self.signals_history.append(signal)
    
    def _risk_check(self, signal: TradingSignal) -> bool:
        """Perform risk management checks."""
        
        # Check daily loss limit
        if self.daily_pnl < -self.max_daily_loss:
            logger.warning("Daily loss limit reached")
            return False
        
        # Check if already have position in this symbol
        if signal.symbol in self.positions:
            logger.info(f"Already have position in {signal.symbol}")
            return False
        
        # Check position size
        if signal.quantity > self.max_position_size:
            logger.warning(f"Position size {signal.quantity} exceeds maximum {self.max_position_size}")
            return False
        
        return True
    
    def _open_position(self, signal: TradingSignal):
        """Open a new position."""
        
        side = OrderSide.BUY if signal.signal_type == SignalType.BUY else OrderSide.SELL
        
        # Create order
        order = Order(
            order_id=f"pos_{signal.symbol}_{datetime.now().timestamp()}",
            symbol=signal.symbol,
            side=side,
            order_type=OrderType.MARKET,
            quantity=signal.quantity,
            timestamp=signal.timestamp
        )
        
        # Submit order
        order_id = self.market_simulator.submit_order(order)
        
        # Create position (assuming immediate fill for simplicity)
        position = Position(
            symbol=signal.symbol,
            side=side,
            quantity=signal.quantity,
            entry_price=signal.price,
            entry_time=signal.timestamp,
            current_price=signal.price,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit
        )
        
        self.positions[signal.symbol] = position
        self.total_trades += 1
        
        logger.info(f"Opened {side.value} position in {signal.symbol}: "
                   f"{signal.quantity} @ {signal.price:.2f}")
    
    def _close_position(self, position: Position, exit_price: float, reason: str):
        """Close an existing position."""
        
        # Calculate P&L
        pnl = position.unrealized_pnl()
        self.daily_pnl += pnl
        
        if pnl > 0:
            self.winning_trades += 1
        
        # Create closing order
        close_side = OrderSide.SELL if position.side == OrderSide.BUY else OrderSide.BUY
        
        order = Order(
            order_id=f"close_{position.symbol}_{datetime.now().timestamp()}",
            symbol=position.symbol,
            side=close_side,
            order_type=OrderType.MARKET,
            quantity=position.quantity,
            timestamp=datetime.now()
        )
        
        # Submit order
        order_id = self.market_simulator.submit_order(order)
        
        # Remove position
        del self.positions[position.symbol]
        
        logger.info(f"Closed position in {position.symbol}: "
                   f"P&L = {pnl:.2f}, Reason = {reason}")
    
    def get_performance_summary(self) -> Dict[str, float]:
        """Get performance summary."""
        
        win_rate = self.winning_trades / max(self.total_trades, 1)
        
        return {
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'win_rate': win_rate,
            'daily_pnl': self.daily_pnl,
            'active_positions': len(self.positions),
            'total_signals': len(self.signals_history)
        }


class OpeningRangeBreakout(IntradayStrategy):
    """Opening Range Breakout strategy."""
    
    def __init__(self, symbols: List[str], 
                 tick_processor: TickProcessor,
                 session_handler: TradingSessionHandler,
                 market_simulator: MarketMicrostructureSimulator,
                 opening_range_minutes: int = 15):
        
        super().__init__(symbols, tick_processor, session_handler, market_simulator)
        
        self.opening_range_minutes = opening_range_minutes
        self.opening_ranges: Dict[str, Dict] = {}
        self.breakout_triggered: Dict[str, bool] = {}
        
    def generate_signal(self, tick: TickData) -> Optional[TradingSignal]:
        """Generate signal based on opening range breakout."""
        
        symbol = tick.symbol
        session_type = self.session_handler.get_session_type(tick.timestamp)
        
        # Only trade during regular session
        if session_type != SessionType.REGULAR:
            return None
        
        # Calculate opening range
        if symbol not in self.opening_ranges:
            self._calculate_opening_range(symbol, tick.timestamp)
        
        if symbol not in self.opening_ranges:
            return None
        
        opening_range = self.opening_ranges[symbol]
        
        # Check if we're past the opening range period
        market_open = tick.timestamp.replace(hour=9, minute=15, second=0, microsecond=0)
        if tick.timestamp < market_open + timedelta(minutes=self.opening_range_minutes):
            return None
        
        # Check for breakout
        if symbol not in self.breakout_triggered:
            self.breakout_triggered[symbol] = False
        
        if self.breakout_triggered[symbol]:
            return None
        
        # Bullish breakout
        if tick.price > opening_range['high']:
            self.breakout_triggered[symbol] = True
            
            # Calculate position size and stops
            range_size = opening_range['high'] - opening_range['low']
            stop_loss = opening_range['low']
            take_profit = tick.price + 2 * range_size  # 2:1 risk-reward
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=0.7,
                reason="Bullish Opening Range Breakout",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        # Bearish breakout
        elif tick.price < opening_range['low']:
            self.breakout_triggered[symbol] = True
            
            range_size = opening_range['high'] - opening_range['low']
            stop_loss = opening_range['high']
            take_profit = tick.price - 2 * range_size
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=0.7,
                reason="Bearish Opening Range Breakout",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        return None
    
    def _calculate_opening_range(self, symbol: str, current_time: datetime):
        """Calculate opening range for a symbol."""
        
        market_open = current_time.replace(hour=9, minute=15, second=0, microsecond=0)
        range_end = market_open + timedelta(minutes=self.opening_range_minutes)
        
        # Get OHLCV data for opening range period
        ohlcv_data = self.tick_processor.get_ohlcv_dataframe(
            symbol, market_open, range_end
        )
        
        if not ohlcv_data.empty:
            self.opening_ranges[symbol] = {
                'high': ohlcv_data['high'].max(),
                'low': ohlcv_data['low'].min(),
                'range_size': ohlcv_data['high'].max() - ohlcv_data['low'].min(),
                'volume': ohlcv_data['volume'].sum()
            }
    
    def _calculate_position_size(self, entry_price: float, stop_loss: float) -> int:
        """Calculate position size based on risk management."""
        
        risk_amount = 10000 * self.risk_per_trade  # Assuming 10k capital
        price_risk = abs(entry_price - stop_loss)
        
        if price_risk > 0:
            position_size = int(risk_amount / price_risk)
            return min(position_size, self.max_position_size)
        
        return 100  # Default size


class VWAPMeanReversion(IntradayStrategy):
    """VWAP Mean Reversion strategy."""
    
    def __init__(self, symbols: List[str], 
                 tick_processor: TickProcessor,
                 session_handler: TradingSessionHandler,
                 market_simulator: MarketMicrostructureSimulator,
                 vwap_period_minutes: int = 30,
                 deviation_threshold: float = 0.005):
        
        super().__init__(symbols, tick_processor, session_handler, market_simulator)
        
        self.vwap_period_minutes = vwap_period_minutes
        self.deviation_threshold = deviation_threshold  # 0.5% deviation threshold
        
    def generate_signal(self, tick: TickData) -> Optional[TradingSignal]:
        """Generate signal based on VWAP mean reversion."""
        
        symbol = tick.symbol
        session_type = self.session_handler.get_session_type(tick.timestamp)
        
        # Only trade during regular session
        if session_type != SessionType.REGULAR:
            return None
        
        # Calculate VWAP
        end_time = tick.timestamp
        start_time = end_time - timedelta(minutes=self.vwap_period_minutes)
        
        vwap = self.tick_processor.calculate_vwap(symbol, start_time, end_time)
        
        if vwap == 0:
            return None
        
        # Calculate deviation from VWAP
        deviation = (tick.price - vwap) / vwap
        
        # Mean reversion signals
        if deviation > self.deviation_threshold:
            # Price is above VWAP - sell signal
            stop_loss = tick.price * 1.01  # 1% stop loss
            take_profit = vwap  # Target VWAP
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=min(abs(deviation) * 10, 0.9),  # Higher deviation = higher confidence
                reason=f"VWAP Mean Reversion - Price {deviation:.2%} above VWAP",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        elif deviation < -self.deviation_threshold:
            # Price is below VWAP - buy signal
            stop_loss = tick.price * 0.99  # 1% stop loss
            take_profit = vwap  # Target VWAP
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=min(abs(deviation) * 10, 0.9),
                reason=f"VWAP Mean Reversion - Price {deviation:.2%} below VWAP",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        return None
    
    def _calculate_position_size(self, entry_price: float, stop_loss: float) -> int:
        """Calculate position size based on risk management."""
        
        risk_amount = 10000 * self.risk_per_trade
        price_risk = abs(entry_price - stop_loss)
        
        if price_risk > 0:
            position_size = int(risk_amount / price_risk)
            return min(position_size, self.max_position_size)
        
        return 100


class MomentumScalping(IntradayStrategy):
    """High-frequency momentum scalping strategy."""
    
    def __init__(self, symbols: List[str], 
                 tick_processor: TickProcessor,
                 session_handler: TradingSessionHandler,
                 market_simulator: MarketMicrostructureSimulator,
                 momentum_window: int = 10,
                 momentum_threshold: float = 0.001):
        
        super().__init__(symbols, tick_processor, session_handler, market_simulator)
        
        self.momentum_window = momentum_window  # Number of ticks for momentum calculation
        self.momentum_threshold = momentum_threshold  # 0.1% momentum threshold
        self.recent_prices: Dict[str, List[float]] = {}
        
    def generate_signal(self, tick: TickData) -> Optional[TradingSignal]:
        """Generate signal based on short-term momentum."""
        
        symbol = tick.symbol
        session_type = self.session_handler.get_session_type(tick.timestamp)
        
        # Only trade during regular session
        if session_type != SessionType.REGULAR:
            return None
        
        # Update recent prices
        if symbol not in self.recent_prices:
            self.recent_prices[symbol] = []
        
        self.recent_prices[symbol].append(tick.price)
        
        # Keep only recent prices
        if len(self.recent_prices[symbol]) > self.momentum_window:
            self.recent_prices[symbol] = self.recent_prices[symbol][-self.momentum_window:]
        
        # Need enough data points
        if len(self.recent_prices[symbol]) < self.momentum_window:
            return None
        
        # Calculate momentum
        prices = np.array(self.recent_prices[symbol])
        momentum = (prices[-1] - prices[0]) / prices[0]
        
        # Calculate recent volatility for position sizing
        returns = np.diff(prices) / prices[:-1]
        volatility = np.std(returns) if len(returns) > 1 else 0.01
        
        # Momentum signals
        if momentum > self.momentum_threshold:
            # Positive momentum - buy signal
            stop_loss = tick.price * (1 - 2 * volatility)
            take_profit = tick.price * (1 + 3 * volatility)  # 1.5:1 risk-reward
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.BUY,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=min(momentum * 100, 0.8),
                reason=f"Positive Momentum {momentum:.3%}",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        elif momentum < -self.momentum_threshold:
            # Negative momentum - sell signal
            stop_loss = tick.price * (1 + 2 * volatility)
            take_profit = tick.price * (1 - 3 * volatility)
            
            quantity = self._calculate_position_size(tick.price, stop_loss)
            
            return TradingSignal(
                symbol=symbol,
                signal_type=SignalType.SELL,
                timestamp=tick.timestamp,
                price=tick.price,
                quantity=quantity,
                confidence=min(abs(momentum) * 100, 0.8),
                reason=f"Negative Momentum {momentum:.3%}",
                stop_loss=stop_loss,
                take_profit=take_profit
            )
        
        return None
    
    def _calculate_position_size(self, entry_price: float, stop_loss: float) -> int:
        """Calculate position size based on volatility-adjusted risk."""
        
        risk_amount = 10000 * self.risk_per_trade
        price_risk = abs(entry_price - stop_loss)
        
        if price_risk > 0:
            position_size = int(risk_amount / price_risk)
            return min(position_size, self.max_position_size)
        
        return 50  # Smaller default size for scalping


class PairsTradingHFT(IntradayStrategy):
    """High-frequency pairs trading strategy."""
    
    def __init__(self, symbol_pairs: List[Tuple[str, str]], 
                 tick_processor: TickProcessor,
                 session_handler: TradingSessionHandler,
                 market_simulator: MarketMicrostructureSimulator,
                 lookback_window: int = 50,
                 entry_threshold: float = 2.0,
                 exit_threshold: float = 0.5):
        
        # Flatten symbol pairs for parent class
        symbols = list(set([s for pair in symbol_pairs for s in pair]))
        super().__init__(symbols, tick_processor, session_handler, market_simulator)
        
        self.symbol_pairs = symbol_pairs
        self.lookback_window = lookback_window
        self.entry_threshold = entry_threshold  # Z-score threshold for entry
        self.exit_threshold = exit_threshold    # Z-score threshold for exit
        
        self.price_ratios: Dict[Tuple[str, str], List[float]] = {}
        self.pair_positions: Dict[Tuple[str, str], Dict] = {}
        
    def generate_signal(self, tick: TickData) -> Optional[TradingSignal]:
        """Generate pairs trading signals."""
        
        symbol = tick.symbol
        session_type = self.session_handler.get_session_type(tick.timestamp)
        
        if session_type != SessionType.REGULAR:
            return None
        
        # Find pairs containing this symbol
        relevant_pairs = [pair for pair in self.symbol_pairs 
                         if symbol in pair]
        
        signals = []
        
        for pair in relevant_pairs:
            signal = self._check_pair_signal(pair, tick)
            if signal:
                signals.append(signal)
        
        # Return first signal (in practice, might prioritize)
        return signals[0] if signals else None
    
    def _check_pair_signal(self, pair: Tuple[str, str], tick: TickData) -> Optional[TradingSignal]:
        """Check for pairs trading signal."""
        
        symbol1, symbol2 = pair
        
        # Get current prices for both symbols
        if tick.symbol == symbol1:
            price1 = tick.price
            # Get latest price for symbol2 from tick buffer
            symbol2_ticks = [t for t in self.tick_processor.tick_buffer 
                           if t.symbol == symbol2 and t.tick_type == TickType.TRADE]
            if not symbol2_ticks:
                return None
            price2 = symbol2_ticks[-1].price
        else:
            price2 = tick.price
            symbol1_ticks = [t for t in self.tick_processor.tick_buffer 
                           if t.symbol == symbol1 and t.tick_type == TickType.TRADE]
            if not symbol1_ticks:
                return None
            price1 = symbol1_ticks[-1].price
        
        # Calculate price ratio
        ratio = price1 / price2
        
        # Update ratio history
        if pair not in self.price_ratios:
            self.price_ratios[pair] = []
        
        self.price_ratios[pair].append(ratio)
        
        # Keep only recent ratios
        if len(self.price_ratios[pair]) > self.lookback_window:
            self.price_ratios[pair] = self.price_ratios[pair][-self.lookback_window:]
        
        # Need enough history
        if len(self.price_ratios[pair]) < self.lookback_window:
            return None
        
        # Calculate z-score
        ratios = np.array(self.price_ratios[pair])
        mean_ratio = np.mean(ratios)
        std_ratio = np.std(ratios)
        
        if std_ratio == 0:
            return None
        
        z_score = (ratio - mean_ratio) / std_ratio
        
        # Check for entry signals
        if pair not in self.pair_positions:
            if z_score > self.entry_threshold:
                # Ratio is high - sell symbol1, buy symbol2
                return TradingSignal(
                    symbol=symbol1,
                    signal_type=SignalType.SELL,
                    timestamp=tick.timestamp,
                    price=price1,
                    quantity=100,
                    confidence=min(abs(z_score) / 5, 0.9),
                    reason=f"Pairs Trade - Z-score {z_score:.2f}"
                )
            
            elif z_score < -self.entry_threshold:
                # Ratio is low - buy symbol1, sell symbol2
                return TradingSignal(
                    symbol=symbol1,
                    signal_type=SignalType.BUY,
                    timestamp=tick.timestamp,
                    price=price1,
                    quantity=100,
                    confidence=min(abs(z_score) / 5, 0.9),
                    reason=f"Pairs Trade - Z-score {z_score:.2f}"
                )
        
        # Check for exit signals
        else:
            if abs(z_score) < self.exit_threshold:
                # Close pairs position
                return TradingSignal(
                    symbol=tick.symbol,
                    signal_type=SignalType.CLOSE_LONG if tick.symbol in self.positions 
                              and self.positions[tick.symbol].side == OrderSide.BUY 
                              else SignalType.CLOSE_SHORT,
                    timestamp=tick.timestamp,
                    price=tick.price,
                    quantity=100,
                    confidence=0.8,
                    reason=f"Pairs Trade Exit - Z-score {z_score:.2f}"
                )
        
        return None


# Example usage and testing
if __name__ == "__main__":
    from .tick_engine import TickDataGenerator, TickEngine, TickProcessor
    from .market_microstructure import MarketMicrostructureSimulator
    from .session_handler import TradingSessionHandler
    
    # Create components
    symbols = ["RELIANCE", "TCS"]
    tick_processor = TickProcessor()
    session_handler = TradingSessionHandler()
    market_simulator = MarketMicrostructureSimulator(symbols)
    
    # Create strategies
    orb_strategy = OpeningRangeBreakout(
        symbols, tick_processor, session_handler, market_simulator
    )
    
    vwap_strategy = VWAPMeanReversion(
        symbols, tick_processor, session_handler, market_simulator
    )
    
    momentum_strategy = MomentumScalping(
        symbols, tick_processor, session_handler, market_simulator
    )
    
    # Generate sample data
    start_time = datetime.now().replace(hour=9, minute=15, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=2)
    
    generator = TickDataGenerator()
    
    strategies = [orb_strategy, vwap_strategy, momentum_strategy]
    
    for symbol in symbols:
        ticks = generator.generate_random_ticks(symbol, start_time, end_time, 
                                              2500.0 if symbol == "RELIANCE" else 3500.0)
        
        print(f"Processing {len(ticks)} ticks for {symbol}")
        
        for tick in ticks[:200]:  # Process first 200 ticks
            tick_processor.add_tick(tick)
            
            # Test each strategy
            for strategy in strategies:
                strategy.process_tick(tick)
    
    # Print performance summaries
    print("\n" + "="*60)
    for i, strategy in enumerate(strategies):
        print(f"\n{strategy.__class__.__name__} Performance:")
        summary = strategy.get_performance_summary()
        for key, value in summary.items():
            print(f"  {key}: {value}")
        
        print(f"  Recent signals: {len(strategy.signals_history[-5:])}")
        for signal in strategy.signals_history[-3:]:
            print(f"    {signal.timestamp.strftime('%H:%M:%S')} - "
                  f"{signal.signal_type.value} {signal.symbol} @ {signal.price:.2f} "
                  f"({signal.reason})")
    
    # Test pairs trading
    print(f"\n{'='*60}")
    print("Testing Pairs Trading Strategy")
    
    pairs_strategy = PairsTradingHFT(
        [("RELIANCE", "TCS")], tick_processor, session_handler, market_simulator
    )
    
    # Generate correlated data for pairs trading
    reliance_ticks = generator.generate_random_ticks("RELIANCE", start_time, 
                                                   start_time + timedelta(minutes=30), 2500.0)
    tcs_ticks = generator.generate_random_ticks("TCS", start_time, 
                                              start_time + timedelta(minutes=30), 3500.0)
    
    # Interleave ticks
    all_ticks = sorted(reliance_ticks[:50] + tcs_ticks[:50], key=lambda x: x.timestamp)
    
    for tick in all_ticks:
        tick_processor.add_tick(tick)
        pairs_strategy.process_tick(tick)
    
    pairs_summary = pairs_strategy.get_performance_summary()
    print("Pairs Trading Performance:")
    for key, value in pairs_summary.items():
        print(f"  {key}: {value}")
    
    print(f"  Pairs signals: {len(pairs_strategy.signals_history)}")
    for signal in pairs_strategy.signals_history:
        print(f"    {signal.timestamp.strftime('%H:%M:%S')} - "
              f"{signal.signal_type.value} {signal.symbol} @ {signal.price:.2f} "
              f"({signal.reason})")