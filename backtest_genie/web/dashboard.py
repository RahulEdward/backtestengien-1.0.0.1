# backtest_genie/web/dashboard.py

from flask import Blueprint, render_template, request, jsonify, current_app
import logging
from datetime import datetime, timedelta
import asyncio

from .auth import login_required, admin_required, get_current_user

logger = logging.getLogger(__name__)

# Create dashboard blueprint
dashboard_bp = Blueprint('dashboard', __name__, template_folder='templates')


@dashboard_bp.route('/')
@login_required
def index():
    """Main dashboard page"""
    try:
        user = get_current_user()
        
        # Get basic system stats
        stats = {
            'total_orders': 0,
            'active_positions': 0,
            'portfolio_value': 0,
            'daily_pnl': 0
        }
        
        return render_template('dashboard/index.html', 
                             user=user, 
                             stats=stats,
                             page_title='Dashboard')
        
    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/portfolio')
@login_required
def portfolio():
    """Portfolio management page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/portfolio.html',
                             user=user,
                             page_title='Portfolio')
        
    except Exception as e:
        logger.error(f"Portfolio page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/orders')
@login_required
def orders():
    """Order management page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/orders.html',
                             user=user,
                             page_title='Orders')
        
    except Exception as e:
        logger.error(f"Orders page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/trading')
@login_required
def trading():
    """Trading interface page"""
    try:
        user = get_current_user()
        
        # Check if user has trading permissions
        if 'write' not in user.get('permissions', []):
            return render_template('errors/403.html'), 403
        
        return render_template('dashboard/trading.html',
                             user=user,
                             page_title='Trading')
        
    except Exception as e:
        logger.error(f"Trading page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/risk')
@login_required
def risk():
    """Risk management page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/risk.html',
                             user=user,
                             page_title='Risk Management')
        
    except Exception as e:
        logger.error(f"Risk page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/analytics')
@login_required
def analytics():
    """Analytics and reporting page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/analytics.html',
                             user=user,
                             page_title='Analytics')
        
    except Exception as e:
        logger.error(f"Analytics page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/backtest')
@login_required
def backtest():
    """Backtesting interface page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/backtest.html',
                             user=user,
                             page_title='Backtesting')
        
    except Exception as e:
        logger.error(f"Backtest page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/ml')
@login_required
def machine_learning():
    """Machine Learning interface page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/ml.html',
                             user=user,
                             page_title='Machine Learning')
        
    except Exception as e:
        logger.error(f"ML page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/admin')
@admin_required
def admin():
    """Admin dashboard page"""
    try:
        user = get_current_user()
        
        # Get system statistics
        system_stats = {
            'total_users': 3,  # Placeholder
            'active_connections': 0,
            'system_uptime': '99.9%',
            'total_trades_today': 0
        }
        
        return render_template('dashboard/admin.html',
                             user=user,
                             stats=system_stats,
                             page_title='Administration')
        
    except Exception as e:
        logger.error(f"Admin page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/admin/users')
@admin_required
def admin_users():
    """User management page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/admin_users.html',
                             user=user,
                             page_title='User Management')
        
    except Exception as e:
        logger.error(f"Admin users page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/admin/system')
@admin_required
def admin_system():
    """System monitoring page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/admin_system.html',
                             user=user,
                             page_title='System Monitoring')
        
    except Exception as e:
        logger.error(f"Admin system page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/admin/logs')
@admin_required
def admin_logs():
    """System logs page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/admin_logs.html',
                             user=user,
                             page_title='System Logs')
        
    except Exception as e:
        logger.error(f"Admin logs page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/settings')
@login_required
def settings():
    """User settings page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/settings.html',
                             user=user,
                             page_title='Settings')
        
    except Exception as e:
        logger.error(f"Settings page error: {e}")
        return render_template('errors/500.html'), 500


@dashboard_bp.route('/help')
@login_required
def help_page():
    """Help and documentation page"""
    try:
        user = get_current_user()
        
        return render_template('dashboard/help.html',
                             user=user,
                             page_title='Help')
        
    except Exception as e:
        logger.error(f"Help page error: {e}")
        return render_template('errors/500.html'), 500


# AJAX endpoints for dashboard data
@dashboard_bp.route('/api/dashboard-stats')
@login_required
def get_dashboard_stats():
    """Get dashboard statistics"""
    try:
        # This would fetch real data from the system
        stats = {
            'portfolio': {
                'total_value': 1000000.0,
                'daily_pnl': 5000.0,
                'daily_pnl_pct': 0.5,
                'unrealized_pnl': 15000.0,
                'realized_pnl': 8000.0
            },
            'orders': {
                'total_today': 25,
                'completed': 20,
                'pending': 3,
                'cancelled': 2
            },
            'positions': {
                'total_positions': 8,
                'long_positions': 5,
                'short_positions': 3,
                'largest_position': 'RELIANCE'
            },
            'risk': {
                'portfolio_var': 2.5,
                'max_drawdown': -1.2,
                'risk_score': 'MEDIUM',
                'violations': 0
            },
            'timestamp': datetime.now().isoformat()
        }
        
        return jsonify(stats)
        
    except Exception as e:
        logger.error(f"Dashboard stats error: {e}")
        return jsonify({'error': str(e)}), 500


@dashboard_bp.route('/api/recent-trades')
@login_required
def get_recent_trades():
    """Get recent trades for dashboard"""
    try:
        # Mock recent trades data
        trades = [
            {
                'id': 'TRD001',
                'symbol': 'RELIANCE',
                'side': 'BUY',
                'quantity': 100,
                'price': 2500.0,
                'timestamp': (datetime.now() - timedelta(minutes=5)).isoformat(),
                'pnl': 2500.0
            },
            {
                'id': 'TRD002',
                'symbol': 'TCS',
                'side': 'SELL',
                'quantity': 50,
                'price': 3200.0,
                'timestamp': (datetime.now() - timedelta(minutes=15)).isoformat(),
                'pnl': -800.0
            }
        ]
        
        return jsonify({
            'trades': trades,
            'count': len(trades),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Recent trades error: {e}")
        return jsonify({'error': str(e)}), 500


@dashboard_bp.route('/api/market-overview')
@login_required
def get_market_overview():
    """Get market overview data"""
    try:
        # Mock market data
        market_data = {
            'indices': {
                'NIFTY50': {
                    'value': 19500.0,
                    'change': 150.0,
                    'change_pct': 0.77
                },
                'SENSEX': {
                    'value': 65800.0,
                    'change': 450.0,
                    'change_pct': 0.69
                }
            },
            'top_gainers': [
                {'symbol': 'RELIANCE', 'change_pct': 3.2},
                {'symbol': 'TCS', 'change_pct': 2.8},
                {'symbol': 'HDFCBANK', 'change_pct': 2.1}
            ],
            'top_losers': [
                {'symbol': 'ICICIBANK', 'change_pct': -1.8},
                {'symbol': 'KOTAKBANK', 'change_pct': -1.5},
                {'symbol': 'BHARTIARTL', 'change_pct': -1.2}
            ],
            'timestamp': datetime.now().isoformat()
        }
        
        return jsonify(market_data)
        
    except Exception as e:
        logger.error(f"Market overview error: {e}")
        return jsonify({'error': str(e)}), 500


@dashboard_bp.route('/api/alerts')
@login_required
def get_alerts():
    """Get user alerts and notifications"""
    try:
        # Mock alerts data
        alerts = [
            {
                'id': 'ALT001',
                'type': 'INFO',
                'title': 'Order Executed',
                'message': 'Your buy order for RELIANCE has been executed',
                'timestamp': (datetime.now() - timedelta(minutes=2)).isoformat(),
                'read': False
            },
            {
                'id': 'ALT002',
                'type': 'WARNING',
                'title': 'Risk Alert',
                'message': 'Portfolio concentration in tech stocks is high',
                'timestamp': (datetime.now() - timedelta(hours=1)).isoformat(),
                'read': False
            }
        ]
        
        return jsonify({
            'alerts': alerts,
            'unread_count': len([a for a in alerts if not a['read']]),
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Alerts error: {e}")
        return jsonify({'error': str(e)}), 500


@dashboard_bp.route('/api/performance-chart')
@login_required
def get_performance_chart():
    """Get portfolio performance chart data"""
    try:
        # Mock performance data
        dates = []
        values = []
        
        base_date = datetime.now() - timedelta(days=30)
        base_value = 1000000.0
        
        for i in range(30):
            date = base_date + timedelta(days=i)
            # Simulate some portfolio growth with volatility
            daily_return = np.random.normal(0.001, 0.02)  # 0.1% daily return with 2% volatility
            base_value *= (1 + daily_return)
            
            dates.append(date.strftime('%Y-%m-%d'))
            values.append(round(base_value, 2))
        
        return jsonify({
            'dates': dates,
            'values': values,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Performance chart error: {e}")
        return jsonify({'error': str(e)}), 500


# Context processor for dashboard
@dashboard_bp.context_processor
def inject_dashboard_globals():
    """Inject dashboard-specific global variables"""
    return {
        'sidebar_items': [
            {'name': 'Dashboard', 'url': 'dashboard.index', 'icon': 'fas fa-tachometer-alt'},
            {'name': 'Portfolio', 'url': 'dashboard.portfolio', 'icon': 'fas fa-chart-pie'},
            {'name': 'Orders', 'url': 'dashboard.orders', 'icon': 'fas fa-list-alt'},
            {'name': 'Trading', 'url': 'dashboard.trading', 'icon': 'fas fa-exchange-alt'},
            {'name': 'Risk', 'url': 'dashboard.risk', 'icon': 'fas fa-shield-alt'},
            {'name': 'Analytics', 'url': 'dashboard.analytics', 'icon': 'fas fa-chart-line'},
            {'name': 'Backtest', 'url': 'dashboard.backtest', 'icon': 'fas fa-history'},
            {'name': 'ML', 'url': 'dashboard.machine_learning', 'icon': 'fas fa-brain'},
        ],
        'admin_items': [
            {'name': 'Admin', 'url': 'dashboard.admin', 'icon': 'fas fa-cog'},
            {'name': 'Users', 'url': 'dashboard.admin_users', 'icon': 'fas fa-users'},
            {'name': 'System', 'url': 'dashboard.admin_system', 'icon': 'fas fa-server'},
            {'name': 'Logs', 'url': 'dashboard.admin_logs', 'icon': 'fas fa-file-alt'},
        ]
    }