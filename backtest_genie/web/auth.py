# backtest_genie/web/auth.py

from flask import Blueprint, request, jsonify, session, current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from functools import wraps
import jwt
import bcrypt
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Any

logger = logging.getLogger(__name__)

# Create auth blueprint
auth_bp = Blueprint('auth', __name__)

# Rate limiting for auth endpoints
limiter = Limiter(key_func=get_remote_address)

# Mock user database (in production, use proper database)
USERS_DB = {
    'admin': {
        'id': 1,
        'username': 'admin',
        'email': 'admin@backtestgenie.com',
        'password_hash': bcrypt.hashpw('admin123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        'role': 'admin',
        'permissions': ['read', 'write', 'admin'],
        'created_at': datetime.now().isoformat(),
        'last_login': None,
        'active': True
    },
    'trader': {
        'id': 2,
        'username': 'trader',
        'email': 'trader@backtestgenie.com',
        'password_hash': bcrypt.hashpw('trader123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        'role': 'trader',
        'permissions': ['read', 'write'],
        'created_at': datetime.now().isoformat(),
        'last_login': None,
        'active': True
    },
    'viewer': {
        'id': 3,
        'username': 'viewer',
        'email': 'viewer@backtestgenie.com',
        'password_hash': bcrypt.hashpw('viewer123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        'role': 'viewer',
        'permissions': ['read'],
        'created_at': datetime.now().isoformat(),
        'last_login': None,
        'active': True
    }
}


def generate_token(user_data: Dict[str, Any]) -> str:
    """Generate JWT token for user"""
    payload = {
        'user_id': user_data['id'],
        'username': user_data['username'],
        'role': user_data['role'],
        'permissions': user_data['permissions'],
        'exp': datetime.utcnow() + timedelta(seconds=current_app.config['JWT_ACCESS_TOKEN_EXPIRES']),
        'iat': datetime.utcnow()
    }
    
    return jwt.encode(payload, current_app.config['JWT_SECRET_KEY'], algorithm='HS256')


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify JWT token and return user data"""
    try:
        payload = jwt.decode(token, current_app.config['JWT_SECRET_KEY'], algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        return None
    except jwt.InvalidTokenError:
        logger.warning("Invalid token")
        return None


def get_current_user() -> Optional[Dict[str, Any]]:
    """Get current user from session or token"""
    # Try session first
    if 'user_id' in session:
        user_id = session['user_id']
        for user in USERS_DB.values():
            if user['id'] == user_id:
                return user
    
    # Try Authorization header
    auth_header = request.headers.get('Authorization')
    if auth_header and auth_header.startswith('Bearer '):
        token = auth_header.split(' ')[1]
        payload = verify_token(token)
        if payload:
            return payload
    
    return None


def login_required(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Decorator to require admin role"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login'))
        
        if user.get('role') != 'admin':
            if request.is_json:
                return jsonify({'error': 'Admin access required'}), 403
            return jsonify({'error': 'Forbidden'}), 403
        
        return f(*args, **kwargs)
    return decorated_function


def permission_required(permission: str):
    """Decorator to require specific permission"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.is_json:
                    return jsonify({'error': 'Authentication required'}), 401
                return redirect(url_for('auth.login'))
            
            if permission not in user.get('permissions', []):
                if request.is_json:
                    return jsonify({'error': f'Permission {permission} required'}), 403
                return jsonify({'error': 'Forbidden'}), 403
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


@auth_bp.route('/login', methods=['POST'])
@limiter.limit("5 per minute")
def login():
    """User login endpoint"""
    try:
        data = request.get_json()
        
        if not data or 'username' not in data or 'password' not in data:
            return jsonify({'error': 'Username and password required'}), 400
        
        username = data['username']
        password = data['password']
        
        # Find user
        user = USERS_DB.get(username)
        if not user:
            logger.warning(f"Login attempt with invalid username: {username}")
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Check if user is active
        if not user.get('active', True):
            logger.warning(f"Login attempt with inactive user: {username}")
            return jsonify({'error': 'Account is inactive'}), 401
        
        # Verify password
        if not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            logger.warning(f"Login attempt with invalid password for user: {username}")
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Update last login
        user['last_login'] = datetime.now().isoformat()
        
        # Generate token
        token = generate_token(user)
        
        # Set session
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        
        logger.info(f"User {username} logged in successfully")
        
        return jsonify({
            'message': 'Login successful',
            'token': token,
            'user': {
                'id': user['id'],
                'username': user['username'],
                'email': user['email'],
                'role': user['role'],
                'permissions': user['permissions']
            },
            'expires_in': current_app.config['JWT_ACCESS_TOKEN_EXPIRES']
        })
        
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({'error': 'Login failed'}), 500


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    """User logout endpoint"""
    try:
        username = session.get('username', 'Unknown')
        
        # Clear session
        session.clear()
        
        logger.info(f"User {username} logged out")
        
        return jsonify({'message': 'Logout successful'})
        
    except Exception as e:
        logger.error(f"Logout error: {e}")
        return jsonify({'error': 'Logout failed'}), 500


@auth_bp.route('/me', methods=['GET'])
@login_required
def get_current_user_info():
    """Get current user information"""
    try:
        user = get_current_user()
        
        return jsonify({
            'user': {
                'id': user['id'],
                'username': user['username'],
                'email': user['email'],
                'role': user['role'],
                'permissions': user['permissions'],
                'last_login': user.get('last_login'),
                'active': user.get('active', True)
            }
        })
        
    except Exception as e:
        logger.error(f"Error getting user info: {e}")
        return jsonify({'error': 'Failed to get user info'}), 500


@auth_bp.route('/refresh', methods=['POST'])
@login_required
def refresh_token():
    """Refresh JWT token"""
    try:
        user = get_current_user()
        
        # Generate new token
        token = generate_token(user)
        
        return jsonify({
            'token': token,
            'expires_in': current_app.config['JWT_ACCESS_TOKEN_EXPIRES']
        })
        
    except Exception as e:
        logger.error(f"Token refresh error: {e}")
        return jsonify({'error': 'Token refresh failed'}), 500


@auth_bp.route('/change-password', methods=['POST'])
@login_required
@limiter.limit("3 per minute")
def change_password():
    """Change user password"""
    try:
        data = request.get_json()
        
        if not data or 'current_password' not in data or 'new_password' not in data:
            return jsonify({'error': 'Current password and new password required'}), 400
        
        user = get_current_user()
        username = user['username']
        current_password = data['current_password']
        new_password = data['new_password']
        
        # Validate new password
        if len(new_password) < 8:
            return jsonify({'error': 'New password must be at least 8 characters'}), 400
        
        # Get user from database
        db_user = USERS_DB.get(username)
        if not db_user:
            return jsonify({'error': 'User not found'}), 404
        
        # Verify current password
        if not bcrypt.checkpw(current_password.encode('utf-8'), db_user['password_hash'].encode('utf-8')):
            return jsonify({'error': 'Current password is incorrect'}), 401
        
        # Hash new password
        new_password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        # Update password
        db_user['password_hash'] = new_password_hash
        
        logger.info(f"Password changed for user: {username}")
        
        return jsonify({'message': 'Password changed successfully'})
        
    except Exception as e:
        logger.error(f"Password change error: {e}")
        return jsonify({'error': 'Password change failed'}), 500


@auth_bp.route('/users', methods=['GET'])
@admin_required
def list_users():
    """List all users (admin only)"""
    try:
        users = []
        for user in USERS_DB.values():
            users.append({
                'id': user['id'],
                'username': user['username'],
                'email': user['email'],
                'role': user['role'],
                'permissions': user['permissions'],
                'created_at': user['created_at'],
                'last_login': user.get('last_login'),
                'active': user.get('active', True)
            })
        
        return jsonify({
            'users': users,
            'count': len(users)
        })
        
    except Exception as e:
        logger.error(f"Error listing users: {e}")
        return jsonify({'error': 'Failed to list users'}), 500


@auth_bp.route('/users', methods=['POST'])
@admin_required
@limiter.limit("10 per hour")
def create_user():
    """Create new user (admin only)"""
    try:
        data = request.get_json()
        
        required_fields = ['username', 'email', 'password', 'role']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        username = data['username']
        email = data['email']
        password = data['password']
        role = data['role']
        
        # Validate inputs
        if username in USERS_DB:
            return jsonify({'error': 'Username already exists'}), 409
        
        if len(password) < 8:
            return jsonify({'error': 'Password must be at least 8 characters'}), 400
        
        if role not in ['admin', 'trader', 'viewer']:
            return jsonify({'error': 'Invalid role'}), 400
        
        # Set permissions based on role
        permissions_map = {
            'admin': ['read', 'write', 'admin'],
            'trader': ['read', 'write'],
            'viewer': ['read']
        }
        
        # Hash password
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        # Create user
        new_user_id = max([user['id'] for user in USERS_DB.values()]) + 1
        
        new_user = {
            'id': new_user_id,
            'username': username,
            'email': email,
            'password_hash': password_hash,
            'role': role,
            'permissions': permissions_map[role],
            'created_at': datetime.now().isoformat(),
            'last_login': None,
            'active': True
        }
        
        USERS_DB[username] = new_user
        
        logger.info(f"New user created: {username} with role {role}")
        
        return jsonify({
            'message': 'User created successfully',
            'user': {
                'id': new_user['id'],
                'username': new_user['username'],
                'email': new_user['email'],
                'role': new_user['role'],
                'permissions': new_user['permissions']
            }
        }), 201
        
    except Exception as e:
        logger.error(f"User creation error: {e}")
        return jsonify({'error': 'User creation failed'}), 500


@auth_bp.route('/users/<username>/activate', methods=['POST'])
@admin_required
def activate_user(username):
    """Activate user account (admin only)"""
    try:
        user = USERS_DB.get(username)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        user['active'] = True
        
        logger.info(f"User activated: {username}")
        
        return jsonify({'message': f'User {username} activated successfully'})
        
    except Exception as e:
        logger.error(f"User activation error: {e}")
        return jsonify({'error': 'User activation failed'}), 500


@auth_bp.route('/users/<username>/deactivate', methods=['POST'])
@admin_required
def deactivate_user(username):
    """Deactivate user account (admin only)"""
    try:
        user = USERS_DB.get(username)
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        if user['role'] == 'admin':
            return jsonify({'error': 'Cannot deactivate admin user'}), 403
        
        user['active'] = False
        
        logger.info(f"User deactivated: {username}")
        
        return jsonify({'message': f'User {username} deactivated successfully'})
        
    except Exception as e:
        logger.error(f"User deactivation error: {e}")
        return jsonify({'error': 'User deactivation failed'}), 500


# Session management
@auth_bp.route('/sessions', methods=['GET'])
@admin_required
def list_active_sessions():
    """List active sessions (admin only)"""
    try:
        # This would implement actual session tracking
        # For now, return placeholder
        return jsonify({
            'active_sessions': [
                {
                    'session_id': 'session_123',
                    'username': 'admin',
                    'ip_address': '127.0.0.1',
                    'user_agent': 'Mozilla/5.0...',
                    'login_time': datetime.now().isoformat(),
                    'last_activity': datetime.now().isoformat()
                }
            ],
            'count': 1
        })
        
    except Exception as e:
        logger.error(f"Error listing sessions: {e}")
        return jsonify({'error': 'Failed to list sessions'}), 500


# Error handlers for auth blueprint
@auth_bp.errorhandler(429)
def auth_ratelimit_error(error):
    return jsonify({
        'error': 'Too many authentication attempts',
        'message': 'Please try again later',
        'retry_after': error.retry_after
    }), 429