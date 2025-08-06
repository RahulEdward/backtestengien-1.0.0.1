# backtest_genie/core/engine.py

from typing import Dict, List, Optional, Union, Callable
from datetime import datetime
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from enum import Enum
import logging
from collections import defaultdict

logger = logging.getLogger(__name__)


class OrderType(Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(Enum):
    PENDING = "pending"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


@dataclass
class Order:
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    timestamp: Optional[datetime] = None
    order_id: Optional[str] = None
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: float = 0.0
    filled_price: float = 0.0
    commission: float = 0.0


@dataclass
class Position:
    symbol: str
    quantity: float
    entry_price: float
    current_price: float
    entry_time: datetime
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    
    @property
    def market_value(self) -> float:
        return self.quantity * self.current_price
    
    @property
    def cost_basis(self) -> float:
        return self.quantity * self.entry_price
    
    def update_price(self, price: float):
        self.current_price = price
        if self.quantity > 0:
            self.unrealized_pnl = (price - self.entry_price) * self.quantity
        else:
            self.unrealized_pnl = (self.entry_price - price) * abs(self.quantity)


@dataclass
class Portfolio:
    initial_capital: float
    cash: float
    positions: Dict[str, Position] = field(default_factory=dict)
    closed_positions: List[Position] = field(default_factory=list)
    orders: List[Order] = field(default_factory=list)
    trades: List[Dict] = field(default_factory=list)
    
    @property
    def market_value(self) -> float:
        return sum(pos.market_value for pos in self.positions.values())
    
    @property
    def total_value(self) -> float:
        return self.cash + self.market_value
    
    @property
    def returns(self) -> float:
        return (self.total_value - self.initial_capital) / self.initial_capital
    
    @property
    def unrealized_pnl(self) -> float:
        return sum(pos.unrealized_pnl for pos in self.positions.values())
    
    @property
    def realized_pnl(self) -> float:
        return sum(trade.get('pnl', 0) for trade in self.trades)


@dataclass
class BacktestConfig:
    initial_capital: float = 100000.0
    commission: float = 0.001  # 0.1%
    slippage: float = 0.0001   # 0.01%
    min_commission: float = 1.0
    enable_shorting: bool = True
    margin_requirement: float = 0.5
    use_adjusted_close: bool = True
    fill_at_open: bool = False
    fill_at_close: bool = True


class BacktestEngine:
    """Core backtesting engine for running strategy simulations"""
    
    def __init__(self, config: BacktestConfig = None):
        self.config = config or BacktestConfig()
        self.portfolio = None
        self.data = None
        self.strategy = None
        self.current_datetime = None
        self.performance_metrics = {}
        self.equity_curve = []
        self.order_history = []
        self.trade_history = []
        
    def run(self, 
            strategy,
            data: pd.DataFrame,
            start_date: Optional[str] = None,
            end_date: Optional[str] = None) -> Dict:
        """
        Run backtest simulation
        
        Args:
            strategy: Strategy instance with generate_signals method
            data: DataFrame with OHLCV data (index: datetime, columns: open, high, low, close, volume)
            start_date: Start date for backtest
            end_date: End date for backtest
            
        Returns:
            Dictionary containing backtest results and metrics
        """
        logger.info("Starting backtest simulation...")
        
        # Initialize portfolio
        self.portfolio = Portfolio(
            initial_capital=self.config.initial_capital,
            cash=self.config.initial_capital
        )
        
        # Prepare data
        self.data = self._prepare_data(data, start_date, end_date)
        self.strategy = strategy
        
        # Generate signals
        logger.info("Generating trading signals...")
        signals = strategy.generate_signals(self.data)
        
        # Main simulation loop
        logger.info("Running simulation loop...")
        for idx, (timestamp, row) in enumerate(self.data.iterrows()):
            self.current_datetime = timestamp
            
            # Update portfolio with current prices
            self._update_portfolio_prices(row)
            
            # Process pending orders
            self._process_pending_orders(row)
            
            # Get signal for current bar
            if timestamp in signals.index:
                signal = signals.loc[timestamp]
                self._process_signal(signal, row)
            
            # Record equity curve
            self.equity_curve.append({
                'datetime': timestamp,
                'total_value': self.portfolio.total_value,
                'cash': self.portfolio.cash,
                'market_value': self.portfolio.market_value,
                'unrealized_pnl': self.portfolio.unrealized_pnl,
                'realized_pnl': self.portfolio.realized_pnl
            })
        
        # Calculate performance metrics
        results = self._calculate_performance_metrics()
        
        logger.info("Backtest completed successfully")
        return results
    
    def _prepare_data(self, data: pd.DataFrame, start_date: str, end_date: str) -> pd.DataFrame:
        """Prepare and validate data for backtesting"""
        df = data.copy()
        
        # Ensure datetime index
        if not isinstance(df.index, pd.DatetimeIndex):
            df.index = pd.to_datetime(df.index)
        
        # Filter by date range
        if start_date:
            df = df[df.index >= start_date]
        if end_date:
            df = df[df.index <= end_date]
        
        # Validate required columns
        required_columns = ['open', 'high', 'low', 'close', 'volume']
        if not all(col in df.columns for col in required_columns):
            raise ValueError(f"Data must contain columns: {required_columns}")
        
        # Sort by date
        df = df.sort_index()
        
        return df
    
    def _update_portfolio_prices(self, row):
        """Update current prices for all positions"""
        for symbol, position in self.portfolio.positions.items():
            # In single-asset backtesting, we use the current row's close price
            position.update_price(row['close'])
    
    def _process_pending_orders(self, row):
        """Process all pending orders"""
        filled_orders = []
        
        for order in self.portfolio.orders:
            if order.status != OrderStatus.PENDING:
                continue
                
            fill_price = None
            
            # Determine fill price based on order type
            if order.order_type == OrderType.MARKET:
                fill_price = row['open'] if self.config.fill_at_open else row['close']
                
            elif order.order_type == OrderType.LIMIT:
                if order.side == OrderSide.BUY and row['low'] <= order.price:
                    fill_price = order.price
                elif order.side == OrderSide.SELL and row['high'] >= order.price:
                    fill_price = order.price
                    
            elif order.order_type == OrderType.STOP:
                if order.side == OrderSide.BUY and row['high'] >= order.stop_price:
                    fill_price = max(order.stop_price, row['open'])
                elif order.side == OrderSide.SELL and row['low'] <= order.stop_price:
                    fill_price = min(order.stop_price, row['open'])
            
            # Fill order if conditions met
            if fill_price:
                self._fill_order(order, fill_price)
                filled_orders.append(order)
        
        # Remove filled orders from pending list
        for order in filled_orders:
            self.portfolio.orders.remove(order)
    
    def _fill_order(self, order: Order, fill_price: float):
        """Execute order at specified price"""
        # Apply slippage
        slippage = fill_price * self.config.slippage
        if order.side == OrderSide.BUY:
            fill_price += slippage
        else:
            fill_price -= slippage
        
        # Calculate commission
        commission = max(
            fill_price * order.quantity * self.config.commission,
            self.config.min_commission
        )
        
        # Update order
        order.status = OrderStatus.FILLED
        order.filled_price = fill_price
        order.filled_quantity = order.quantity
        order.commission = commission
        
        # Update portfolio
        if order.side == OrderSide.BUY:
            # Buy order - deduct cash
            total_cost = fill_price * order.quantity + commission
            if total_cost > self.portfolio.cash:
                # Insufficient funds
                order.status = OrderStatus.REJECTED
                logger.warning(f"Order rejected: Insufficient funds. Required: {total_cost}, Available: {self.portfolio.cash}")
                return
            
            self.portfolio.cash -= total_cost
            
            # Add or update position
            if order.symbol in self.portfolio.positions:
                position = self.portfolio.positions[order.symbol]
                # Average up/down
                total_quantity = position.quantity + order.quantity
                position.entry_price = (position.cost_basis + fill_price * order.quantity) / total_quantity
                position.quantity = total_quantity
            else:
                # New position
                self.portfolio.positions[order.symbol] = Position(
                    symbol=order.symbol,
                    quantity=order.quantity,
                    entry_price=fill_price,
                    current_price=fill_price,
                    entry_time=self.current_datetime
                )
        
        else:  # SELL order
            if order.symbol not in self.portfolio.positions:
                if not self.config.enable_shorting:
                    order.status = OrderStatus.REJECTED
                    logger.warning("Order rejected: Short selling not enabled")
                    return
                
                # Short position
                self.portfolio.positions[order.symbol] = Position(
                    symbol=order.symbol,
                    quantity=-order.quantity,
                    entry_price=fill_price,
                    current_price=fill_price,
                    entry_time=self.current_datetime
                )
                self.portfolio.cash += fill_price * order.quantity - commission
            else:
                position = self.portfolio.positions[order.symbol]
                
                if position.quantity >= order.quantity:
                    # Closing or reducing long position
                    pnl = (fill_price - position.entry_price) * order.quantity - commission
                    position.quantity -= order.quantity
                    position.realized_pnl += pnl
                    
                    if position.quantity == 0:
                        # Position closed
                        self.portfolio.closed_positions.append(position)
                        del self.portfolio.positions[order.symbol]
                    
                    self.portfolio.cash += fill_price * order.quantity - commission
                    
                    # Record trade
                    self.portfolio.trades.append({
                        'datetime': self.current_datetime,
                        'symbol': order.symbol,
                        'side': 'sell',
                        'quantity': order.quantity,
                        'price': fill_price,
                        'pnl': pnl,
                        'commission': commission
                    })
                else:
                    # Flipping from long to short
                    if not self.config.enable_shorting:
                        order.status = OrderStatus.REJECTED
                        return
                    
                    # Close long portion
                    long_quantity = position.quantity
                    pnl = (fill_price - position.entry_price) * long_quantity
                    self.portfolio.cash += fill_price * long_quantity
                    
                    # Open short portion
                    short_quantity = order.quantity - long_quantity
                    position.quantity = -short_quantity
                    position.entry_price = fill_price
                    position.realized_pnl += pnl
                    
                    self.portfolio.cash -= commission
        
        # Record order in history
        self.order_history.append(order)
        logger.debug(f"Order filled: {order.side.value} {order.quantity} @ {fill_price}")
    
    def _process_signal(self, signal, row):
        """Process trading signal and create orders"""
        if pd.isna(signal) or signal == 0:
            return
        
        # Get current position
        symbol = self.data.index.name or 'asset'
        current_position = self.portfolio.positions.get(symbol, None)
        current_quantity = current_position.quantity if current_position else 0
        
        # Calculate target position size
        position_size = self.strategy.calculate_position_size(
            signal=signal,
            portfolio=self.portfolio,
            current_price=row['close']
        )
        
        # Calculate order quantity
        order_quantity = position_size - current_quantity
        
        if abs(order_quantity) < 1:  # Minimum order size
            return
        
        # Create order
        if order_quantity > 0:
            order = Order(
                symbol=symbol,
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=abs(order_quantity),
                timestamp=self.current_datetime
            )
        else:
            order = Order(
                symbol=symbol,
                side=OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=abs(order_quantity),
                timestamp=self.current_datetime
            )
        
        self.portfolio.orders.append(order)
    
    def _calculate_performance_metrics(self) -> Dict:
        """Calculate comprehensive performance metrics"""
        equity_df = pd.DataFrame(self.equity_curve)
        equity_df.set_index('datetime', inplace=True)
        
        # Calculate returns
        equity_df['returns'] = equity_df['total_value'].pct_change()
        equity_df['cum_returns'] = (1 + equity_df['returns']).cumprod() - 1
        
        # Basic metrics
        total_return = (self.portfolio.total_value - self.portfolio.initial_capital) / self.portfolio.initial_capital
        
        # Annualized metrics
        days = len(equity_df)
        years = days / 252
        
        if years > 0:
            annualized_return = (1 + total_return) ** (1 / years) - 1
        else:
            annualized_return = 0
        
        # Risk metrics
        daily_returns = equity_df['returns'].dropna()
        
        if len(daily_returns) > 1:
            volatility = daily_returns.std() * np.sqrt(252)
            sharpe_ratio = (annualized_return - 0.02) / volatility if volatility > 0 else 0
            
            # Sortino ratio (downside deviation)
            downside_returns = daily_returns[daily_returns < 0]
            downside_std = downside_returns.std() * np.sqrt(252) if len(downside_returns) > 0 else 0
            sortino_ratio = (annualized_return - 0.02) / downside_std if downside_std > 0 else 0
        else:
            volatility = 0
            sharpe_ratio = 0
            sortino_ratio = 0
        
        # Drawdown analysis
        cum_returns = equity_df['total_value']
        running_max = cum_returns.expanding().max()
        drawdown = (cum_returns - running_max) / running_max
        max_drawdown = drawdown.min()
        
        # Find drawdown periods
        drawdown_start = None
        drawdown_periods = []
        
        for idx, dd in drawdown.items():
            if dd < 0 and drawdown_start is None:
                drawdown_start = idx
            elif dd == 0 and drawdown_start is not None:
                drawdown_periods.append({
                    'start': drawdown_start,
                    'end': idx,
                    'drawdown': drawdown[drawdown_start:idx].min()
                })
                drawdown_start = None
        
        # Trade analysis
        trades = self.portfolio.trades
        num_trades = len(trades)
        
        if num_trades > 0:
            winning_trades = [t for t in trades if t['pnl'] > 0]
            losing_trades = [t for t in trades if t['pnl'] <= 0]
            
            win_rate = len(winning_trades) / num_trades
            avg_win = np.mean([t['pnl'] for t in winning_trades]) if winning_trades else 0
            avg_loss = np.mean([t['pnl'] for t in losing_trades]) if losing_trades else 0
            profit_factor = abs(sum(t['pnl'] for t in winning_trades) / sum(t['pnl'] for t in losing_trades)) if losing_trades else float('inf')
        else:
            win_rate = 0
            avg_win = 0
            avg_loss = 0
            profit_factor = 0
        
        # Compile results
        results = {
            'summary': {
                'total_return': total_return,
                'annualized_return': annualized_return,
                'volatility': volatility,
                'sharpe_ratio': sharpe_ratio,
                'sortino_ratio': sortino_ratio,
                'max_drawdown': max_drawdown,
                'calmar_ratio': annualized_return / abs(max_drawdown) if max_drawdown != 0 else 0,
                'num_trades': num_trades,
                'win_rate': win_rate,
                'profit_factor': profit_factor,
                'avg_win': avg_win,
                'avg_loss': avg_loss,
                'final_portfolio_value': self.portfolio.total_value,
                'total_commission': sum(t.get('commission', 0) for t in trades)
            },
            'equity_curve': equity_df,
            'trades': pd.DataFrame(trades) if trades else pd.DataFrame(),
            'positions': self.portfolio.positions,
            'drawdown_periods': drawdown_periods
        }
        
        return results