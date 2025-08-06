# backtest_genie/web/app.py

from flask import Flask, render_template, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO
import logging
import os
from datetime import datetime

from .api import api_bp
from .dashboard import dashboard_bp
from .auth import auth_bp
from .websocket import socketio
from ..infrastructure.database import DatabaseManager
from ..infrastructure.cache import CacheManager

logger = logging.getLogger(__name__)


def create_app(config=None):
    """Create Flask application with all components"""
    
    app = Flask(__name__)
    
    # Configuration
    app.config.update({
        'SECRET_KEY': os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production'),
        'SQLALCHEMY_DATABASE_URI': os.environ.get('DATABASE_URL', 'sqlite:///backtest_genie.db'),
        'SQLALCHEMY_TRACK_MODIFICATIONS': False,
        'REDIS_URL': os.environ.get('REDIS_URL', 'redis://localhost:6379/0'),
        'JWT_SECRET_KEY': os.environ.get('JWT_SECRET_KEY', 'jwt-secret-change-in-production'),
        'JWT_ACCESS_TOKEN_EXPIRES': 3600,  # 1 hour
        'CORS_ORIGINS': os.environ.get('CORS_ORIGINS', '*').split(','),
        'MAX_CONTENT_LENGTH': 16 * 1024 * 1024,  # 16MB max file upload
        'RATELIMIT_STORAGE_URL': os.environ.get('REDIS_URL', 'redis://localhost:6379/1'),
    })
    
    if config:
        app.config.update(config)
    
    # Initialize extensions
    CORS(app, origins=app.config['CORS_ORIGINS'])
    socketio.init_app(app, cors_allowed_origins=app.config['CORS_ORIGINS'])
    
    # Initialize infrastructure
    try:
        db_manager = DatabaseManager(app.config['SQLALCHEMY_DATABASE_URI'])
        cache_manager = CacheManager(app.config['REDIS_URL'])
        
        # Store in app context
        app.db_manager = db_manager
        app.cache_manager = cache_manager
        
    except Exception as e:
        logger.error(f"Failed to initialize infrastructure: {e}")
    
    # Register blueprints
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(api_bp, url_prefix='/api/v1')
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        if '/api/' in str(error):
            return jsonify({'error': 'Endpoint not found'}), 404
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal server error: {error}")
        if '/api/' in str(error):
            return jsonify({'error': 'Internal server error'}), 500
        return render_template('errors/500.html'), 500
    
    @app.errorhandler(429)
    def ratelimit_handler(e):
        return jsonify({'error': 'Rate limit exceeded', 'retry_after': e.retry_after}), 429
    
    # Health check endpoint
    @app.route('/health')
    def health_check():
        """Health check endpoint for load balancers"""
        try:
            # Check database connection
            db_status = app.db_manager.health_check() if hasattr(app, 'db_manager') else False
            
            # Check cache connection
            cache_status = app.cache_manager.health_check() if hasattr(app, 'cache_manager') else False
            
            status = {
                'status': 'healthy' if db_status and cache_status else 'unhealthy',
                'timestamp': datetime.now().isoformat(),
                'version': '1.0.0',
                'components': {
                    'database': 'healthy' if db_status else 'unhealthy',
                    'cache': 'healthy' if cache_status else 'unhealthy'
                }
            }
            
            return jsonify(status), 200 if status['status'] == 'healthy' else 503
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return jsonify({
                'status': 'unhealthy',
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }), 503
    
    # Root endpoint
    @app.route('/')
    def index():
        """Main dashboard page"""
        return render_template('dashboard/index.html')
    
    # API documentation
    @app.route('/docs')
    def api_docs():
        """API documentation page"""
        return render_template('docs/api.html')
    
    # WebSocket test page
    @app.route('/ws-test')
    def websocket_test():
        """WebSocket test page"""
        return render_template('test/websocket.html')
    
    # Context processors
    @app.context_processor
    def inject_globals():
        """Inject global variables into templates"""
        return {
            'app_name': 'Backtest Genie',
            'version': '1.0.0',
            'current_time': datetime.now(),
            'environment': os.environ.get('FLASK_ENV', 'development')
        }
    
    # Before request handlers
    @app.before_request
    def log_request():
        """Log incoming requests"""
        if not app.config.get('TESTING'):
            logger.info(f"Request: {request.method} {request.path}")
    
    # After request handlers
    @app.after_request
    def after_request(response):
        """Add security headers"""
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        
        if app.config.get('FLASK_ENV') == 'production':
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        
        return response
    
    logger.info("Flask application created successfully")
    return app


def create_production_app():
    """Create production-ready Flask application"""
    
    production_config = {
        'DEBUG': False,
        'TESTING': False,
        'ENV': 'production',
        'PROPAGATE_EXCEPTIONS': True,
        'PREFERRED_URL_SCHEME': 'https',
        'SESSION_COOKIE_SECURE': True,
        'SESSION_COOKIE_HTTPONLY': True,
        'SESSION_COOKIE_SAMESITE': 'Lax',
        'PERMANENT_SESSION_LIFETIME': 3600,  # 1 hour
    }
    
    return create_app(production_config)


def create_development_app():
    """Create development Flask application"""
    
    development_config = {
        'DEBUG': True,
        'TESTING': False,
        'ENV': 'development',
    }
    
    return create_app(development_config)