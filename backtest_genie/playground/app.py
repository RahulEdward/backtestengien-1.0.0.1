# backtest_genie/playground/app.py

from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
from flask_socketio import SocketIO
import logging
import os
from datetime import datetime

from .routes import playground_bp
from .demo_data import DemoDataGenerator
from ..web.websocket import socketio

logger = logging.getLogger(__name__)


def create_playground_app():
    """Create Flask playground application"""
    
    app = Flask(__name__, 
                template_folder='templates',
                static_folder='static')
    
    # Configuration for playground
    app.config.update({
        'SECRET_KEY': 'playground-demo-key-not-for-production',
        'DEBUG': True,
        'TESTING': False,
        'PLAYGROUND_MODE': True,
        'DEMO_DATA_ENABLED': True,
        'MAX_CONTENT_LENGTH': 16 * 1024 * 1024,  # 16MB
        'LIVE_TRADING_ENABLED': True,
        'BROKER_CONNECTIONS_ENABLED': True,
    })
    
    # Initialize extensions
    CORS(app, origins="*")
    socketio.init_app(app, cors_allowed_origins="*", async_mode='threading')
    
    # Initialize demo data generator
    app.demo_data = DemoDataGenerator()
    
    # Initialize broker manager
    import asyncio
    from .broker_manager import broker_manager
    
    @app.before_first_request
    def initialize_brokers():
        """Initialize broker connections on startup"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(broker_manager.initialize_brokers())
        
        # Start health check task
        asyncio.create_task(periodic_health_check())
    
    async def periodic_health_check():
        """Periodic health check for broker connections"""
        while True:
            await asyncio.sleep(30)  # Check every 30 seconds
            await broker_manager.health_check()
    
    # Register blueprints
    app.register_blueprint(playground_bp, url_prefix='/playground')
    
    # Main playground route
    @app.route('/')
    def index():
        """Main playground interface"""
        return render_template('playground/index.html',
                             title='Backtest Genie Playground',
                             features=get_feature_list())
    
    # API status for playground
    @app.route('/api/playground/status')
    def playground_status():
        """Playground API status"""
        return jsonify({
            'status': 'online',
            'mode': 'playground',
            'version': '1.0.0',
            'features_available': len(get_feature_list()),
            'demo_data': True,
            'timestamp': datetime.now().isoformat()
        })
    
    # Health check
    @app.route('/health')
    def health():
        """Health check endpoint"""
        return jsonify({
            'status': 'healthy',
            'mode': 'playground',
            'timestamp': datetime.now().isoformat()
        })
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return render_template('playground/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Playground error: {error}")
        return render_template('playground/500.html'), 500
    
    # Context processor
    @app.context_processor
    def inject_playground_globals():
        return {
            'app_name': 'Backtest Genie Playground',
            'version': '1.0.0',
            'current_time': datetime.now(),
            'playground_mode': True
        }
    
    logger.info("Playground application created successfully")
    return app


def get_feature_list():
    """Get list of available features in playground"""
    return [
        {
            'id': 'risk_management',
            'name': 'Risk Management',
            'description': 'VaR, CVaR, Stress Testing, Portfolio Analytics',
            'icon': 'fas fa-shield-alt',
            'category': 'Risk',
            'demo_available': True
        },
        {
            'id': 'broker_integration',
            'name': 'Broker Integration',
            'description': 'Multi-broker support, Order Management, Paper Trading',
            'icon': 'fas fa-exchange-alt',
            'category': 'Trading',
            'demo_available': True
        },
        {
            'id': 'machine_learning',
            'name': 'Machine Learning',
            'description': 'RL Agents, Deep Learning, Ensemble Models',
            'icon': 'fas fa-brain',
            'category': 'AI/ML',
            'demo_available': True
        },
        {
            'id': 'market_simulation',
            'name': 'Market Simulation',
            'description': 'Realistic market conditions, Liquidity modeling',
            'icon': 'fas fa-chart-line',
            'category': 'Simulation',
            'demo_available': True
        },
        {
            'id': 'data_management',
            'name': 'Data Management',
            'description': 'Multi-source data, Sentiment analysis, Fundamentals',
            'icon': 'fas fa-database',
            'category': 'Data',
            'demo_available': True
        },
        {
            'id': 'backtesting',
            'name': 'Backtesting Engine',
            'description': 'High-performance backtesting with realistic costs',
            'icon': 'fas fa-history',
            'category': 'Testing',
            'demo_available': True
        },
        {
            'id': 'portfolio_optimization',
            'name': 'Portfolio Optimization',
            'description': 'Risk parity, Kelly criterion, Modern portfolio theory',
            'icon': 'fas fa-chart-pie',
            'category': 'Optimization',
            'demo_available': True
        },
        {
            'id': 'real_time_monitoring',
            'name': 'Real-time Monitoring',
            'description': 'Live dashboards, Alerts, Performance tracking',
            'icon': 'fas fa-tachometer-alt',
            'category': 'Monitoring',
            'demo_available': True
        }
    ]