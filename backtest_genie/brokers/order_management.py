# backtest_genie/brokers/order_management.py

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
import uuid
import json
from collections import defaultdict, deque

from .base import (
    BaseBroker, OrderStatus, OrderType, OrderSide, ProductType, 
    ExchangeType, OrderResponse, Position, Portfolio
)

logger = logging.getLogger(__name__)


class OrderPriority(Enum):
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


class RiskCheckResult(Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    WARNING = "warning"
    REQUIRES_APPROVAL = "requires_approval"


@dataclass
class Order:
    """Enhanced order representation with risk management"""
    order_id: str
    symbol: str
    exchange: ExchangeType
    side: OrderSide
    quantity: int
    order_type: OrderType
    price: Optional[float] = None
    trigger_price: Optional[float] = None
    product: ProductType = ProductType.MIS
    validity: str = "DAY"
    disclosed_quantity: int = 0
    tag: Optional[str] = None
    
    # Order management fields
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    priority: OrderPriority = OrderPriority.NORMAL
    
    # Execution tracking
    filled_quantity: int = 0
    average_price: float = 0.0
    remaining_quantity: int = field(init=False)
    
    # Risk management
    risk_score: float = 0.0
    risk_checks: List[Dict[str, Any]] = field(default_factory=list)
    requires_approval: bool = False
    approved_by: Optional[str] = None
    
    # Parent/child relationships for complex orders
    parent_order_id: Optional[str] = None
    child_order_ids: List[str] = field(default_factory=list)
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        self.remaining_quantity = self.quantity
    
    @property
    def is_complete(self) -> bool:
        return self.status == OrderStatus.COMPLETE
    
    @property
    def is_active(self) -> bool:
        return self.status in [OrderStatus.PENDING, OrderStatus.OPEN, OrderStatus.PARTIAL]
    
    @property
    def fill_percentage(self) -> float:
        return (self.filled_quantity / self.quantity) * 100 if self.quantity > 0 else 0
    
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
            'disclosed_quantity': self.disclosed_quantity,
            'tag': self.tag,
            'status': self.status.value,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'priority': self.priority.value,
            'filled_quantity': self.filled_quantity,
            'average_price': self.average_price,
            'remaining_quantity': self.remaining_quantity,
            'risk_score': self.risk_score,
            'requires_approval': self.requires_approval,
            'approved_by': self.approved_by,
            'parent_order_id': self.parent_order_id,
            'child_order_ids': self.child_order_ids,
            'metadata': self.metadata
        }


@dataclass
class RiskCheck:
    """Risk check configuration"""
    name: str
    check_function: Callable
    enabled: bool = True
    severity: str = "warning"  # warning, error, critical
    max_order_value: Optional[float] = None
    max_position_size: Optional[float] = None
    allowed_symbols: Optional[List[str]] = None
    blocked_symbols: Optional[List[str]] = None
    
    def __call__(self, order: Order, portfolio: Portfolio, positions: List[Position]) -> Dict[str, Any]:
        """Execute the risk check"""
        try:
            return self.check_function(order, portfolio, positions)
        except Exception as e:
            return {
                'passed': False,
                'message': f"Risk check error: {str(e)}",
                'severity': 'error'
            }


class OrderManagementSystem:
    """Advanced Order Management System with risk controls"""
    
    def __init__(self, broker: BaseBroker):
        self.broker = broker
        self.orders: Dict[str, Order] = {}
        self.order_queue = deque()
        self.risk_checks: List[RiskCheck] = []
        
        # Configuration
        self.max_orders_per_second = 10
        self.max_orders_per_minute = 100
        self.enable_risk_checks = True
        self.require_approval_threshold = 100000  # Orders above 1L require approval
        
        # Tracking
        self.order_count_per_second = 0
        self.order_count_per_minute = 0
        self.last_second = datetime.now().second
        self.last_minute = datetime.now().minute
        
        # Callbacks
        self.callbacks = {
            'order_placed': [],
            'order_filled': [],
            'order_rejected': [],
            'risk_violation': [],
            'approval_required': []
        }
        
        # Statistics
        self.stats = {
            'total_orders': 0,
            'successful_orders': 0,
            'rejected_orders': 0,
            'risk_violations': 0,
            'orders_requiring_approval': 0
        }
        
        # Initialize default risk checks
        self._initialize_default_risk_checks()
        
        # Start background tasks
        asyncio.create_task(self._process_order_queue())
        asyncio.create_task(self._monitor_orders())
        
        logger.info("Order Management System initialized")
    
    def _initialize_default_risk_checks(self):
        """Initialize default risk checks"""
        
        # Order value check
        def check_order_value(order: Order, portfolio: Portfolio, positions: List[Position]) -> Dict[str, Any]:
            if order.price:
                order_value = order.quantity * order.price
                max_value = portfolio.total_value * 0.1  # 10% of portfolio
                
                if order_value > max_value:
                    return {
                        'passed': False,
                        'message': f"Order value {order_value:,.2f} exceeds 10% of portfolio value",
                        'severity': 'error'
                    }
            
            return {'passed': True, 'message': 'Order value check passed'}
        
        # Position concentration check
        def check_position_concentration(order: Order, portfolio: Portfolio, positions: List[Position]) -> Dict[str, Any]:
            current_position = 0
            for pos in positions:
                if pos.symbol == order.symbol:
                    current_position = pos.quantity
                    break
            
            new_position = current_position + (order.quantity if order.side == OrderSide.BUY else -order.quantity)
            
            if order.price:
                position_value = abs(new_position) * order.price
                concentration = position_value / portfolio.total_value if portfolio.total_value > 0 else 0
                
                if concentration > 0.2:  # 20% concentration limit
                    return {
                        'passed': False,
                        'message': f"Position concentration {concentration:.1%} exceeds 20% limit",
                        'severity': 'warning'
                    }
            
            return {'passed': True, 'message': 'Position concentration check passed'}
        
        # Cash availability check
        def check_cash_availability(order: Order, portfolio: Portfolio, positions: List[Position]) -> Dict[str, Any]:
            if order.side == OrderSide.BUY and order.price:
                required_cash = order.quantity * order.price
                
                if required_cash > portfolio.available_cash:
                    return {
                        'passed': False,
                        'message': f"Insufficient cash. Required: {required_cash:,.2f}, Available: {portfolio.available_cash:,.2f}",
                        'severity': 'error'
                    }
            
            return {'passed': True, 'message': 'Cash availability check passed'}
        
        # Add default risk checks
        self.add_risk_check("order_value", check_order_value)
        self.add_risk_check("position_concentration", check_position_concentration)
        self.add_risk_check("cash_availability", check_cash_availability)
    
    def add_risk_check(self, name: str, check_function: Callable, 
                      severity: str = "warning", enabled: bool = True):
        """Add a custom risk check"""
        risk_check = RiskCheck(
            name=name,
            check_function=check_function,
            enabled=enabled,
            severity=severity
        )
        self.risk_checks.append(risk_check)
        logger.info(f"Added risk check: {name}")
    
    def remove_risk_check(self, name: str):
        """Remove a risk check"""
        self.risk_checks = [rc for rc in self.risk_checks if rc.name != name]
        logger.info(f"Removed risk check: {name}")
    
    async def place_order(self, symbol: str, exchange: ExchangeType,
                         side: OrderSide, quantity: int, order_type: OrderType,
                         price: Optional[float] = None,
                         trigger_price: Optional[float] = None,
                         product: ProductType = ProductType.MIS,
                         validity: str = "DAY",
                         priority: OrderPriority = OrderPriority.NORMAL,
                         tag: Optional[str] = None,
                         metadata: Optional[Dict[str, Any]] = None) -> OrderResponse:
        """Place an order through the OMS"""
        
        try:
            # Check rate limits
            if not await self._check_rate_limits():
                return OrderResponse(
                    order_id="",
                    status=OrderStatus.REJECTED,
                    message="Rate limit exceeded"
                )
            
            # Create order
            order = Order(
                order_id=str(uuid.uuid4()),
                symbol=symbol,
                exchange=exchange,
                side=side,
                quantity=quantity,
                order_type=order_type,
                price=price,
                trigger_price=trigger_price,
                product=product,
                validity=validity,
                tag=tag,
                priority=priority,
                metadata=metadata or {}
            )
            
            # Perform risk checks
            if self.enable_risk_checks:
                risk_result = await self._perform_risk_checks(order)
                
                if risk_result == RiskCheckResult.REJECTED:
                    self.stats['rejected_orders'] += 1
                    self.stats['risk_violations'] += 1
                    
                    await self._trigger_callback('risk_violation', order.to_dict())
                    
                    return OrderResponse(
                        order_id=order.order_id,
                        status=OrderStatus.REJECTED,
                        message="Order rejected by risk management"
                    )
                
                elif risk_result == RiskCheckResult.REQUIRES_APPROVAL:
                    order.requires_approval = True
                    order.status = OrderStatus.PENDING
                    self.stats['orders_requiring_approval'] += 1
                    
                    await self._trigger_callback('approval_required', order.to_dict())
                    
                    # Store order but don't send to broker yet
                    self.orders[order.order_id] = order
                    
                    return OrderResponse(
                        order_id=order.order_id,
                        status=OrderStatus.PENDING,
                        message="Order requires approval"
                    )
            
            # Add to order queue for processing
            self.order_queue.append(order)
            self.orders[order.order_id] = order
            
            self.stats['total_orders'] += 1
            
            logger.info(f"Order queued: {order.order_id} - {side.value} {quantity} {symbol}")
            
            return OrderResponse(
                order_id=order.order_id,
                status=OrderStatus.PENDING,
                message="Order queued for processing"
            )
            
        except Exception as e:
            logger.error(f"Error placing order: {e}")
            return OrderResponse(
                order_id="",
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def _check_rate_limits(self) -> bool:
        """Check if order placement is within rate limits"""
        current_time = datetime.now()
        
        # Reset counters if needed
        if current_time.second != self.last_second:
            self.order_count_per_second = 0
            self.last_second = current_time.second
        
        if current_time.minute != self.last_minute:
            self.order_count_per_minute = 0
            self.last_minute = current_time.minute
        
        # Check limits
        if self.order_count_per_second >= self.max_orders_per_second:
            logger.warning("Per-second order limit exceeded")
            return False
        
        if self.order_count_per_minute >= self.max_orders_per_minute:
            logger.warning("Per-minute order limit exceeded")
            return False
        
        # Increment counters
        self.order_count_per_second += 1
        self.order_count_per_minute += 1
        
        return True
    
    async def _perform_risk_checks(self, order: Order) -> RiskCheckResult:
        """Perform all enabled risk checks on an order"""
        
        try:
            # Get current portfolio and positions
            portfolio = await self.broker.get_portfolio()
            positions = await self.broker.get_positions()
            
            risk_score = 0.0
            has_errors = False
            has_warnings = False
            requires_approval = False
            
            # Run all enabled risk checks
            for risk_check in self.risk_checks:
                if not risk_check.enabled:
                    continue
                
                result = risk_check(order, portfolio, positions)
                
                # Store check result
                check_result = {
                    'check_name': risk_check.name,
                    'passed': result.get('passed', False),
                    'message': result.get('message', ''),
                    'severity': result.get('severity', 'info'),
                    'timestamp': datetime.now().isoformat()
                }
                order.risk_checks.append(check_result)
                
                # Update risk score and flags
                if not result.get('passed', False):
                    if result.get('severity') == 'error':
                        has_errors = True
                        risk_score += 10
                    elif result.get('severity') == 'warning':
                        has_warnings = True
                        risk_score += 5
                    elif result.get('severity') == 'critical':
                        has_errors = True
                        risk_score += 20
            
            # Check if order value requires approval
            if order.price:
                order_value = order.quantity * order.price
                if order_value > self.require_approval_threshold:
                    requires_approval = True
                    risk_score += 3
            
            order.risk_score = risk_score
            
            # Determine final result
            if has_errors:
                return RiskCheckResult.REJECTED
            elif requires_approval or risk_score > 15:
                return RiskCheckResult.REQUIRES_APPROVAL
            elif has_warnings:
                return RiskCheckResult.WARNING
            else:
                return RiskCheckResult.APPROVED
                
        except Exception as e:
            logger.error(f"Error performing risk checks: {e}")
            return RiskCheckResult.REJECTED
    
    async def approve_order(self, order_id: str, approved_by: str) -> bool:
        """Approve a pending order"""
        
        if order_id not in self.orders:
            logger.error(f"Order {order_id} not found")
            return False
        
        order = self.orders[order_id]
        
        if not order.requires_approval:
            logger.warning(f"Order {order_id} does not require approval")
            return False
        
        order.requires_approval = False
        order.approved_by = approved_by
        order.updated_at = datetime.now()
        
        # Add to processing queue
        self.order_queue.append(order)
        
        logger.info(f"Order {order_id} approved by {approved_by}")
        return True
    
    async def reject_order(self, order_id: str, reason: str) -> bool:
        """Reject a pending order"""
        
        if order_id not in self.orders:
            logger.error(f"Order {order_id} not found")
            return False
        
        order = self.orders[order_id]
        order.status = OrderStatus.REJECTED
        order.updated_at = datetime.now()
        order.metadata['rejection_reason'] = reason
        
        self.stats['rejected_orders'] += 1
        
        await self._trigger_callback('order_rejected', order.to_dict())
        
        logger.info(f"Order {order_id} rejected: {reason}")
        return True
    
    async def _process_order_queue(self):
        """Background task to process order queue"""
        
        while True:
            try:
                if self.order_queue:
                    # Process orders by priority
                    orders_to_process = []
                    
                    # Get up to 10 orders from queue
                    for _ in range(min(10, len(self.order_queue))):
                        if self.order_queue:
                            orders_to_process.append(self.order_queue.popleft())
                    
                    # Sort by priority
                    orders_to_process.sort(key=lambda x: x.priority.value, reverse=True)
                    
                    # Process orders
                    for order in orders_to_process:
                        if order.requires_approval:
                            continue  # Skip orders requiring approval
                        
                        await self._send_order_to_broker(order)
                
                # Sleep briefly
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Error in order processing queue: {e}")
                await asyncio.sleep(1)
    
    async def _send_order_to_broker(self, order: Order):
        """Send order to broker"""
        
        try:
            order.status = OrderStatus.PENDING
            order.updated_at = datetime.now()
            
            # Send to broker
            response = await self.broker.place_order(
                symbol=order.symbol,
                exchange=order.exchange,
                side=order.side,
                quantity=order.quantity,
                order_type=order.order_type,
                price=order.price,
                trigger_price=order.trigger_price,
                product=order.product,
                validity=order.validity,
                disclosed_quantity=order.disclosed_quantity,
                tag=order.tag
            )
            
            # Update order with broker response
            if response.status == OrderStatus.REJECTED:
                order.status = OrderStatus.REJECTED
                order.metadata['broker_rejection_reason'] = response.message
                self.stats['rejected_orders'] += 1
                
                await self._trigger_callback('order_rejected', order.to_dict())
            else:
                order.status = response.status
                order.metadata['broker_order_id'] = response.order_id
                self.stats['successful_orders'] += 1
                
                await self._trigger_callback('order_placed', order.to_dict())
            
            logger.info(f"Order {order.order_id} sent to broker: {response.status.value}")
            
        except Exception as e:
            logger.error(f"Error sending order {order.order_id} to broker: {e}")
            order.status = OrderStatus.REJECTED
            order.metadata['error'] = str(e)
            self.stats['rejected_orders'] += 1
    
    async def _monitor_orders(self):
        """Background task to monitor order status"""
        
        while True:
            try:
                # Get broker orders
                broker_orders = await self.broker.get_orders()
                
                # Update order statuses
                for broker_order in broker_orders:
                    broker_order_id = broker_order.get('order_id')
                    
                    # Find corresponding OMS order
                    oms_order = None
                    for order in self.orders.values():
                        if order.metadata.get('broker_order_id') == broker_order_id:
                            oms_order = order
                            break
                    
                    if oms_order:
                        # Update status
                        old_status = oms_order.status
                        new_status = OrderStatus(broker_order.get('status', 'pending'))
                        
                        if old_status != new_status:
                            oms_order.status = new_status
                            oms_order.updated_at = datetime.now()
                            
                            # Update fill information
                            oms_order.filled_quantity = broker_order.get('filled_quantity', 0)
                            oms_order.average_price = broker_order.get('average_price', 0)
                            oms_order.remaining_quantity = oms_order.quantity - oms_order.filled_quantity
                            
                            # Trigger callbacks
                            if new_status == OrderStatus.COMPLETE:
                                await self._trigger_callback('order_filled', oms_order.to_dict())
                            
                            logger.info(f"Order {oms_order.order_id} status updated: {old_status.value} -> {new_status.value}")
                
                # Sleep for monitoring interval
                await asyncio.sleep(5)
                
            except Exception as e:
                logger.error(f"Error monitoring orders: {e}")
                await asyncio.sleep(10)
    
    async def cancel_order(self, order_id: str) -> OrderResponse:
        """Cancel an order"""
        
        if order_id not in self.orders:
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Order not found"
            )
        
        order = self.orders[order_id]
        
        if not order.is_active:
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Order is not active"
            )
        
        # If order hasn't been sent to broker yet, just cancel it locally
        if 'broker_order_id' not in order.metadata:
            order.status = OrderStatus.CANCELLED
            order.updated_at = datetime.now()
            
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.CANCELLED,
                message="Order cancelled"
            )
        
        # Cancel with broker
        broker_order_id = order.metadata['broker_order_id']
        response = await self.broker.cancel_order(broker_order_id)
        
        if response.status == OrderStatus.CANCELLED:
            order.status = OrderStatus.CANCELLED
            order.updated_at = datetime.now()
        
        return response
    
    async def modify_order(self, order_id: str, quantity: Optional[int] = None,
                          price: Optional[float] = None,
                          trigger_price: Optional[float] = None) -> OrderResponse:
        """Modify an order"""
        
        if order_id not in self.orders:
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Order not found"
            )
        
        order = self.orders[order_id]
        
        if not order.is_active:
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Order is not active"
            )
        
        # Update order locally
        if quantity is not None:
            order.quantity = quantity
            order.remaining_quantity = quantity - order.filled_quantity
        
        if price is not None:
            order.price = price
        
        if trigger_price is not None:
            order.trigger_price = trigger_price
        
        order.updated_at = datetime.now()
        
        # If order has been sent to broker, modify it there too
        if 'broker_order_id' in order.metadata:
            broker_order_id = order.metadata['broker_order_id']
            response = await self.broker.modify_order(
                broker_order_id, quantity, price, trigger_price
            )
            return response
        
        return OrderResponse(
            order_id=order_id,
            status=OrderStatus.OPEN,
            message="Order modified"
        )
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID"""
        return self.orders.get(order_id)
    
    def get_orders(self, symbol: Optional[str] = None, 
                  status: Optional[OrderStatus] = None) -> List[Order]:
        """Get orders with optional filters"""
        
        orders = list(self.orders.values())
        
        if symbol:
            orders = [o for o in orders if o.symbol == symbol]
        
        if status:
            orders = [o for o in orders if o.status == status]
        
        return orders
    
    def get_active_orders(self) -> List[Order]:
        """Get all active orders"""
        return [o for o in self.orders.values() if o.is_active]
    
    def get_pending_approvals(self) -> List[Order]:
        """Get orders requiring approval"""
        return [o for o in self.orders.values() if o.requires_approval]
    
    def add_callback(self, event_type: str, callback: Callable):
        """Add callback for events"""
        if event_type in self.callbacks:
            self.callbacks[event_type].append(callback)
    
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
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get OMS statistics"""
        active_orders = len(self.get_active_orders())
        pending_approvals = len(self.get_pending_approvals())
        
        return {
            **self.stats,
            'active_orders': active_orders,
            'pending_approvals': pending_approvals,
            'orders_in_queue': len(self.order_queue),
            'success_rate': (self.stats['successful_orders'] / max(self.stats['total_orders'], 1)) * 100,
            'risk_checks_enabled': len([rc for rc in self.risk_checks if rc.enabled])
        }
    
    def get_risk_summary(self) -> Dict[str, Any]:
        """Get risk management summary"""
        
        total_risk_score = sum(order.risk_score for order in self.orders.values())
        high_risk_orders = len([o for o in self.orders.values() if o.risk_score > 10])
        
        return {
            'total_risk_score': total_risk_score,
            'high_risk_orders': high_risk_orders,
            'risk_violations': self.stats['risk_violations'],
            'orders_requiring_approval': self.stats['orders_requiring_approval'],
            'active_risk_checks': len([rc for rc in self.risk_checks if rc.enabled]),
            'risk_checks_enabled': self.enable_risk_checks
        }