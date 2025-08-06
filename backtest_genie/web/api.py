# backtest_genie/web/api.py

from flask import Blueprint, request, jsonify, current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

from .auth import login_required, admin_required, get_current_user
from ..brokers import BrokerManager, OrderManagementSystem
from ..risk.manager import RiskManager
from ..ml.reinforcement_learning import RLPortfolioManager
from ..data.sentiment_analysis import SentimentDataManager

logger = logging.getLogger(__name__)

# Create API blueprint
api_bp = Blueprint('api', __name__)

# Rate limiting
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["1000 per hour", "100 per minute"]
)


@api_bp.route('/status', methods=['GET'])
def api_status():
    """Get API status and version"""
    return jsonify({
        'status': 'online',
        'version': '1.0.0',
        'timestamp': datetime.now().isoformat(),
        'endpoints': {
            'brokers': '/api/v1/brokers',
            'orders': '/api/v1/orders',
            'portfolio': '/api/v1/portfolio',
            'risk': '/api/v1/risk',
            'ml': '/api/v1/ml',
            'data': '/api/v1/data'
        }
    })


# Broker Management Endpoints
@api_bp.route('/brokers', methods=['GET'])
@login_required
def get_brokers():
    """Get all configured brokers"""
    try:
        broker_manager = current_app.broker_manager
        system_status = broker_manager.get_system_status()
        broker_status = broker_manager.get_broker_status()
        
        return jsonify({
            'system_status': system_status,
            'brokers': {name: status.to_dict() for name, status in broker_status.items()},
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting brokers: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/brokers/<broker_name>/connect', methods=['POST'])
@login_required
@limiter.limit("10 per minute")
def connect_broker(broker_name):
    """Connect to specific broker"""
    try:
        broker_manager = current_app.broker_manager
        broker = broker_manager.get_broker(broker_name)
        
        if not broker:
            return jsonify({'error': 'Broker not found'}), 404
        
        # Connect asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        connected = loop.run_until_complete(broker.connect())
        loop.close()
        
        return jsonify({
            'broker': broker_name,
            'connected': connected,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error connecting to broker {broker_name}: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/brokers/<broker_name>/disconnect', methods=['POST'])
@login_required
def disconnect_broker(broker_name):
    """Disconnect from specific broker"""
    try:
        broker_manager = current_app.broker_manager
        broker = broker_manager.get_broker(broker_name)
        
        if not broker:
            return jsonify({'error': 'Broker not found'}), 404
        
        # Disconnect asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        disconnected = loop.run_until_complete(broker.disconnect())
        loop.close()
        
        return jsonify({
            'broker': broker_name,
            'disconnected': disconnected,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error disconnecting from broker {broker_name}: {e}")
        return jsonify({'error': str(e)}), 500


# Order Management Endpoints
@api_bp.route('/orders', methods=['GET'])
@login_required
def get_orders():
    """Get all orders"""
    try:
        oms = current_app.oms
        
        # Get query parameters
        symbol = request.args.get('symbol')
        status = request.args.get('status')
        limit = int(request.args.get('limit', 100))
        
        orders = oms.get_orders(symbol=symbol, status=status)
        
        # Limit results
        orders = orders[:limit]
        
        return jsonify({
            'orders': [order.to_dict() for order in orders],
            'count': len(orders),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting orders: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/orders', methods=['POST'])
@login_required
@limiter.limit("100 per minute")
def place_order():
    """Place a new order"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['symbol', 'exchange', 'side', 'quantity', 'order_type']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        oms = current_app.oms
        user = get_current_user()
        
        # Add user context to order
        data['metadata'] = data.get('metadata', {})
        data['metadata']['user_id'] = user.get('id')
        data['metadata']['user_name'] = user.get('username')
        
        # Place order asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        response = loop.run_until_complete(oms.place_order(
            symbol=data['symbol'],
            exchange=data['exchange'],
            side=data['side'],
            quantity=data['quantity'],
            order_type=data['order_type'],
            price=data.get('price'),
            trigger_price=data.get('trigger_price'),
            product=data.get('product', 'MIS'),
            validity=data.get('validity', 'DAY'),
            tag=data.get('tag'),
            metadata=data.get('metadata')
        ))
        
        loop.close()
        
        return jsonify({
            'order_id': response.order_id,
            'status': response.status.value,
            'message': response.message,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error placing order: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/orders/<order_id>', methods=['GET'])
@login_required
def get_order(order_id):
    """Get specific order details"""
    try:
        oms = current_app.oms
        order = oms.get_order(order_id)
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        return jsonify({
            'order': order.to_dict(),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting order {order_id}: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/orders/<order_id>/cancel', methods=['POST'])
@login_required
@limiter.limit("50 per minute")
def cancel_order(order_id):
    """Cancel an order"""
    try:
        oms = current_app.oms
        
        # Cancel order asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        response = loop.run_until_complete(oms.cancel_order(order_id))
        loop.close()
        
        return jsonify({
            'order_id': response.order_id,
            'status': response.status.value,
            'message': response.message,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error cancelling order {order_id}: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/orders/pending-approvals', methods=['GET'])
@login_required
def get_pending_approvals():
    """Get orders requiring approval"""
    try:
        oms = current_app.oms
        pending_orders = oms.get_pending_approvals()
        
        return jsonify({
            'pending_orders': [order.to_dict() for order in pending_orders],
            'count': len(pending_orders),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting pending approvals: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/orders/<order_id>/approve', methods=['POST'])
@admin_required
@limiter.limit("20 per minute")
def approve_order(order_id):
    """Approve a pending order"""
    try:
        oms = current_app.oms
        user = get_current_user()
        
        # Approve order asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        approved = loop.run_until_complete(oms.approve_order(order_id, user.get('username')))
        loop.close()
        
        return jsonify({
            'order_id': order_id,
            'approved': approved,
            'approved_by': user.get('username'),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error approving order {order_id}: {e}")
        return jsonify({'error': str(e)}), 500


# Portfolio Endpoints
@api_bp.route('/portfolio', methods=['GET'])
@login_required
def get_portfolio():
    """Get portfolio summary"""
    try:
        broker_manager = current_app.broker_manager
        
        # Get consolidated portfolio asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        portfolio = loop.run_until_complete(broker_manager.get_consolidated_portfolio())
        loop.close()
        
        return jsonify({
            'portfolio': {
                'total_value': portfolio.total_value,
                'available_cash': portfolio.available_cash,
                'used_margin': portfolio.used_margin,
                'unrealized_pnl': portfolio.unrealized_pnl,
                'realized_pnl': portfolio.realized_pnl,
                'total_pnl': portfolio.total_pnl,
                'margin_utilization': portfolio.margin_utilization,
                'positions_count': len(portfolio.positions)
            },
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting portfolio: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/portfolio/positions', methods=['GET'])
@login_required
def get_positions():
    """Get current positions"""
    try:
        broker_manager = current_app.broker_manager
        
        # Get positions asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        portfolio = loop.run_until_complete(broker_manager.get_consolidated_portfolio())
        loop.close()
        
        positions_data = []
        for position in portfolio.positions:
            positions_data.append({
                'symbol': position.symbol,
                'exchange': position.exchange.value,
                'product': position.product.value,
                'quantity': position.quantity,
                'average_price': position.average_price,
                'last_price': position.last_price,
                'market_value': position.market_value,
                'pnl': position.pnl,
                'unrealized_pnl': position.unrealized_pnl,
                'realized_pnl': position.realized_pnl,
                'is_long': position.is_long,
                'is_short': position.is_short
            })
        
        return jsonify({
            'positions': positions_data,
            'count': len(positions_data),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting positions: {e}")
        return jsonify({'error': str(e)}), 500


# Risk Management Endpoints
@api_bp.route('/risk/report', methods=['GET'])
@login_required
def get_risk_report():
    """Get comprehensive risk report"""
    try:
        risk_manager = current_app.risk_manager
        
        # This would need actual portfolio data
        # For now, return a placeholder
        return jsonify({
            'risk_report': {
                'status': 'healthy',
                'total_risk_score': 0,
                'violations': [],
                'recommendations': []
            },
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting risk report: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/risk/limits', methods=['GET'])
@login_required
def get_risk_limits():
    """Get current risk limits"""
    try:
        oms = current_app.oms
        
        return jsonify({
            'risk_limits': {
                'max_orders_per_second': oms.max_orders_per_second,
                'max_orders_per_minute': oms.max_orders_per_minute,
                'require_approval_threshold': oms.require_approval_threshold,
                'enable_risk_checks': oms.enable_risk_checks
            },
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting risk limits: {e}")
        return jsonify({'error': str(e)}), 500


# Market Data Endpoints
@api_bp.route('/market/quote/<symbol>', methods=['GET'])
@login_required
@limiter.limit("1000 per minute")
def get_quote(symbol):
    """Get real-time quote for symbol"""
    try:
        exchange = request.args.get('exchange', 'NSE')
        broker_manager = current_app.broker_manager
        active_broker = broker_manager.get_active_broker()
        
        if not active_broker:
            return jsonify({'error': 'No active broker available'}), 503
        
        # Get quote asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        quote = loop.run_until_complete(active_broker.get_quote(symbol, exchange))
        loop.close()
        
        return jsonify({
            'quote': quote.to_dict(),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting quote for {symbol}: {e}")
        return jsonify({'error': str(e)}), 500


# Statistics Endpoints
@api_bp.route('/stats/oms', methods=['GET'])
@login_required
def get_oms_stats():
    """Get OMS statistics"""
    try:
        oms = current_app.oms
        stats = oms.get_statistics()
        risk_summary = oms.get_risk_summary()
        
        return jsonify({
            'oms_stats': stats,
            'risk_summary': risk_summary,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting OMS stats: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/stats/brokers', methods=['GET'])
@login_required
def get_broker_stats():
    """Get broker performance statistics"""
    try:
        broker_manager = current_app.broker_manager
        performance_metrics = broker_manager.get_performance_metrics()
        
        return jsonify({
            'broker_stats': performance_metrics,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting broker stats: {e}")
        return jsonify({'error': str(e)}), 500


# System Administration Endpoints
@api_bp.route('/admin/system-status', methods=['GET'])
@admin_required
def get_system_status():
    """Get comprehensive system status"""
    try:
        broker_manager = current_app.broker_manager
        system_status = broker_manager.get_system_status()
        
        # Add additional system information
        system_info = {
            'system_status': system_status,
            'uptime': datetime.now().isoformat(),
            'memory_usage': 'N/A',  # Would implement actual memory monitoring
            'cpu_usage': 'N/A',     # Would implement actual CPU monitoring
            'disk_usage': 'N/A',    # Would implement actual disk monitoring
            'active_connections': 'N/A'
        }
        
        return jsonify(system_info)
        
    except Exception as e:
        logger.error(f"Error getting system status: {e}")
        return jsonify({'error': str(e)}), 500


@api_bp.route('/admin/logs', methods=['GET'])
@admin_required
def get_logs():
    """Get recent system logs"""
    try:
        # This would implement actual log retrieval
        # For now, return placeholder
        return jsonify({
            'logs': [
                {
                    'timestamp': datetime.now().isoformat(),
                    'level': 'INFO',
                    'message': 'System running normally',
                    'component': 'api'
                }
            ],
            'count': 1,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Error getting logs: {e}")
        return jsonify({'error': str(e)}), 500


# Error handlers for API blueprint
@api_bp.errorhandler(400)
def bad_request(error):
    return jsonify({'error': 'Bad request', 'message': str(error)}), 400


@api_bp.errorhandler(401)
def unauthorized(error):
    return jsonify({'error': 'Unauthorized', 'message': 'Authentication required'}), 401


@api_bp.errorhandler(403)
def forbidden(error):
    return jsonify({'error': 'Forbidden', 'message': 'Insufficient permissions'}), 403


@api_bp.errorhandler(429)
def ratelimit_error(error):
    return jsonify({
        'error': 'Rate limit exceeded',
        'message': 'Too many requests',
        'retry_after': error.retry_after
    }), 429