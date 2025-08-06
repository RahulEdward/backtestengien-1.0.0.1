# backtest_genie/monitoring/metrics.py

import time
import psutil
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from collections import defaultdict, deque
import logging
import json

try:
    from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logger.warning("Prometheus client not available. Install with: pip install prometheus-client")

logger = logging.getLogger(__name__)


@dataclass
class MetricPoint:
    """Individual metric data point"""
    name: str
    value: float
    timestamp: datetime
    labels: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'value': self.value,
            'timestamp': self.timestamp.isoformat(),
            'labels': self.labels
        }


class MetricsCollector:
    """Comprehensive metrics collection system"""
    
    def __init__(self, collection_interval: int = 60):
        self.collection_interval = collection_interval
        self.metrics_history = defaultdict(lambda: deque(maxlen=1000))
        self.custom_metrics = {}
        self.collectors = []
        self.running = False
        self.collection_thread = None
        
        # System metrics
        self.system_metrics = {
            'cpu_usage': 0.0,
            'memory_usage': 0.0,
            'disk_usage': 0.0,
            'network_io': {'bytes_sent': 0, 'bytes_recv': 0},
            'process_count': 0
        }
        
        # Application metrics
        self.app_metrics = {
            'orders_per_minute': 0,
            'trades_per_minute': 0,
            'api_requests_per_minute': 0,
            'active_connections': 0,
            'error_rate': 0.0,
            'response_time_avg': 0.0
        }
        
        # Business metrics
        self.business_metrics = {
            'total_portfolio_value': 0.0,
            'daily_pnl': 0.0,
            'total_trades_today': 0,
            'active_positions': 0,
            'risk_violations': 0
        }
        
        logger.info("Metrics collector initialized")
    
    def start_collection(self):
        """Start metrics collection in background thread"""
        if self.running:
            logger.warning("Metrics collection already running")
            return
        
        self.running = True
        self.collection_thread = threading.Thread(target=self._collection_loop, daemon=True)
        self.collection_thread.start()
        
        logger.info("Metrics collection started")
    
    def stop_collection(self):
        """Stop metrics collection"""
        self.running = False
        if self.collection_thread:
            self.collection_thread.join(timeout=5)
        
        logger.info("Metrics collection stopped")
    
    def _collection_loop(self):
        """Main collection loop"""
        while self.running:
            try:
                self._collect_system_metrics()
                self._collect_application_metrics()
                self._collect_business_metrics()
                self._run_custom_collectors()
                
                time.sleep(self.collection_interval)
                
            except Exception as e:
                logger.error(f"Metrics collection error: {e}")
                time.sleep(self.collection_interval)
    
    def _collect_system_metrics(self):
        """Collect system-level metrics"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            self.record_metric('system_cpu_usage', cpu_percent, {'type': 'percentage'})
            
            # Memory usage
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            self.record_metric('system_memory_usage', memory_percent, {'type': 'percentage'})
            self.record_metric('system_memory_available', memory.available, {'type': 'bytes'})
            
            # Disk usage
            disk = psutil.disk_usage('/')
            disk_percent = (disk.used / disk.total) * 100
            self.record_metric('system_disk_usage', disk_percent, {'type': 'percentage'})
            self.record_metric('system_disk_free', disk.free, {'type': 'bytes'})
            
            # Network I/O
            network = psutil.net_io_counters()
            self.record_metric('system_network_bytes_sent', network.bytes_sent, {'type': 'bytes'})
            self.record_metric('system_network_bytes_recv', network.bytes_recv, {'type': 'bytes'})
            
            # Process count
            process_count = len(psutil.pids())
            self.record_metric('system_process_count', process_count, {'type': 'count'})
            
            # Load average (Unix only)
            try:
                load_avg = psutil.getloadavg()
                self.record_metric('system_load_1min', load_avg[0], {'type': 'load'})
                self.record_metric('system_load_5min', load_avg[1], {'type': 'load'})
                self.record_metric('system_load_15min', load_avg[2], {'type': 'load'})
            except AttributeError:
                pass  # Not available on Windows
            
        except Exception as e:
            logger.error(f"System metrics collection error: {e}")
    
    def _collect_application_metrics(self):
        """Collect application-level metrics"""
        try:
            # These would be populated by the application
            # For now, using mock data
            
            current_time = datetime.now()
            
            # API request rate
            self.record_metric('app_api_requests_per_minute', 
                             self.app_metrics['api_requests_per_minute'],
                             {'type': 'rate'})
            
            # Order processing rate
            self.record_metric('app_orders_per_minute',
                             self.app_metrics['orders_per_minute'],
                             {'type': 'rate'})
            
            # Active connections
            self.record_metric('app_active_connections',
                             self.app_metrics['active_connections'],
                             {'type': 'gauge'})
            
            # Error rate
            self.record_metric('app_error_rate',
                             self.app_metrics['error_rate'],
                             {'type': 'percentage'})
            
            # Response time
            self.record_metric('app_response_time_avg',
                             self.app_metrics['response_time_avg'],
                             {'type': 'milliseconds'})
            
        except Exception as e:
            logger.error(f"Application metrics collection error: {e}")
    
    def _collect_business_metrics(self):
        """Collect business-level metrics"""
        try:
            # Portfolio metrics
            self.record_metric('business_portfolio_value',
                             self.business_metrics['total_portfolio_value'],
                             {'type': 'currency'})
            
            self.record_metric('business_daily_pnl',
                             self.business_metrics['daily_pnl'],
                             {'type': 'currency'})
            
            # Trading metrics
            self.record_metric('business_trades_today',
                             self.business_metrics['total_trades_today'],
                             {'type': 'count'})
            
            self.record_metric('business_active_positions',
                             self.business_metrics['active_positions'],
                             {'type': 'count'})
            
            # Risk metrics
            self.record_metric('business_risk_violations',
                             self.business_metrics['risk_violations'],
                             {'type': 'count'})
            
        except Exception as e:
            logger.error(f"Business metrics collection error: {e}")
    
    def _run_custom_collectors(self):
        """Run custom metric collectors"""
        for collector in self.collectors:
            try:
                collector()
            except Exception as e:
                logger.error(f"Custom collector error: {e}")
    
    def record_metric(self, name: str, value: float, labels: Dict[str, str] = None):
        """Record a metric data point"""
        labels = labels or {}
        
        metric_point = MetricPoint(
            name=name,
            value=value,
            timestamp=datetime.now(),
            labels=labels
        )
        
        self.metrics_history[name].append(metric_point)
        
        # Update current values
        if name.startswith('system_'):
            metric_key = name.replace('system_', '')
            if metric_key in self.system_metrics:
                self.system_metrics[metric_key] = value
        elif name.startswith('app_'):
            metric_key = name.replace('app_', '')
            if metric_key in self.app_metrics:
                self.app_metrics[metric_key] = value
        elif name.startswith('business_'):
            metric_key = name.replace('business_', '')
            if metric_key in self.business_metrics:
                self.business_metrics[metric_key] = value
    
    def get_metric_history(self, name: str, duration_minutes: int = 60) -> List[MetricPoint]:
        """Get metric history for specified duration"""
        if name not in self.metrics_history:
            return []
        
        cutoff_time = datetime.now() - timedelta(minutes=duration_minutes)
        
        return [
            point for point in self.metrics_history[name]
            if point.timestamp >= cutoff_time
        ]
    
    def get_current_metrics(self) -> Dict[str, Any]:
        """Get current metric values"""
        return {
            'system': self.system_metrics.copy(),
            'application': self.app_metrics.copy(),
            'business': self.business_metrics.copy(),
            'timestamp': datetime.now().isoformat()
        }
    
    def get_metric_summary(self, name: str, duration_minutes: int = 60) -> Dict[str, float]:
        """Get statistical summary of a metric"""
        history = self.get_metric_history(name, duration_minutes)
        
        if not history:
            return {}
        
        values = [point.value for point in history]
        
        return {
            'count': len(values),
            'min': min(values),
            'max': max(values),
            'avg': sum(values) / len(values),
            'latest': values[-1] if values else 0
        }
    
    def add_custom_collector(self, collector_func: Callable):
        """Add custom metrics collector function"""
        self.collectors.append(collector_func)
        logger.info("Custom metrics collector added")
    
    def update_app_metric(self, metric_name: str, value: float):
        """Update application metric value"""
        if metric_name in self.app_metrics:
            self.app_metrics[metric_name] = value
            self.record_metric(f'app_{metric_name}', value)
    
    def update_business_metric(self, metric_name: str, value: float):
        """Update business metric value"""
        if metric_name in self.business_metrics:
            self.business_metrics[metric_name] = value
            self.record_metric(f'business_{metric_name}', value)
    
    def export_metrics(self, format_type: str = 'json') -> str:
        """Export metrics in specified format"""
        if format_type == 'json':
            return json.dumps({
                'current_metrics': self.get_current_metrics(),
                'export_timestamp': datetime.now().isoformat()
            }, indent=2)
        else:
            raise ValueError(f"Unsupported export format: {format_type}")


class PrometheusExporter:
    """Prometheus metrics exporter"""
    
    def __init__(self, metrics_collector: MetricsCollector):
        if not PROMETHEUS_AVAILABLE:
            raise ImportError("Prometheus client not available")
        
        self.metrics_collector = metrics_collector
        self.registry = CollectorRegistry()
        
        # Create Prometheus metrics
        self.counters = {}
        self.gauges = {}
        self.histograms = {}
        
        self._setup_prometheus_metrics()
        
        logger.info("Prometheus exporter initialized")
    
    def _setup_prometheus_metrics(self):
        """Setup Prometheus metric objects"""
        
        # System metrics
        self.gauges['system_cpu_usage'] = Gauge(
            'system_cpu_usage_percent',
            'CPU usage percentage',
            registry=self.registry
        )
        
        self.gauges['system_memory_usage'] = Gauge(
            'system_memory_usage_percent',
            'Memory usage percentage',
            registry=self.registry
        )
        
        self.gauges['system_disk_usage'] = Gauge(
            'system_disk_usage_percent',
            'Disk usage percentage',
            registry=self.registry
        )
        
        # Application metrics
        self.counters['app_api_requests'] = Counter(
            'app_api_requests_total',
            'Total API requests',
            ['endpoint', 'method', 'status'],
            registry=self.registry
        )
        
        self.gauges['app_active_connections'] = Gauge(
            'app_active_connections',
            'Number of active connections',
            registry=self.registry
        )
        
        self.histograms['app_response_time'] = Histogram(
            'app_response_time_seconds',
            'API response time in seconds',
            ['endpoint'],
            registry=self.registry
        )
        
        # Business metrics
        self.gauges['business_portfolio_value'] = Gauge(
            'business_portfolio_value_total',
            'Total portfolio value',
            registry=self.registry
        )
        
        self.counters['business_trades'] = Counter(
            'business_trades_total',
            'Total number of trades',
            ['symbol', 'side'],
            registry=self.registry
        )
        
        self.gauges['business_active_positions'] = Gauge(
            'business_active_positions',
            'Number of active positions',
            registry=self.registry
        )
    
    def update_prometheus_metrics(self):
        """Update Prometheus metrics with current values"""
        try:
            current_metrics = self.metrics_collector.get_current_metrics()
            
            # Update system metrics
            system = current_metrics['system']
            self.gauges['system_cpu_usage'].set(system.get('cpu_usage', 0))
            self.gauges['system_memory_usage'].set(system.get('memory_usage', 0))
            self.gauges['system_disk_usage'].set(system.get('disk_usage', 0))
            
            # Update application metrics
            app = current_metrics['application']
            self.gauges['app_active_connections'].set(app.get('active_connections', 0))
            
            # Update business metrics
            business = current_metrics['business']
            self.gauges['business_portfolio_value'].set(business.get('total_portfolio_value', 0))
            self.gauges['business_active_positions'].set(business.get('active_positions', 0))
            
        except Exception as e:
            logger.error(f"Prometheus metrics update error: {e}")
    
    def get_prometheus_metrics(self) -> str:
        """Get metrics in Prometheus format"""
        self.update_prometheus_metrics()
        return generate_latest(self.registry).decode('utf-8')
    
    def record_api_request(self, endpoint: str, method: str, status: str):
        """Record API request metric"""
        self.counters['app_api_requests'].labels(
            endpoint=endpoint,
            method=method,
            status=status
        ).inc()
    
    def record_response_time(self, endpoint: str, duration_seconds: float):
        """Record API response time"""
        self.histograms['app_response_time'].labels(endpoint=endpoint).observe(duration_seconds)
    
    def record_trade(self, symbol: str, side: str):
        """Record trade execution"""
        self.counters['business_trades'].labels(symbol=symbol, side=side).inc()


# Decorator for timing functions
def timed_metric(metrics_collector: MetricsCollector, metric_name: str):
    """Decorator to time function execution and record as metric"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = (time.time() - start_time) * 1000  # Convert to milliseconds
                metrics_collector.record_metric(
                    f'{metric_name}_duration_ms',
                    duration,
                    {'function': func.__name__}
                )
        return wrapper
    return decorator


# Context manager for timing code blocks
class MetricTimer:
    """Context manager for timing code blocks"""
    
    def __init__(self, metrics_collector: MetricsCollector, metric_name: str, labels: Dict[str, str] = None):
        self.metrics_collector = metrics_collector
        self.metric_name = metric_name
        self.labels = labels or {}
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time:
            duration = (time.time() - self.start_time) * 1000  # Convert to milliseconds
            self.metrics_collector.record_metric(
                f'{self.metric_name}_duration_ms',
                duration,
                self.labels
            )