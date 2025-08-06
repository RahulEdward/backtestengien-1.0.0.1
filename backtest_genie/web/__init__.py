# backtest_genie/web/__init__.py

from .app import create_app
from .api import api_bp
from .dashboard import dashboard_bp
from .auth import auth_bp, login_required, admin_required
from .websocket import socketio

__all__ = [
    'create_app',
    'api_bp',
    'dashboard_bp', 
    'auth_bp',
    'login_required',
    'admin_required',
    'socketio'
]