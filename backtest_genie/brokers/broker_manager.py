# backtest_genie/brokers/broker_manager.py

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
from enum import Enum
import json

from .base import BaseBroker, BrokerConfig, OrderStatus, Portfolio, Position
from .zerodha import ZerodhaBroker
from .paper_trading import PaperTradingBroker
from .order_management import OrderManagementSystem

logger = logging.getLogger(__name__)


class BrokerType(Enum):
    ZERODHA = "zerodha"
    UPSTOX = "upstox"
    ANGEL_BROKING = "angel_broking"
    IIFL = "iifl"
    INTERACTIVE_BROKERS = "interactive_brokers"
    PAPER_TRADING = "paper_trading"


@dataclass
class BrokerStatus:
    """Broker connection status"""
    broker_name: str
    connected: bool
    last_heartbeat: datetime
    error_count: int = 0
    last_error: Optional[str] = None
    uptime_percentage: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'broker_name': self.broker_name,
            'connected': self.connected,
            'last_heartbeat': self.last_heartbeat.isoformat(),
            'error_count': self.error_count,
            'last_error': self.last_error,
            'uptime_percentage': self.uptime_percentage
        }


class BrokerManager:
    """Centralized broker management system"""
    
    def __init__(self):
        self.brokers: Dict[str, BaseBroker] = {}
        self.broker_configs: Dict[str, BrokerConfig] = {}
        self.broker_status: Dict[str, BrokerStatus] = {}
        self.primary_broker: Optional[str] = None
        self.fallback_brokers: List[str] = []
        
        # Order management
        self.oms: Optional[OrderManagementSystem] = None
        
        # Monitoring
        self.monitoring_enabled = True
        self.heartbeat_interval = 30  # seconds
        self.max_error_count = 5
        
        # Performance tracking
        self.performance_metrics = {}
        
        # Start monitoring task
        asyncio.create_task(self._monitor_brokers())
        
        logger.info("Broker Manager initialized")
    
    def add_broker(self, name: str, broker_type: BrokerType, config: BrokerConfig) -> bool:
        """Add a broker to the manager"""
        
        try:
            # Create broker instance
            if broker_type == BrokerType.ZERODHA:
                broker = ZerodhaBroker(config)
            elif broker_type == BrokerType.PAPER_TRADING:
                broker = PaperTradingBroker(config)
            else:
                # For other brokers, we'll use paper trading as fallback for now
                logger.warning(f"Broker type {broker_type.value} not fully implemented, using paper trading")
                broker = PaperTradingBroker(config)
            
            self.brokers[name] = broker
            self.broker_configs[name] = config
            self.broker_status[name] = BrokerStatus(
                broker_name=name,
                connected=False,
                last_heartbeat=datetime.now()
            )
            
            # Set as primary if it's the first broker
            if not self.primary_broker:
                self.primary_broker = name
            
            logger.info(f"Added broker: {name} ({broker_type.value})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add broker {name}: {e}")
            return False
    
    def remove_broker(self, name: str) -> bool:
        """Remove a broker from the manager"""
        
        try:
            if name in self.brokers:
                # Disconnect if connected
                if self.broker_status[name].connected:
                    asyncio.create_task(self.brokers[name].disconnect())
                
                # Remove from all collections
                del self.brokers[name]
                del self.broker_configs[name]
                del self.broker_status[name]
                
                # Update primary broker if needed
                if self.primary_broker == name:
                    self.primary_broker = next(iter(self.brokers.keys()), None)
                
                # Remove from fallback list
                if name in self.fallback_brokers:
                    self.fallback_brokers.remove(name)
                
                logger.info(f"Removed broker: {name}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to remove broker {name}: {e}")
            return False
    
    def set_primary_broker(self, name: str) -> bool:
        """Set primary broker"""
        
        if name in self.brokers:
            self.primary_broker = name
            logger.info(f"Set primary broker: {name}")
            return True
        
        logger.error(f"Broker {name} not found")
        return False
    
    def add_fallback_broker(self, name: str) -> bool:
        """Add broker to fallback list"""
        
        if name in self.brokers and name not in self.fallback_brokers:
            self.fallback_brokers.append(name)
            logger.info(f"Added fallback broker: {name}")
            return True
        
        return False
    
    async def connect_all_brokers(self) -> Dict[str, bool]:
        """Connect to all brokers"""
        
        results = {}
        
        for name, broker in self.brokers.items():
            try:
                success = await broker.connect()
                results[name] = success
                
                self.broker_status[name].connected = success
                self.broker_status[name].last_heartbeat = datetime.now()
                
                if not success:
                    self.broker_status[name].error_count += 1
                    self.broker_status[name].last_error = "Connection failed"
                
                logger.info(f"Broker {name} connection: {'SUCCESS' if success else 'FAILED'}")
                
            except Exception as e:
                results[name] = False
                self.broker_status[name].connected = False
                self.broker_status[name].error_count += 1
                self.broker_status[name].last_error = str(e)
                logger.error(f"Error connecting to broker {name}: {e}")
        
        return results
    
    async def disconnect_all_brokers(self) -> Dict[str, bool]:
        """Disconnect from all brokers"""
        
        results = {}
        
        for name, broker in self.brokers.items():
            try:
                success = await broker.disconnect()
                results[name] = success
                
                self.broker_status[name].connected = False
                
                logger.info(f"Broker {name} disconnection: {'SUCCESS' if success else 'FAILED'}")
                
            except Exception as e:
                results[name] = False
                logger.error(f"Error disconnecting from broker {name}: {e}")
        
        return results
    
    def get_active_broker(self) -> Optional[BaseBroker]:
        """Get the currently active broker"""
        
        # Try primary broker first
        if self.primary_broker and self.broker_status[self.primary_broker].connected:
            return self.brokers[self.primary_broker]
        
        # Try fallback brokers
        for broker_name in self.fallback_brokers:
            if self.broker_status[broker_name].connected:
                logger.info(f"Switching to fallback broker: {broker_name}")
                return self.brokers[broker_name]
        
        # No active broker available
        logger.error("No active broker available")
        return None
    
    def get_broker(self, name: str) -> Optional[BaseBroker]:
        """Get specific broker by name"""
        return self.brokers.get(name)
    
    def initialize_oms(self, broker_name: Optional[str] = None) -> bool:
        """Initialize Order Management System"""
        
        try:
            if broker_name:
                broker = self.get_broker(broker_name)
            else:
                broker = self.get_active_broker()
            
            if not broker:
                logger.error("No broker available for OMS initialization")
                return False
            
            self.oms = OrderManagementSystem(broker)
            logger.info(f"OMS initialized with broker: {broker_name or 'active'}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize OMS: {e}")
            return False
    
    async def _monitor_brokers(self):
        """Background task to monitor broker health"""
        
        while self.monitoring_enabled:
            try:
                for name, broker in self.brokers.items():
                    status = self.broker_status[name]
                    
                    try:
                        # Perform health check
                        health = await broker.health_check()
                        
                        if health['status'] == 'healthy':
                            status.connected = True
                            status.last_heartbeat = datetime.now()
                            
                            # Reset error count on successful health check
                            if status.error_count > 0:
                                status.error_count = max(0, status.error_count - 1)
                        else:
                            status.connected = False
                            status.error_count += 1
                            status.last_error = health.get('error', 'Health check failed')
                        
                    except Exception as e:
                        status.connected = False
                        status.error_count += 1
                        status.last_error = str(e)
                        logger.error(f"Health check failed for broker {name}: {e}")
                    
                    # Disable broker if too many errors
                    if status.error_count >= self.max_error_count:
                        logger.warning(f"Broker {name} disabled due to excessive errors")
                        status.connected = False
                        
                        # Try to reconnect
                        try:
                            await broker.connect()
                        except Exception as e:
                            logger.error(f"Reconnection failed for broker {name}: {e}")
                
                # Sleep until next monitoring cycle
                await asyncio.sleep(self.heartbeat_interval)
                
            except Exception as e:
                logger.error(f"Error in broker monitoring: {e}")
                await asyncio.sleep(self.heartbeat_interval)
    
    def get_broker_status(self, name: Optional[str] = None) -> Union[BrokerStatus, Dict[str, BrokerStatus]]:
        """Get broker status"""
        
        if name:
            return self.broker_status.get(name)
        else:
            return self.broker_status.copy()
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get overall system status"""
        
        total_brokers = len(self.brokers)
        connected_brokers = len([s for s in self.broker_status.values() if s.connected])
        
        # Calculate uptime
        total_uptime = 0
        for status in self.broker_status.values():
            # Simple uptime calculation based on error count
            uptime = max(0, 100 - (status.error_count * 10))
            status.uptime_percentage = uptime
            total_uptime += uptime
        
        avg_uptime = total_uptime / max(total_brokers, 1)
        
        return {
            'total_brokers': total_brokers,
            'connected_brokers': connected_brokers,
            'primary_broker': self.primary_broker,
            'primary_broker_connected': (
                self.broker_status[self.primary_broker].connected 
                if self.primary_broker else False
            ),
            'fallback_brokers': self.fallback_brokers,
            'active_broker': (
                self.get_active_broker().config.broker_name 
                if self.get_active_broker() else None
            ),
            'average_uptime': avg_uptime,
            'oms_initialized': self.oms is not None,
            'monitoring_enabled': self.monitoring_enabled,
            'last_update': datetime.now().isoformat()
        }
    
    async def execute_with_failover(self, operation: str, *args, **kwargs) -> Any:
        """Execute operation with automatic failover"""
        
        # Try primary broker first
        if self.primary_broker and self.broker_status[self.primary_broker].connected:
            try:
                broker = self.brokers[self.primary_broker]
                method = getattr(broker, operation)
                return await method(*args, **kwargs)
                
            except Exception as e:
                logger.error(f"Operation {operation} failed on primary broker {self.primary_broker}: {e}")
                self.broker_status[self.primary_broker].error_count += 1
        
        # Try fallback brokers
        for broker_name in self.fallback_brokers:
            if self.broker_status[broker_name].connected:
                try:
                    broker = self.brokers[broker_name]
                    method = getattr(broker, operation)
                    result = await method(*args, **kwargs)
                    
                    logger.info(f"Operation {operation} succeeded on fallback broker {broker_name}")
                    return result
                    
                except Exception as e:
                    logger.error(f"Operation {operation} failed on fallback broker {broker_name}: {e}")
                    self.broker_status[broker_name].error_count += 1
        
        # All brokers failed
        raise Exception(f"Operation {operation} failed on all brokers")
    
    async def get_consolidated_portfolio(self) -> Portfolio:
        """Get consolidated portfolio from all connected brokers"""
        
        total_value = 0
        available_cash = 0
        used_margin = 0
        unrealized_pnl = 0
        realized_pnl = 0
        all_positions = []
        
        for name, broker in self.brokers.items():
            if self.broker_status[name].connected:
                try:
                    portfolio = await broker.get_portfolio()
                    
                    total_value += portfolio.total_value
                    available_cash += portfolio.available_cash
                    used_margin += portfolio.used_margin
                    unrealized_pnl += portfolio.unrealized_pnl
                    realized_pnl += portfolio.realized_pnl
                    all_positions.extend(portfolio.positions)
                    
                except Exception as e:
                    logger.error(f"Failed to get portfolio from broker {name}: {e}")
        
        return Portfolio(
            total_value=total_value,
            available_cash=available_cash,
            used_margin=used_margin,
            unrealized_pnl=unrealized_pnl,
            realized_pnl=realized_pnl,
            positions=all_positions
        )
    
    def enable_paper_trading_mode(self, initial_capital: float = 1000000.0):
        """Enable paper trading mode for all brokers"""
        
        for name, config in self.broker_configs.items():
            config.paper_trading = True
            config.initial_capital = initial_capital
            
            # Recreate broker with paper trading enabled
            if name in self.brokers:
                asyncio.create_task(self.brokers[name].disconnect())
                self.brokers[name] = PaperTradingBroker(config)
        
        logger.info(f"Enabled paper trading mode with {initial_capital:,.2f} capital")
    
    def disable_paper_trading_mode(self):
        """Disable paper trading mode"""
        
        for name, config in self.broker_configs.items():
            config.paper_trading = False
            
            # Recreate broker with live trading
            if name in self.brokers:
                asyncio.create_task(self.brokers[name].disconnect())
                
                # Recreate appropriate broker type
                if config.broker_name == "zerodha":
                    self.brokers[name] = ZerodhaBroker(config)
                # Add other broker types as needed
        
        logger.info("Disabled paper trading mode")
    
    def save_configuration(self, filepath: str):
        """Save broker configuration to file"""
        
        config_data = {
            'brokers': {},
            'primary_broker': self.primary_broker,
            'fallback_brokers': self.fallback_brokers,
            'monitoring_settings': {
                'heartbeat_interval': self.heartbeat_interval,
                'max_error_count': self.max_error_count,
                'monitoring_enabled': self.monitoring_enabled
            }
        }
        
        # Save broker configs (excluding sensitive data)
        for name, config in self.broker_configs.items():
            config_dict = config.to_dict()
            # Remove sensitive information
            config_dict.pop('api_secret', None)
            config_dict.pop('access_token', None)
            config_dict.pop('password', None)
            config_data['brokers'][name] = config_dict
        
        with open(filepath, 'w') as f:
            json.dump(config_data, f, indent=2)
        
        logger.info(f"Broker configuration saved to {filepath}")
    
    def load_configuration(self, filepath: str):
        """Load broker configuration from file"""
        
        try:
            with open(filepath, 'r') as f:
                config_data = json.load(f)
            
            # Load monitoring settings
            monitoring_settings = config_data.get('monitoring_settings', {})
            self.heartbeat_interval = monitoring_settings.get('heartbeat_interval', 30)
            self.max_error_count = monitoring_settings.get('max_error_count', 5)
            self.monitoring_enabled = monitoring_settings.get('monitoring_enabled', True)
            
            # Set primary and fallback brokers
            self.primary_broker = config_data.get('primary_broker')
            self.fallback_brokers = config_data.get('fallback_brokers', [])
            
            logger.info(f"Broker configuration loaded from {filepath}")
            
        except Exception as e:
            logger.error(f"Failed to load broker configuration: {e}")
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics for all brokers"""
        
        metrics = {}
        
        for name, broker in self.brokers.items():
            try:
                if hasattr(broker, 'get_performance_summary'):
                    metrics[name] = broker.get_performance_summary()
                else:
                    # Basic metrics
                    status = self.broker_status[name]
                    metrics[name] = {
                        'connected': status.connected,
                        'uptime_percentage': status.uptime_percentage,
                        'error_count': status.error_count,
                        'last_heartbeat': status.last_heartbeat.isoformat()
                    }
                    
            except Exception as e:
                logger.error(f"Failed to get metrics for broker {name}: {e}")
                metrics[name] = {'error': str(e)}
        
        return metrics
    
    def stop_monitoring(self):
        """Stop broker monitoring"""
        self.monitoring_enabled = False
        logger.info("Broker monitoring stopped")
    
    def start_monitoring(self):
        """Start broker monitoring"""
        if not self.monitoring_enabled:
            self.monitoring_enabled = True
            asyncio.create_task(self._monitor_brokers())
            logger.info("Broker monitoring started")