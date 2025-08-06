# backtest_genie/brokers/paper_trading.py

import asyncio
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import logging
import uuid
import json
from dataclasses import asdict

from .base import (
    BaseBroker, BrokerConfig, OrderStatus, OrderType, OrderSide,
    ProductType, ExchangeType, Instrument, Quote, OrderResponse,
    Position, Portfolio
)

logger = logging.getLogger(__name__)


class PaperOrder:
    """Paper trading order representation"""
    
    def __init__(self, order_id: str, symbol: str, exchange: ExchangeType,
                 side: OrderSide, quantity: int, order_type: OrderType,
                 price: Optional[float] = None, trigger_price: Optional[float] = None,
                 product: ProductType = ProductType.MIS, validity: str = "DAY",
                 timestamp: Optional[datetime] = None):
        
        self.order_id = order_id
        self.symbol = symbol
        self.exchange = exchange
        self.side = side
        self.quantity = quantity
        self.order_type = order_type
        self.price = price
        self.trigger_price = trigger_price
        self.product = product
        self.validity = validity
        self.timestamp = timestamp or datetime.now()
        
        self.status = OrderStatus.PENDING
        self.filled_quantity = 0
        self.average_price = 0.0
        self.last_activity_time = self.timestamp
        self.rejection_reason = None
        
        # For partial fills
        self.fills = []
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'order_id': self.order_id,
            'symbol': self.symbol,
            'exchange': self.exchange.value,
            'side': self.side.value,
            'quantity': self.quantity,
            'order_type': self.order_type.value,
            'price': self.price,
            'trigger_price': self.trigger_price,
            'product': self.product.value,
            'validity': self.validity,
            'timestamp': self.timestamp.isoformat(),
            'status': self.status.value,
            'filled_quantity': self.filled_quantity,
            'average_price': self.average_price,
            'last_activity_time': self.last_activity_time.isoformat(),
            'rejection_reason': self.rejection_reason
        }


class PaperTradingBroker(BaseBroker):
    """Paper trading broker for backtesting and simulation"""
    
    def __init__(self, config: BrokerConfig):
        super().__init__(config)
        
        # Paper trading state
        self.cash_balance = config.initial_capital
        self.initial_capital = config.initial_capital
        self.positions = {}  # symbol -> Position
        self.orders = {}  # order_id -> PaperOrder
        self.order_history = []
        self.trade_history = []
        
        # Market data simulation
        self.current_quotes = {}
        self.market_data_source = None
        
        # Execution settings
        self.slippage_bps = 5  # 5 basis points slippage
        self.latency_ms = 50  # 50ms execution latency
        self.fill_probability = 0.95  # 95% fill probability
        
        # Trading hours
        self.market_open_time = "09:15"
        self.market_close_time = "15:30"
        
        # Performance tracking
        self.total_trades = 0
        self.winning_trades = 0
        self.total_pnl = 0.0
        self.max_drawdown = 0.0
        self.peak_portfolio_value = config.initial_capital
        
        logger.info(f"Initialized paper trading broker with {config.initial_capital:,.2f} capital")
    
    async def connect(self) -> bool:
        """Connect to paper trading system"""
        try:
            self.is_connected = True
            logger.info("Connected to paper trading system")
            
            # Start order processing loop
            asyncio.create_task(self._process_orders_loop())
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to paper trading system: {e}")
            return False
    
    async def disconnect(self) -> bool:
        """Disconnect from paper trading system"""
        try:
            self.is_connected = False
            logger.info("Disconnected from paper trading system")
            return True
            
        except Exception as e:
            logger.error(f"Error disconnecting from paper trading system: {e}")
            return False
    
    async def authenticate(self) -> bool:
        """Authenticate (always succeeds for paper trading)"""
        return True
    
    async def get_instruments(self, exchange: Optional[ExchangeType] = None) -> List[Instrument]:
        """Get list of tradeable instruments (mock data)"""
        # Return common Indian stocks for demo
        instruments = [
            Instrument("RELIANCE", ExchangeType.NSE, lot_size=1),
            Instrument("TCS", ExchangeType.NSE, lot_size=1),
            Instrument("HDFCBANK", ExchangeType.NSE, lot_size=1),
            Instrument("INFY", ExchangeType.NSE, lot_size=1),
            Instrument("HINDUNILVR", ExchangeType.NSE, lot_size=1),
            Instrument("ICICIBANK", ExchangeType.NSE, lot_size=1),
            Instrument("KOTAKBANK", ExchangeType.NSE, lot_size=1),
            Instrument("BHARTIARTL", ExchangeType.NSE, lot_size=1),
            Instrument("ITC", ExchangeType.NSE, lot_size=1),
            Instrument("SBIN", ExchangeType.NSE, lot_size=1),
        ]
        
        if exchange:
            instruments = [inst for inst in instruments if inst.exchange == exchange]
        
        return instruments
    
    async def get_quote(self, symbol: str, exchange: ExchangeType) -> Quote:
        """Get real-time quote (simulated)"""
        try:
            # If we have cached quote, return it
            key = f"{exchange.value}:{symbol}"
            if key in self.current_quotes:
                return self.current_quotes[key]
            
            # Generate mock quote
            base_price = self._get_base_price(symbol)
            
            # Add some random movement
            import random
            price_change = random.uniform(-0.02, 0.02)  # ±2% random movement
            current_price = base_price * (1 + price_change)
            
            # Generate bid-ask spread
            spread_bps = random.uniform(5, 20)  # 5-20 basis points spread
            spread = current_price * spread_bps / 10000
            
            bid_price = current_price - spread / 2
            ask_price = current_price + spread / 2
            
            quote = Quote(
                symbol=symbol,
                timestamp=datetime.now(),
                last_price=current_price,
                bid_price=bid_price,
                ask_price=ask_price,
                bid_quantity=random.randint(100, 1000),
                ask_quantity=random.randint(100, 1000),
                volume=random.randint(10000, 100000),
                open_price=base_price,
                high_price=current_price * random.uniform(1.0, 1.03),
                low_price=current_price * random.uniform(0.97, 1.0),
                close_price=base_price,
                change=current_price - base_price,
                change_percent=(current_price - base_price) / base_price * 100
            )
            
            self.current_quotes[key] = quote
            return quote
            
        except Exception as e:
            logger.error(f"Failed to get quote for {symbol}: {e}")
            raise
    
    async def get_quotes(self, symbols: List[str], exchange: ExchangeType) -> Dict[str, Quote]:
        """Get real-time quotes for multiple symbols"""
        quotes = {}
        for symbol in symbols:
            try:
                quotes[symbol] = await self.get_quote(symbol, exchange)
            except Exception as e:
                logger.error(f"Failed to get quote for {symbol}: {e}")
        
        return quotes
    
    def _get_base_price(self, symbol: str) -> float:
        """Get base price for symbol (mock data)"""
        # Mock prices for common Indian stocks
        base_prices = {
            "RELIANCE": 2500.0,
            "TCS": 3200.0,
            "HDFCBANK": 1600.0,
            "INFY": 1400.0,
            "HINDUNILVR": 2400.0,
            "ICICIBANK": 900.0,
            "KOTAKBANK": 1800.0,
            "BHARTIARTL": 800.0,
            "ITC": 450.0,
            "SBIN": 550.0,
        }
        
        return base_prices.get(symbol, 1000.0)  # Default price
    
    async def place_order(self, symbol: str, exchange: ExchangeType,
                         side: OrderSide, quantity: int, order_type: OrderType,
                         price: Optional[float] = None,
                         trigger_price: Optional[float] = None,
                         product: ProductType = ProductType.MIS,
                         validity: str = "DAY",
                         disclosed_quantity: int = 0,
                         tag: Optional[str] = None) -> OrderResponse:
        """Place a paper trading order"""
        try:
            # Validate order
            validation = await self.validate_order(symbol, exchange, side, quantity, order_type, price)
            if not validation['valid']:
                return OrderResponse(
                    order_id="",
                    status=OrderStatus.REJECTED,
                    message=f"Validation failed: {', '.join(validation['errors'])}"
                )
            
            # Generate order ID
            order_id = str(uuid.uuid4())
            
            # Create paper order
            paper_order = PaperOrder(
                order_id=order_id,
                symbol=symbol,
                exchange=exchange,
                side=side,
                quantity=quantity,
                order_type=order_type,
                price=price,
                trigger_price=trigger_price,
                product=product,
                validity=validity
            )
            
            # Check if we have sufficient funds/positions
            if not await self._check_order_feasibility(paper_order):
                paper_order.status = OrderStatus.REJECTED
                paper_order.rejection_reason = "Insufficient funds or positions"
                
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.REJECTED,
                    message="Insufficient funds or positions"
                )
            
            # Store order
            self.orders[order_id] = paper_order
            self.order_history.append(paper_order.to_dict())
            
            # For market orders, try to execute immediately
            if order_type == OrderType.MARKET:
                await self._try_execute_order(paper_order)
            else:
                paper_order.status = OrderStatus.OPEN
            
            # Trigger callback
            await self._trigger_callback('order_update', paper_order.to_dict())
            
            logger.info(f"Placed paper order: {order_id} - {side.value} {quantity} {symbol}")
            
            return OrderResponse(
                order_id=order_id,
                status=paper_order.status,
                message="Order placed successfully"
            )
            
        except Exception as e:
            logger.error(f"Failed to place paper order: {e}")
            return OrderResponse(
                order_id="",
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def _check_order_feasibility(self, order: PaperOrder) -> bool:
        """Check if order can be executed given current portfolio"""
        try:
            if order.side == OrderSide.BUY:
                # Check if we have enough cash
                if order.order_type == OrderType.MARKET:
                    quote = await self.get_quote(order.symbol, order.exchange)
                    required_cash = order.quantity * quote.ask_price
                else:
                    required_cash = order.quantity * (order.price or 0)
                
                # Add transaction costs
                costs = self._calculate_transaction_costs(
                    order.symbol, order.quantity, required_cash / order.quantity, order.side
                )
                required_cash += costs['total_charges']
                
                return self.cash_balance >= required_cash
            
            else:  # SELL
                # Check if we have enough position to sell
                position_key = f"{order.exchange.value}:{order.symbol}"
                current_position = self.positions.get(position_key)
                
                if not current_position:
                    return False  # No position to sell
                
                return current_position.quantity >= order.quantity
            
        except Exception as e:
            logger.error(f"Error checking order feasibility: {e}")
            return False
    
    async def _try_execute_order(self, order: PaperOrder) -> bool:
        """Try to execute an order"""
        try:
            # Simulate execution latency
            await asyncio.sleep(self.latency_ms / 1000)
            
            # Check fill probability
            import random
            if random.random() > self.fill_probability:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "Market conditions - order not filled"
                return False
            
            # Get current quote
            quote = await self.get_quote(order.symbol, order.exchange)
            
            # Determine execution price
            if order.order_type == OrderType.MARKET:
                if order.side == OrderSide.BUY:
                    execution_price = quote.ask_price
                else:
                    execution_price = quote.bid_price
            else:
                # For limit orders, check if price is achievable
                if order.side == OrderSide.BUY:
                    if order.price < quote.ask_price:
                        return False  # Price not reached
                    execution_price = min(order.price, quote.ask_price)
                else:
                    if order.price > quote.bid_price:
                        return False  # Price not reached
                    execution_price = max(order.price, quote.bid_price)
            
            # Apply slippage
            slippage_factor = self.slippage_bps / 10000
            if order.side == OrderSide.BUY:
                execution_price *= (1 + slippage_factor)
            else:
                execution_price *= (1 - slippage_factor)
            
            # Execute the trade
            await self._execute_trade(order, execution_price, order.quantity)
            
            return True
            
        except Exception as e:
            logger.error(f"Error executing order {order.order_id}: {e}")
            order.status = OrderStatus.REJECTED
            order.rejection_reason = str(e)
            return False
    
    async def _execute_trade(self, order: PaperOrder, price: float, quantity: int):
        """Execute a trade and update positions"""
        try:
            # Calculate transaction costs
            costs = self._calculate_transaction_costs(order.symbol, quantity, price, order.side)
            
            # Update order status
            order.status = OrderStatus.COMPLETE
            order.filled_quantity = quantity
            order.average_price = price
            order.last_activity_time = datetime.now()
            
            # Record the fill
            fill = {
                'timestamp': datetime.now(),
                'quantity': quantity,
                'price': price,
                'costs': costs
            }
            order.fills.append(fill)
            
            # Update positions
            position_key = f"{order.exchange.value}:{order.symbol}"
            
            if position_key not in self.positions:
                self.positions[position_key] = Position(
                    symbol=order.symbol,
                    exchange=order.exchange,
                    product=order.product,
                    quantity=0,
                    average_price=0,
                    last_price=price,
                    pnl=0,
                    unrealized_pnl=0,
                    realized_pnl=0
                )
            
            position = self.positions[position_key]
            
            if order.side == OrderSide.BUY:
                # Update cash balance
                total_cost = quantity * price + costs['total_charges']
                self.cash_balance -= total_cost
                
                # Update position
                if position.quantity >= 0:  # Adding to long position
                    total_quantity = position.quantity + quantity
                    total_cost_basis = (position.quantity * position.average_price) + (quantity * price)
                    position.average_price = total_cost_basis / total_quantity if total_quantity > 0 else price
                    position.quantity = total_quantity
                else:  # Covering short position
                    if quantity >= abs(position.quantity):
                        # Full cover + new long
                        realized_pnl = abs(position.quantity) * (position.average_price - price)
                        position.realized_pnl += realized_pnl
                        self.total_pnl += realized_pnl
                        
                        remaining_quantity = quantity - abs(position.quantity)
                        position.quantity = remaining_quantity
                        position.average_price = price if remaining_quantity > 0 else 0
                    else:
                        # Partial cover
                        realized_pnl = quantity * (position.average_price - price)
                        position.realized_pnl += realized_pnl
                        self.total_pnl += realized_pnl
                        position.quantity += quantity  # quantity is positive, position.quantity is negative
            
            else:  # SELL
                # Update cash balance
                total_proceeds = quantity * price - costs['total_charges']
                self.cash_balance += total_proceeds
                
                # Update position
                if position.quantity > 0:  # Selling from long position
                    if quantity >= position.quantity:
                        # Full sale + new short
                        realized_pnl = position.quantity * (price - position.average_price)
                        position.realized_pnl += realized_pnl
                        self.total_pnl += realized_pnl
                        
                        remaining_quantity = quantity - position.quantity
                        position.quantity = -remaining_quantity
                        position.average_price = price if remaining_quantity > 0 else 0
                    else:
                        # Partial sale
                        realized_pnl = quantity * (price - position.average_price)
                        position.realized_pnl += realized_pnl
                        self.total_pnl += realized_pnl
                        position.quantity -= quantity
                else:  # Adding to short position
                    total_quantity = abs(position.quantity) + quantity
                    total_cost_basis = (abs(position.quantity) * position.average_price) + (quantity * price)
                    position.average_price = total_cost_basis / total_quantity if total_quantity > 0 else price
                    position.quantity = -total_quantity
            
            # Update unrealized P&L
            position.last_price = price
            if position.quantity != 0:
                position.unrealized_pnl = position.quantity * (price - position.average_price)
            else:
                position.unrealized_pnl = 0
            
            position.pnl = position.realized_pnl + position.unrealized_pnl
            
            # Record trade
            trade_record = {
                'timestamp': datetime.now(),
                'order_id': order.order_id,
                'symbol': order.symbol,
                'side': order.side.value,
                'quantity': quantity,
                'price': price,
                'costs': costs,
                'realized_pnl': realized_pnl if 'realized_pnl' in locals() else 0
            }
            self.trade_history.append(trade_record)
            
            # Update statistics
            self.total_trades += 1
            if 'realized_pnl' in locals() and realized_pnl > 0:
                self.winning_trades += 1
            
            # Update portfolio tracking
            await self._update_portfolio_metrics()
            
            # Trigger callbacks
            await self._trigger_callback('order_update', order.to_dict())
            await self._trigger_callback('position_update', asdict(position))
            
            logger.info(f"Executed trade: {order.side.value} {quantity} {order.symbol} @ {price:.2f}")
            
        except Exception as e:
            logger.error(f"Error executing trade: {e}")
            raise
    
    async def _update_portfolio_metrics(self):
        """Update portfolio performance metrics"""
        try:
            # Calculate current portfolio value
            portfolio_value = self.cash_balance
            
            for position in self.positions.values():
                if position.quantity != 0:
                    portfolio_value += position.quantity * position.last_price
            
            # Update peak value and drawdown
            if portfolio_value > self.peak_portfolio_value:
                self.peak_portfolio_value = portfolio_value
            
            current_drawdown = (portfolio_value - self.peak_portfolio_value) / self.peak_portfolio_value
            if current_drawdown < self.max_drawdown:
                self.max_drawdown = current_drawdown
            
        except Exception as e:
            logger.error(f"Error updating portfolio metrics: {e}")
    
    async def _process_orders_loop(self):
        """Background loop to process pending orders"""
        while self.is_connected:
            try:
                # Process open orders
                for order in list(self.orders.values()):
                    if order.status == OrderStatus.OPEN:
                        # Check if limit order can be executed
                        if order.order_type in [OrderType.LIMIT, OrderType.STOP_LOSS]:
                            await self._try_execute_order(order)
                
                # Sleep for a short interval
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Error in order processing loop: {e}")
                await asyncio.sleep(5)
    
    async def modify_order(self, order_id: str, quantity: Optional[int] = None,
                          price: Optional[float] = None,
                          trigger_price: Optional[float] = None,
                          order_type: Optional[OrderType] = None) -> OrderResponse:
        """Modify an existing order"""
        try:
            if order_id not in self.orders:
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.REJECTED,
                    message="Order not found"
                )
            
            order = self.orders[order_id]
            
            if order.status not in [OrderStatus.OPEN, OrderStatus.PENDING]:
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.REJECTED,
                    message="Order cannot be modified"
                )
            
            # Update order parameters
            if quantity is not None:
                order.quantity = quantity
            
            if price is not None:
                order.price = price
            
            if trigger_price is not None:
                order.trigger_price = trigger_price
            
            if order_type is not None:
                order.order_type = order_type
            
            order.last_activity_time = datetime.now()
            
            logger.info(f"Modified paper order: {order_id}")
            
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.OPEN,
                message="Order modified successfully"
            )
            
        except Exception as e:
            logger.error(f"Failed to modify order {order_id}: {e}")
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def cancel_order(self, order_id: str) -> OrderResponse:
        """Cancel an order"""
        try:
            if order_id not in self.orders:
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.REJECTED,
                    message="Order not found"
                )
            
            order = self.orders[order_id]
            
            if order.status not in [OrderStatus.OPEN, OrderStatus.PENDING]:
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.REJECTED,
                    message="Order cannot be cancelled"
                )
            
            order.status = OrderStatus.CANCELLED
            order.last_activity_time = datetime.now()
            
            logger.info(f"Cancelled paper order: {order_id}")
            
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.CANCELLED,
                message="Order cancelled successfully"
            )
            
        except Exception as e:
            logger.error(f"Failed to cancel order {order_id}: {e}")
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def get_orders(self) -> List[Dict[str, Any]]:
        """Get all orders"""
        return [order.to_dict() for order in self.orders.values()]
    
    async def get_order_history(self, order_id: str) -> List[Dict[str, Any]]:
        """Get order history"""
        if order_id in self.orders:
            return [self.orders[order_id].to_dict()]
        return []
    
    async def get_positions(self) -> List[Position]:
        """Get current positions"""
        # Update unrealized P&L with current prices
        for position in self.positions.values():
            if position.quantity != 0:
                try:
                    quote = await self.get_quote(position.symbol, position.exchange)
                    position.last_price = quote.last_price
                    position.unrealized_pnl = position.quantity * (quote.last_price - position.average_price)
                    position.pnl = position.realized_pnl + position.unrealized_pnl
                except Exception as e:
                    logger.error(f"Error updating position for {position.symbol}: {e}")
        
        return [pos for pos in self.positions.values() if pos.quantity != 0]
    
    async def get_portfolio(self) -> Portfolio:
        """Get portfolio summary"""
        try:
            positions = await self.get_positions()
            
            total_value = self.cash_balance
            unrealized_pnl = 0
            realized_pnl = 0
            
            for position in positions:
                total_value += position.quantity * position.last_price
                unrealized_pnl += position.unrealized_pnl
                realized_pnl += position.realized_pnl
            
            return Portfolio(
                total_value=total_value,
                available_cash=self.cash_balance,
                used_margin=0,  # No margin in paper trading
                unrealized_pnl=unrealized_pnl,
                realized_pnl=realized_pnl,
                positions=positions
            )
            
        except Exception as e:
            logger.error(f"Failed to get portfolio: {e}")
            return Portfolio(
                total_value=self.cash_balance,
                available_cash=self.cash_balance,
                used_margin=0,
                unrealized_pnl=0,
                realized_pnl=0
            )
    
    async def get_historical_data(self, symbol: str, exchange: ExchangeType,
                                 from_date: datetime, to_date: datetime,
                                 interval: str = "1minute") -> pd.DataFrame:
        """Get historical data (mock data for paper trading)"""
        try:
            # Generate mock historical data
            date_range = pd.date_range(start=from_date, end=to_date, freq='1min')
            
            # Filter for market hours (9:15 AM to 3:30 PM)
            market_hours = date_range[
                (date_range.time >= pd.Timestamp('09:15').time()) &
                (date_range.time <= pd.Timestamp('15:30').time()) &
                (date_range.weekday < 5)  # Monday to Friday
            ]
            
            if len(market_hours) == 0:
                return pd.DataFrame()
            
            # Generate mock OHLCV data
            base_price = self._get_base_price(symbol)
            
            data = []
            current_price = base_price
            
            for timestamp in market_hours:
                # Random walk with some mean reversion
                change = np.random.normal(0, 0.001)  # 0.1% volatility per minute
                current_price *= (1 + change)
                
                # Generate OHLC
                high = current_price * (1 + abs(np.random.normal(0, 0.0005)))
                low = current_price * (1 - abs(np.random.normal(0, 0.0005)))
                open_price = current_price * (1 + np.random.normal(0, 0.0002))
                close_price = current_price
                volume = np.random.randint(1000, 10000)
                
                data.append({
                    'timestamp': timestamp,
                    'open': open_price,
                    'high': high,
                    'low': low,
                    'close': close_price,
                    'volume': volume
                })
            
            df = pd.DataFrame(data)
            df.set_index('timestamp', inplace=True)
            
            return df
            
        except Exception as e:
            logger.error(f"Failed to get historical data for {symbol}: {e}")
            return pd.DataFrame()
    
    def get_performance_summary(self) -> Dict[str, Any]:
        """Get paper trading performance summary"""
        try:
            portfolio = asyncio.run(self.get_portfolio())
            
            total_return = (portfolio.total_value - self.initial_capital) / self.initial_capital
            win_rate = self.winning_trades / max(self.total_trades, 1)
            
            return {
                'initial_capital': self.initial_capital,
                'current_value': portfolio.total_value,
                'total_return': total_return,
                'total_return_pct': total_return * 100,
                'total_pnl': portfolio.total_pnl,
                'unrealized_pnl': portfolio.unrealized_pnl,
                'realized_pnl': portfolio.realized_pnl,
                'cash_balance': self.cash_balance,
                'total_trades': self.total_trades,
                'winning_trades': self.winning_trades,
                'win_rate': win_rate,
                'max_drawdown': self.max_drawdown,
                'max_drawdown_pct': self.max_drawdown * 100,
                'peak_portfolio_value': self.peak_portfolio_value
            }
            
        except Exception as e:
            logger.error(f"Error getting performance summary: {e}")
            return {}
    
    def reset_portfolio(self, initial_capital: Optional[float] = None):
        """Reset paper trading portfolio"""
        if initial_capital:
            self.initial_capital = initial_capital
            self.config.initial_capital = initial_capital
        
        self.cash_balance = self.initial_capital
        self.positions.clear()
        self.orders.clear()
        self.order_history.clear()
        self.trade_history.clear()
        
        self.total_trades = 0
        self.winning_trades = 0
        self.total_pnl = 0.0
        self.max_drawdown = 0.0
        self.peak_portfolio_value = self.initial_capital
        
        logger.info(f"Reset paper trading portfolio with {self.initial_capital:,.2f} capital")