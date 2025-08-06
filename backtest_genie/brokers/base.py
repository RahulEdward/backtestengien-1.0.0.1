# backtest_genie/brokers/base.py

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Union, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import pandas as pd
import numpy as np
import logging
import asyncio
from decimal import Decimal
import json

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    PENDING = "pending"
    OPEN = "open"
    COMPLETE = "complete"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    PARTIAL = "partial"
    TRIGGER_PENDING = "trigger_pending"


class OrderType(Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP_LOSS = "stop_loss"
    STOP_LOSS_MARKET = "stop_loss_market"
    BRACKET = "bracket"
    COVER = "cover"
    ICEBERG = "iceberg"
    AMO = "amo"  # After Market Order


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class ProductType(Enum):
    CNC = "cnc"  # Cash and Carry
    MIS = "mis"  # Margin Intraday Squareoff
    NRML = "nrml"  # Normal (for F&O)
    CO = "co"  # Cover Order
    BO = "bo"  # Bracket Order


class ExchangeType(Enum):
    NSE = "nse"
    BSE = "bse"
    NFO = "nfo"  # NSE F&O
    BFO = "bfo"  # BSE F&O
    CDS = "cds"  # Currency Derivatives
    MCX = "mcx"  # Multi Commodity Exchange


@dataclass
class BrokerConfig:
    """Configuration for broker connection"""
    broker_name: str
    api_key: str
    api_secret: str
    access_token: Optional[str] = None
    user_id: Optional[str] = None
    password: Optional[str] = None
    totp_key: Optional[str] = None
    
    # Connection settings
    base_url: Optional[str] = None
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    
    # Rate limiting
    requests_per_second: int = 10
    requests_per_minute: int = 100
    
    # Safety settings
    max_order_value: float = 1000000.0  # 10 Lakh
    max_position_size: float = 0.1  # 10% of portfolio
    enable_safety_checks: bool = True
    
    # Paper trading settings
    paper_trading: bool = False
    initial_capital: float = 1000000.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage"""
        return {
            'broker_name': self.broker_name,
            'api_key': self.api_key,
            'user_id': self.user_id,
            'base_url': self.base_url,
            'timeout': self.timeout,
            'max_retries': self.max_retries,
            'retry_delay': self.retry_delay,
            'requests_per_second': self.requests_per_second,
            'requests_per_minute': self.requests_per_minute,
            'max_order_value': self.max_order_value,
            'max_position_size': self.max_position_size,
            'enable_safety_checks': self.enable_safety_checks,
            'paper_trading': self.paper_trading,
            'initial_capital': self.initial_capital
        }


@dataclass
class Instrument:
    """Trading instrument details"""
    symbol: str
    exchange: ExchangeType
    instrument_token: Optional[str] = None
    tradingsymbol: Optional[str] = None
    name: Optional[str] = None
    expiry: Optional[datetime] = None
    strike: Optional[float] = None
    instrument_type: Optional[str] = None
    segment: Optional[str] = None
    lot_size: int = 1
    tick_size: float = 0.01
    
    def __post_init__(self):
        if not self.tradingsymbol:
            self.tradingsymbol = self.symbol


@dataclass
class Quote:
    """Real-time quote data"""
    symbol: str
    timestamp: datetime
    last_price: float
    bid_price: Optional[float] = None
    ask_price: Optional[float] = None
    bid_quantity: Optional[int] = None
    ask_quantity: Optional[int] = None
    volume: Optional[int] = None
    open_price: Optional[float] = None
    high_price: Optional[float] = None
    low_price: Optional[float] = None
    close_price: Optional[float] = None
    change: Optional[float] = None
    change_percent: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'symbol': self.symbol,
            'timestamp': self.timestamp.isoformat(),
            'last_price': self.last_price,
            'bid_price': self.bid_price,
            'ask_price': self.ask_price,
            'bid_quantity': self.bid_quantity,
            'ask_quantity': self.ask_quantity,
            'volume': self.volume,
            'open_price': self.open_price,
            'high_price': self.high_price,
            'low_price': self.low_price,
            'close_price': self.close_price,
            'change': self.change,
            'change_percent': self.change_percent
        }


@dataclass
class OrderResponse:
    """Response from order placement"""
    order_id: str
    status: OrderStatus
    message: Optional[str] = None
    timestamp: Optional[datetime] = None
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now()


@dataclass
class Position:
    """Trading position"""
    symbol: str
    exchange: ExchangeType
    product: ProductType
    quantity: int
    average_price: float
    last_price: float
    pnl: float
    unrealized_pnl: float
    realized_pnl: float
    
    @property
    def market_value(self) -> float:
        return abs(self.quantity) * self.last_price
    
    @property
    def is_long(self) -> bool:
        return self.quantity > 0
    
    @property
    def is_short(self) -> bool:
        return self.quantity < 0


@dataclass
class Portfolio:
    """Portfolio summary"""
    total_value: float
    available_cash: float
    used_margin: float
    unrealized_pnl: float
    realized_pnl: float
    positions: List[Position] = field(default_factory=list)
    
    @property
    def total_pnl(self) -> float:
        return self.unrealized_pnl + self.realized_pnl
    
    @property
    def margin_utilization(self) -> float:
        if self.total_value > 0:
            return self.used_margin / self.total_value
        return 0.0


class BaseBroker(ABC):
    """Base class for all broker implementations"""
    
    def __init__(self, config: BrokerConfig):
        self.config = config
        self.is_connected = False
        self.instruments = {}
        self.positions = {}
        self.orders = {}
        self.portfolio = None
        self.callbacks = {
            'order_update': [],
            'position_update': [],
            'quote_update': [],
            'error': []
        }
        
        # Rate limiting
        self.last_request_time = 0
        self.request_count = 0
        self.minute_request_count = 0
        self.minute_start_time = datetime.now()
        
        # Safety checks
        self.safety_enabled = config.enable_safety_checks
        self.max_order_value = config.max_order_value
        self.max_position_size = config.max_position_size
    
    @abstractmethod
    async def connect(self) -> bool:
        """Connect to broker API"""
        pass
    
    @abstractmethod
    async def disconnect(self) -> bool:
        """Disconnect from broker API"""
        pass
    
    @abstractmethod
    async def authenticate(self) -> bool:
        """Authenticate with broker"""
        pass
    
    @abstractmethod
    async def get_instruments(self, exchange: Optional[ExchangeType] = None) -> List[Instrument]:
        """Get list of tradeable instruments"""
        pass
    
    @abstractmethod
    async def get_quote(self, symbol: str, exchange: ExchangeType) -> Quote:
        """Get real-time quote for symbol"""
        pass
    
    @abstractmethod
    async def get_quotes(self, symbols: List[str], exchange: ExchangeType) -> Dict[str, Quote]:
        """Get real-time quotes for multiple symbols"""
        pass
    
    @abstractmethod
    async def place_order(self, symbol: str, exchange: ExchangeType, 
                         side: OrderSide, quantity: int, order_type: OrderType,
                         price: Optional[float] = None, 
                         trigger_price: Optional[float] = None,
                         product: ProductType = ProductType.MIS,
                         validity: str = "DAY",
                         disclosed_quantity: int = 0,
                         tag: Optional[str] = None) -> OrderResponse:
        """Place an order"""
        pass
    
    @abstractmethod
    async def modify_order(self, order_id: str, quantity: Optional[int] = None,
                          price: Optional[float] = None,
                          trigger_price: Optional[float] = None,
                          order_type: Optional[OrderType] = None) -> OrderResponse:
        """Modify an existing order"""
        pass
    
    @abstractmethod
    async def cancel_order(self, order_id: str) -> OrderResponse:
        """Cancel an order"""
        pass
    
    @abstractmethod
    async def get_orders(self) -> List[Dict[str, Any]]:
        """Get all orders"""
        pass
    
    @abstractmethod
    async def get_order_history(self, order_id: str) -> List[Dict[str, Any]]:
        """Get order history"""
        pass
    
    @abstractmethod
    async def get_positions(self) -> List[Position]:
        """Get current positions"""
        pass
    
    @abstractmethod
    async def get_portfolio(self) -> Portfolio:
        """Get portfolio summary"""
        pass
    
    @abstractmethod
    async def get_historical_data(self, symbol: str, exchange: ExchangeType,
                                 from_date: datetime, to_date: datetime,
                                 interval: str = "1minute") -> pd.DataFrame:
        """Get historical data"""
        pass
    
    # Common utility methods
    
    def add_callback(self, event_type: str, callback: Callable):
        """Add callback for events"""
        if event_type in self.callbacks:
            self.callbacks[event_type].append(callback)
    
    def remove_callback(self, event_type: str, callback: Callable):
        """Remove callback"""
        if event_type in self.callbacks and callback in self.callbacks[event_type]:
            self.callbacks[event_type].remove(callback)
    
    async def _trigger_callback(self, event_type: str, data: Any):
        """Trigger callbacks for event"""
        if event_type in self.callbacks:
            for callback in self.callbacks[event_type]:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(data)
                    else:
                        callback(data)
                except Exception as e:
                    logger.error(f"Callback error for {event_type}: {e}")
    
    async def _rate_limit_check(self):
        """Check and enforce rate limits"""
        current_time = datetime.now()
        
        # Reset minute counter if needed
        if (current_time - self.minute_start_time).total_seconds() >= 60:
            self.minute_request_count = 0
            self.minute_start_time = current_time
        
        # Check per-second limit
        time_since_last = (current_time.timestamp() - self.last_request_time)
        if time_since_last < (1.0 / self.config.requests_per_second):
            sleep_time = (1.0 / self.config.requests_per_second) - time_since_last
            await asyncio.sleep(sleep_time)
        
        # Check per-minute limit
        if self.minute_request_count >= self.config.requests_per_minute:
            sleep_time = 60 - (current_time - self.minute_start_time).total_seconds()
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
                self.minute_request_count = 0
                self.minute_start_time = datetime.now()
        
        self.last_request_time = datetime.now().timestamp()
        self.minute_request_count += 1
    
    async def _safety_check_order(self, symbol: str, side: OrderSide, 
                                 quantity: int, price: Optional[float]) -> bool:
        """Perform safety checks on order"""
        if not self.safety_enabled:
            return True
        
        try:
            # Check order value
            if price:
                order_value = quantity * price
                if order_value > self.max_order_value:
                    logger.error(f"Order value {order_value} exceeds limit {self.max_order_value}")
                    return False
            
            # Check position size
            current_positions = await self.get_positions()
            portfolio = await self.get_portfolio()
            
            if portfolio:
                position_value = quantity * (price or 0)
                position_ratio = position_value / portfolio.total_value
                
                if position_ratio > self.max_position_size:
                    logger.error(f"Position size {position_ratio:.2%} exceeds limit {self.max_position_size:.2%}")
                    return False
            
            # Check for existing position
            existing_position = None
            for pos in current_positions:
                if pos.symbol == symbol:
                    existing_position = pos
                    break
            
            # Prevent excessive concentration
            if existing_position:
                new_quantity = existing_position.quantity + (quantity if side == OrderSide.BUY else -quantity)
                if abs(new_quantity) > quantity * 2:  # More than 2x original order
                    logger.warning(f"Large position increase detected for {symbol}")
            
            return True
            
        except Exception as e:
            logger.error(f"Safety check failed: {e}")
            return False
    
    def _calculate_transaction_costs(self, symbol: str, quantity: int, 
                                   price: float, side: OrderSide) -> Dict[str, float]:
        """Calculate transaction costs"""
        # Base implementation - should be overridden by specific brokers
        order_value = quantity * price
        
        # Standard charges (approximate)
        brokerage = min(order_value * 0.0003, 20.0)  # 0.03% or Rs 20, whichever is lower
        stt = order_value * 0.001 if side == OrderSide.SELL else 0  # 0.1% on sell
        exchange_charges = order_value * 0.0000345  # NSE charges
        gst = (brokerage + exchange_charges) * 0.18  # 18% GST
        sebi_charges = order_value * 0.000001  # SEBI charges
        stamp_duty = order_value * 0.00003 if side == OrderSide.BUY else 0  # Stamp duty on buy
        
        total_charges = brokerage + stt + exchange_charges + gst + sebi_charges + stamp_duty
        
        return {
            'brokerage': brokerage,
            'stt': stt,
            'exchange_charges': exchange_charges,
            'gst': gst,
            'sebi_charges': sebi_charges,
            'stamp_duty': stamp_duty,
            'total_charges': total_charges
        }
    
    async def get_transaction_costs(self, symbol: str, quantity: int, 
                                  price: float, side: OrderSide) -> Dict[str, float]:
        """Get transaction costs for an order"""
        return self._calculate_transaction_costs(symbol, quantity, price, side)
    
    async def validate_order(self, symbol: str, exchange: ExchangeType,
                           side: OrderSide, quantity: int, order_type: OrderType,
                           price: Optional[float] = None) -> Dict[str, Any]:
        """Validate order before placement"""
        validation_result = {
            'valid': True,
            'errors': [],
            'warnings': [],
            'estimated_costs': {}
        }
        
        try:
            # Basic validations
            if quantity <= 0:
                validation_result['valid'] = False
                validation_result['errors'].append("Quantity must be positive")
            
            if order_type in [OrderType.LIMIT, OrderType.STOP_LOSS] and not price:
                validation_result['valid'] = False
                validation_result['errors'].append("Price required for limit/stop loss orders")
            
            if price and price <= 0:
                validation_result['valid'] = False
                validation_result['errors'].append("Price must be positive")
            
            # Safety checks
            if self.safety_enabled:
                safety_passed = await self._safety_check_order(symbol, side, quantity, price)
                if not safety_passed:
                    validation_result['valid'] = False
                    validation_result['errors'].append("Safety check failed")
            
            # Calculate estimated costs
            if price:
                validation_result['estimated_costs'] = await self.get_transaction_costs(
                    symbol, quantity, price, side
                )
            
        except Exception as e:
            validation_result['valid'] = False
            validation_result['errors'].append(f"Validation error: {str(e)}")
        
        return validation_result
    
    async def get_margin_required(self, symbol: str, exchange: ExchangeType,
                                quantity: int, price: float, 
                                product: ProductType) -> Dict[str, float]:
        """Calculate margin required for order"""
        # Base implementation - should be overridden by specific brokers
        order_value = quantity * price
        
        if product == ProductType.CNC:
            # Cash and Carry - full payment required
            return {
                'total_margin': order_value,
                'cash_margin': order_value,
                'exposure_margin': 0,
                'span_margin': 0
            }
        elif product == ProductType.MIS:
            # Intraday - typically 20-25% margin
            margin_rate = 0.25  # 25% margin
            total_margin = order_value * margin_rate
            
            return {
                'total_margin': total_margin,
                'cash_margin': total_margin * 0.5,  # 50% cash
                'exposure_margin': total_margin * 0.3,  # 30% exposure
                'span_margin': total_margin * 0.2  # 20% SPAN
            }
        else:
            # Default margin calculation
            return {
                'total_margin': order_value * 0.2,
                'cash_margin': order_value * 0.1,
                'exposure_margin': order_value * 0.05,
                'span_margin': order_value * 0.05
            }
    
    def get_connection_status(self) -> Dict[str, Any]:
        """Get connection status and statistics"""
        return {
            'connected': self.is_connected,
            'broker': self.config.broker_name,
            'last_request_time': self.last_request_time,
            'requests_this_minute': self.minute_request_count,
            'rate_limit_per_second': self.config.requests_per_second,
            'rate_limit_per_minute': self.config.requests_per_minute,
            'safety_checks_enabled': self.safety_enabled,
            'paper_trading': self.config.paper_trading
        }
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform health check"""
        health_status = {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'checks': {}
        }
        
        try:
            # Connection check
            health_status['checks']['connection'] = {
                'status': 'pass' if self.is_connected else 'fail',
                'connected': self.is_connected
            }
            
            # API response check
            try:
                portfolio = await self.get_portfolio()
                health_status['checks']['api_response'] = {
                    'status': 'pass',
                    'response_time_ms': 0  # Would measure actual response time
                }
            except Exception as e:
                health_status['checks']['api_response'] = {
                    'status': 'fail',
                    'error': str(e)
                }
                health_status['status'] = 'unhealthy'
            
            # Rate limit check
            health_status['checks']['rate_limits'] = {
                'status': 'pass',
                'requests_this_minute': self.minute_request_count,
                'limit': self.config.requests_per_minute
            }
            
        except Exception as e:
            health_status['status'] = 'unhealthy'
            health_status['error'] = str(e)
        
        return health_status