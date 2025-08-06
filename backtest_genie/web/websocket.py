# backtest_genie/web/websocket.py

from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect
from flask import request, current_app
import logging
import asyncio
import json
from datetime import datetime
from typing import Dict, Any, Optional

from .auth import verify_token

logger = logging.getLogger(__name__)

# Initialize SocketIO
socketio = SocketIO(cors_allowed_origins="*", async_mode='threading')

# Active connections tracking
active_connections = {}
room_subscriptions = {}


def authenticate_socket(token: str) -> Optional[Dict[str, Any]]:
    """Authenticate WebSocket connection"""
    try:
        if not token:
            return None
        
        # Remove 'Bearer ' prefix if present
        if token.startswith('Bearer '):
            token = token[7:]
        
        payload = verify_token(token)
        return payload
        
    except Exception as e:
        logger.error(f"Socket authentication error: {e}")
        return None


@socketio.on('connect')
def handle_connect(auth):
    """Handle client connection"""
    try:
        # Authenticate connection
        token = auth.get('token') if auth else None
        user = authenticate_socket(token)
        
        if not user:
            logger.warning(f"Unauthorized WebSocket connection attempt from {request.remote_addr}")
            disconnect()
            return False
        
        # Store connection info
        session_id = request.sid
        active_connections[session_id] = {
            'user_id': user['user_id'],
            'username': user['username'],
            'role': user['role'],
            'connected_at': datetime.now().isoformat(),
            'ip_address': request.remote_addr,
            'rooms': set()
        }
        
        logger.info(f"WebSocket connected: {user['username']} ({session_id})")
        
        # Send welcome message
        emit('connected', {
            'message': 'Connected successfully',
            'user': {
                'username': user['username'],
                'role': user['role']
            },
            'timestamp': datetime.now().isoformat()
        })
        
        return True
        
    except Exception as e:
        logger.error(f"Connection error: {e}")
        disconnect()
        return False


@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    try:
        session_id = request.sid
        
        if session_id in active_connections:
            user_info = active_connections[session_id]
            username = user_info['username']
            
            # Leave all rooms
            for room in user_info['rooms']:
                leave_room(room)
                if room in room_subscriptions:
                    room_subscriptions[room].discard(session_id)
            
            # Remove from active connections
            del active_connections[session_id]
            
            logger.info(f"WebSocket disconnected: {username} ({session_id})")
        
    except Exception as e:
        logger.error(f"Disconnection error: {e}")


@socketio.on('subscribe')
def handle_subscribe(data):
    """Handle room subscription"""
    try:
        session_id = request.sid
        
        if session_id not in active_connections:
            emit('error', {'message': 'Not authenticated'})
            return
        
        room = data.get('room')
        if not room:
            emit('error', {'message': 'Room name required'})
            return
        
        # Check permissions for room
        user_info = active_connections[session_id]
        if not _check_room_permission(user_info, room):
            emit('error', {'message': 'Permission denied for room'})
            return
        
        # Join room
        join_room(room)
        user_info['rooms'].add(room)
        
        # Track room subscriptions
        if room not in room_subscriptions:
            room_subscriptions[room] = set()
        room_subscriptions[room].add(session_id)
        
        logger.info(f"User {user_info['username']} subscribed to room: {room}")
        
        emit('subscribed', {
            'room': room,
            'message': f'Subscribed to {room}',
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Subscription error: {e}")
        emit('error', {'message': 'Subscription failed'})


@socketio.on('unsubscribe')
def handle_unsubscribe(data):
    """Handle room unsubscription"""
    try:
        session_id = request.sid
        
        if session_id not in active_connections:
            emit('error', {'message': 'Not authenticated'})
            return
        
        room = data.get('room')
        if not room:
            emit('error', {'message': 'Room name required'})
            return
        
        # Leave room
        leave_room(room)
        
        user_info = active_connections[session_id]
        user_info['rooms'].discard(room)
        
        # Update room subscriptions
        if room in room_subscriptions:
            room_subscriptions[room].discard(session_id)
        
        logger.info(f"User {user_info['username']} unsubscribed from room: {room}")
        
        emit('unsubscribed', {
            'room': room,
            'message': f'Unsubscribed from {room}',
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Unsubscription error: {e}")
        emit('error', {'message': 'Unsubscription failed'})


@socketio.on('ping')
def handle_ping():
    """Handle ping for connection health check"""
    try:
        session_id = request.sid
        
        if session_id in active_connections:
            emit('pong', {
                'timestamp': datetime.now().isoformat()
            })
        else:
            disconnect()
            
    except Exception as e:
        logger.error(f"Ping error: {e}")


@socketio.on('get_portfolio')
def handle_get_portfolio():
    """Handle real-time portfolio request"""
    try:
        session_id = request.sid
        
        if session_id not in active_connections:
            emit('error', {'message': 'Not authenticated'})
            return
        
        user_info = active_connections[session_id]
        
        # Check permissions
        if 'read' not in user_info.get('permissions', []):
            emit('error', {'message': 'Permission denied'})
            return
        
        # Get portfolio data (placeholder)
        portfolio_data = {
            'total_value': 1000000.0,
            'available_cash': 250000.0,
            'unrealized_pnl': 15000.0,
            'realized_pnl': 5000.0,
            'positions_count': 5,
            'timestamp': datetime.now().isoformat()
        }
        
        emit('portfolio_update', portfolio_data)
        
    except Exception as e:
        logger.error(f"Portfolio request error: {e}")
        emit('error', {'message': 'Failed to get portfolio'})


@socketio.on('get_orders')
def handle_get_orders():
    """Handle real-time orders request"""
    try:
        session_id = request.sid
        
        if session_id not in active_connections:
            emit('error', {'message': 'Not authenticated'})
            return
        
        user_info = active_connections[session_id]
        
        # Check permissions
        if 'read' not in user_info.get('permissions', []):
            emit('error', {'message': 'Permission denied'})
            return
        
        # Get orders data (placeholder)
        orders_data = {
            'orders': [
                {
                    'order_id': 'ORD001',
                    'symbol': 'RELIANCE',
                    'side': 'BUY',
                    'quantity': 100,
                    'status': 'COMPLETE',
                    'timestamp': datetime.now().isoformat()
                }
            ],
            'count': 1,
            'timestamp': datetime.now().isoformat()
        }
        
        emit('orders_update', orders_data)
        
    except Exception as e:
        logger.error(f"Orders request error: {e}")
        emit('error', {'message': 'Failed to get orders'})


def _check_room_permission(user_info: Dict[str, Any], room: str) -> bool:
    """Check if user has permission to join room"""
    try:
        user_role = user_info.get('role', '')
        user_permissions = user_info.get('permissions', [])
        
        # Admin can join any room
        if user_role == 'admin':
            return True
        
        # Define room permissions
        room_permissions = {
            'portfolio': ['read'],
            'orders': ['read'],
            'trades': ['read'],
            'risk': ['read'],
            'admin': ['admin'],
            'system': ['admin']
        }
        
        required_permissions = room_permissions.get(room, ['read'])
        
        # Check if user has required permissions
        return any(perm in user_permissions for perm in required_permissions)
        
    except Exception as e:
        logger.error(f"Permission check error: {e}")
        return False


# Broadcasting functions for external use
def broadcast_portfolio_update(portfolio_data: Dict[str, Any]):
    """Broadcast portfolio update to subscribed clients"""
    try:
        socketio.emit('portfolio_update', portfolio_data, room='portfolio')
        logger.debug("Portfolio update broadcasted")
        
    except Exception as e:
        logger.error(f"Portfolio broadcast error: {e}")


def broadcast_order_update(order_data: Dict[str, Any]):
    """Broadcast order update to subscribed clients"""
    try:
        socketio.emit('order_update', order_data, room='orders')
        logger.debug(f"Order update broadcasted: {order_data.get('order_id', 'Unknown')}")
        
    except Exception as e:
        logger.error(f"Order broadcast error: {e}")


def broadcast_trade_update(trade_data: Dict[str, Any]):
    """Broadcast trade update to subscribed clients"""
    try:
        socketio.emit('trade_update', trade_data, room='trades')
        logger.debug(f"Trade update broadcasted: {trade_data.get('symbol', 'Unknown')}")
        
    except Exception as e:
        logger.error(f"Trade broadcast error: {e}")


def broadcast_risk_alert(risk_data: Dict[str, Any]):
    """Broadcast risk alert to subscribed clients"""
    try:
        socketio.emit('risk_alert', risk_data, room='risk')
        logger.warning(f"Risk alert broadcasted: {risk_data.get('message', 'Unknown')}")
        
    except Exception as e:
        logger.error(f"Risk alert broadcast error: {e}")


def broadcast_system_alert(alert_data: Dict[str, Any]):
    """Broadcast system alert to admin clients"""
    try:
        socketio.emit('system_alert', alert_data, room='admin')
        logger.warning(f"System alert broadcasted: {alert_data.get('message', 'Unknown')}")
        
    except Exception as e:
        logger.error(f"System alert broadcast error: {e}")


def broadcast_market_data(symbol: str, quote_data: Dict[str, Any]):
    """Broadcast market data update"""
    try:
        room = f'market_{symbol}'
        socketio.emit('market_update', {
            'symbol': symbol,
            'data': quote_data,
            'timestamp': datetime.now().isoformat()
        }, room=room)
        
    except Exception as e:
        logger.error(f"Market data broadcast error: {e}")


def get_connection_stats() -> Dict[str, Any]:
    """Get WebSocket connection statistics"""
    try:
        total_connections = len(active_connections)
        
        # Count by role
        role_counts = {}
        for conn in active_connections.values():
            role = conn.get('role', 'unknown')
            role_counts[role] = role_counts.get(role, 0) + 1
        
        # Count room subscriptions
        room_counts = {room: len(subs) for room, subs in room_subscriptions.items()}
        
        return {
            'total_connections': total_connections,
            'connections_by_role': role_counts,
            'room_subscriptions': room_counts,
            'timestamp': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Connection stats error: {e}")
        return {'error': str(e)}


def disconnect_user(username: str) -> bool:
    """Disconnect specific user"""
    try:
        disconnected = False
        
        for session_id, conn_info in list(active_connections.items()):
            if conn_info['username'] == username:
                socketio.disconnect(session_id)
                disconnected = True
        
        return disconnected
        
    except Exception as e:
        logger.error(f"User disconnect error: {e}")
        return False


# Error handler for WebSocket
@socketio.on_error_default
def default_error_handler(e):
    """Default error handler for WebSocket events"""
    logger.error(f"WebSocket error: {e}")
    emit('error', {
        'message': 'An error occurred',
        'timestamp': datetime.now().isoformat()
    })