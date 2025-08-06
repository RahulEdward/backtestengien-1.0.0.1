# backtest_genie/infrastructure/messaging.py

import asyncio
from kafka import KafkaProducer, KafkaConsumer
from kafka.admin import KafkaAdminClient, NewTopic
from kafka.errors import TopicAlreadyExistsError
import json
import pickle
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
import uuid

logger = logging.getLogger(__name__)


@dataclass
class KafkaConfig:
    """Kafka configuration"""
    bootstrap_servers: List[str] = field(default_factory=lambda: ['localhost:9092'])
    security_protocol: str = "PLAINTEXT"
    sasl_mechanism: Optional[str] = None
    sasl_plain_username: Optional[str] = None
    sasl_plain_password: Optional[str] = None
    ssl_cafile: Optional[str] = None
    ssl_certfile: Optional[str] = None
    ssl_keyfile: Optional[str] = None
    ssl_password: Optional[str] = None
    client_id: str = "backtest_genie"
    group_id: str = "backtest_genie_group"
    auto_offset_reset: str = "latest"
    enable_auto_commit: bool = True
    max_poll_records: int = 500
    session_timeout_ms: int = 30000
    heartbeat_interval_ms: int = 3000
    request_timeout_ms: int = 40000
    retry_backoff_ms: int = 100
    max_poll_interval_ms: int = 300000


class MessageType(Enum):
    PRICE_UPDATE = "price_update"
    RISK_ALERT = "risk_alert"
    PORTFOLIO_UPDATE = "portfolio_update"
    TRADE_EXECUTION = "trade_execution"
    MARKET_EVENT = "market_event"
    SENTIMENT_UPDATE = "sentiment_update"
    SYSTEM_ALERT = "system_alert"
    USER_ACTION = "user_action"


@dataclass
class Message:
    """Standard message format"""
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    message_type: MessageType = MessageType.SYSTEM_ALERT
    timestamp: datetime = field(default_factory=datetime.utcnow)
    source: str = "backtest_genie"
    destination: Optional[str] = None
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'message_id': self.message_id,
            'message_type': self.message_type.value,
            'timestamp': self.timestamp.isoformat(),
            'source': self.source,
            'destination': self.destination,
            'user_id': self.user_id,
            'session_id': self.session_id,
            'data': self.data,
            'metadata': self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Message':
        return cls(
            message_id=data.get('message_id', str(uuid.uuid4())),
            message_type=MessageType(data.get('message_type', 'system_alert')),
            timestamp=datetime.fromisoformat(data.get('timestamp', datetime.utcnow().isoformat())),
            source=data.get('source', 'unknown'),
            destination=data.get('destination'),
            user_id=data.get('user_id'),
            session_id=data.get('session_id'),
            data=data.get('data', {}),
            metadata=data.get('metadata', {})
        )


class KafkaManager:
    """Production-ready Kafka manager for event streaming"""
    
    def __init__(self, config: KafkaConfig):
        self.config = config
        self.producer = None
        self.consumers = {}
        self.admin_client = None
        self.consumer_threads = {}
        self.message_handlers = {}
        self.running = False
        self._initialize_clients()
    
    def _initialize_clients(self):
        """Initialize Kafka clients"""
        
        # Common configuration
        common_config = {
            'bootstrap_servers': self.config.bootstrap_servers,
            'security_protocol': self.config.security_protocol,
            'client_id': self.config.client_id
        }
        
        # Add authentication if configured
        if self.config.sasl_mechanism:
            common_config.update({
                'sasl_mechanism': self.config.sasl_mechanism,
                'sasl_plain_username': self.config.sasl_plain_username,
                'sasl_plain_password': self.config.sasl_plain_password
            })
        
        # Add SSL if configured
        if self.config.security_protocol in ['SSL', 'SASL_SSL']:
            ssl_config = {}
            if self.config.ssl_cafile:
                ssl_config['ssl_cafile'] = self.config.ssl_cafile
            if self.config.ssl_certfile:
                ssl_config['ssl_certfile'] = self.config.ssl_certfile
            if self.config.ssl_keyfile:
                ssl_config['ssl_keyfile'] = self.config.ssl_keyfile
            if self.config.ssl_password:
                ssl_config['ssl_password'] = self.config.ssl_password
            
            common_config.update(ssl_config)
        
        # Initialize producer
        producer_config = common_config.copy()
        producer_config.update({
            'value_serializer': self._serialize_message,
            'key_serializer': lambda x: x.encode('utf-8') if x else None,
            'acks': 'all',  # Wait for all replicas
            'retries': 3,
            'retry_backoff_ms': self.config.retry_backoff_ms,
            'request_timeout_ms': self.config.request_timeout_ms,
            'batch_size': 16384,
            'linger_ms': 10,  # Small delay to batch messages
            'compression_type': 'gzip'
        })
        
        try:
            self.producer = KafkaProducer(**producer_config)
            logger.info("Kafka producer initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Kafka producer: {e}")
            raise
        
        # Initialize admin client
        try:
            self.admin_client = KafkaAdminClient(**common_config)
            logger.info("Kafka admin client initialized")
        except Exception as e:
            logger.error(f"Failed to initialize Kafka admin client: {e}")
            raise
    
    def _serialize_message(self, message: Any) -> bytes:
        """Serialize message for Kafka"""
        
        if isinstance(message, Message):
            return json.dumps(message.to_dict(), default=str).encode('utf-8')
        elif isinstance(message, (pd.DataFrame, pd.Series, np.ndarray)):
            return pickle.dumps(message)
        elif isinstance(message, (dict, list)):
            return json.dumps(message, default=str).encode('utf-8')
        else:
            return json.dumps({'data': message}, default=str).encode('utf-8')
    
    def _deserialize_message(self, data: bytes) -> Any:
        """Deserialize message from Kafka"""
        
        try:
            # Try JSON first
            json_data = json.loads(data.decode('utf-8'))
            
            # Check if it's a standard Message
            if 'message_type' in json_data:
                return Message.from_dict(json_data)
            else:
                return json_data
                
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Try pickle for complex objects
            try:
                return pickle.loads(data)
            except Exception as e:
                logger.error(f"Failed to deserialize message: {e}")
                return None
    
    def create_topic(self, topic_name: str, num_partitions: int = 3,
                    replication_factor: int = 1, config: Dict[str, str] = None) -> bool:
        """Create Kafka topic"""
        
        topic_config = config or {}
        
        # Set default configurations for financial data
        default_config = {
            'cleanup.policy': 'delete',
            'retention.ms': str(7 * 24 * 60 * 60 * 1000),  # 7 days
            'segment.ms': str(24 * 60 * 60 * 1000),  # 1 day
            'compression.type': 'gzip'
        }
        
        # Merge with provided config
        final_config = {**default_config, **topic_config}
        
        topic = NewTopic(
            name=topic_name,
            num_partitions=num_partitions,
            replication_factor=replication_factor,
            topic_configs=final_config
        )
        
        try:
            self.admin_client.create_topics([topic])
            logger.info(f"Created topic: {topic_name}")
            return True
            
        except TopicAlreadyExistsError:
            logger.info(f"Topic already exists: {topic_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create topic {topic_name}: {e}")
            return False
    
    def send_message(self, topic: str, message: Union[Message, Dict, Any],
                    key: Optional[str] = None, partition: Optional[int] = None) -> bool:
        """Send message to Kafka topic"""
        
        try:
            future = self.producer.send(
                topic=topic,
                value=message,
                key=key,
                partition=partition
            )
            
            # Wait for send to complete (optional, for reliability)
            record_metadata = future.get(timeout=10)
            
            logger.debug(f"Message sent to {topic}:{record_metadata.partition}:{record_metadata.offset}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send message to {topic}: {e}")
            return False
    
    def send_price_update(self, symbol: str, price_data: Dict[str, Any],
                         user_id: Optional[str] = None) -> bool:
        """Send price update message"""
        
        message = Message(
            message_type=MessageType.PRICE_UPDATE,
            source="market_data",
            user_id=user_id,
            data={
                'symbol': symbol,
                'price_data': price_data,
                'timestamp': datetime.utcnow().isoformat()
            }
        )
        
        return self.send_message('price_updates', message, key=symbol)
    
    def send_risk_alert(self, portfolio_id: str, alert_type: str,
                       alert_data: Dict[str, Any], user_id: str) -> bool:
        """Send risk alert message"""
        
        message = Message(
            message_type=MessageType.RISK_ALERT,
            source="risk_manager",
            user_id=user_id,
            data={
                'portfolio_id': portfolio_id,
                'alert_type': alert_type,
                'alert_data': alert_data,
                'severity': alert_data.get('severity', 'medium')
            },
            metadata={
                'requires_action': alert_data.get('severity') in ['high', 'critical']
            }
        )
        
        return self.send_message('risk_alerts', message, key=portfolio_id)
    
    def send_trade_execution(self, trade_data: Dict[str, Any],
                           user_id: str, portfolio_id: str) -> bool:
        """Send trade execution message"""
        
        message = Message(
            message_type=MessageType.TRADE_EXECUTION,
            source="execution_engine",
            user_id=user_id,
            data={
                'portfolio_id': portfolio_id,
                'trade_data': trade_data
            }
        )
        
        return self.send_message('trade_executions', message, key=portfolio_id)
    
    def register_message_handler(self, message_type: MessageType,
                                handler: Callable[[Message], None]):
        """Register message handler for specific message type"""
        
        if message_type not in self.message_handlers:
            self.message_handlers[message_type] = []
        
        self.message_handlers[message_type].append(handler)
        logger.info(f"Registered handler for {message_type.value}")
    
    def start_consumer(self, topic: str, group_id: Optional[str] = None) -> bool:
        """Start consumer for a topic"""
        
        if topic in self.consumers:
            logger.warning(f"Consumer for topic {topic} already running")
            return True
        
        consumer_config = {
            'bootstrap_servers': self.config.bootstrap_servers,
            'security_protocol': self.config.security_protocol,
            'client_id': f"{self.config.client_id}_consumer",
            'group_id': group_id or self.config.group_id,
            'auto_offset_reset': self.config.auto_offset_reset,
            'enable_auto_commit': self.config.enable_auto_commit,
            'max_poll_records': self.config.max_poll_records,
            'session_timeout_ms': self.config.session_timeout_ms,
            'heartbeat_interval_ms': self.config.heartbeat_interval_ms,
            'request_timeout_ms': self.config.request_timeout_ms,
            'max_poll_interval_ms': self.config.max_poll_interval_ms,
            'value_deserializer': lambda x: self._deserialize_message(x)
        }
        
        # Add authentication if configured
        if self.config.sasl_mechanism:
            consumer_config.update({
                'sasl_mechanism': self.config.sasl_mechanism,
                'sasl_plain_username': self.config.sasl_plain_username,
                'sasl_plain_password': self.config.sasl_plain_password
            })
        
        try:
            consumer = KafkaConsumer(topic, **consumer_config)
            self.consumers[topic] = consumer
            
            # Start consumer thread
            consumer_thread = threading.Thread(
                target=self._consume_messages,
                args=(topic, consumer),
                daemon=True
            )
            consumer_thread.start()
            self.consumer_threads[topic] = consumer_thread
            
            logger.info(f"Started consumer for topic: {topic}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start consumer for {topic}: {e}")
            return False
    
    def _consume_messages(self, topic: str, consumer: KafkaConsumer):
        """Consume messages from topic"""
        
        logger.info(f"Consumer thread started for topic: {topic}")
        
        try:
            for message in consumer:
                if not self.running:
                    break
                
                try:
                    # Process the message
                    self._process_message(message.value)
                    
                except Exception as e:
                    logger.error(f"Error processing message from {topic}: {e}")
                    
        except Exception as e:
            logger.error(f"Consumer error for topic {topic}: {e}")
        finally:
            consumer.close()
            logger.info(f"Consumer closed for topic: {topic}")
    
    def _process_message(self, message_data: Any):
        """Process received message"""
        
        if isinstance(message_data, Message):
            message = message_data
        else:
            # Try to convert to Message if it's a dict
            if isinstance(message_data, dict) and 'message_type' in message_data:
                message = Message.from_dict(message_data)
            else:
                logger.warning(f"Received non-standard message: {type(message_data)}")
                return
        
        # Call registered handlers
        handlers = self.message_handlers.get(message.message_type, [])
        
        for handler in handlers:
            try:
                handler(message)
            except Exception as e:
                logger.error(f"Handler error for {message.message_type.value}: {e}")
    
    def stop_consumer(self, topic: str) -> bool:
        """Stop consumer for a topic"""
        
        if topic not in self.consumers:
            logger.warning(f"No consumer running for topic: {topic}")
            return True
        
        try:
            # Close consumer
            consumer = self.consumers[topic]
            consumer.close()
            
            # Wait for thread to finish
            if topic in self.consumer_threads:
                thread = self.consumer_threads[topic]
                thread.join(timeout=5)
                del self.consumer_threads[topic]
            
            del self.consumers[topic]
            logger.info(f"Stopped consumer for topic: {topic}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to stop consumer for {topic}: {e}")
            return False
    
    def start_all_consumers(self, topics: List[str]) -> bool:
        """Start consumers for multiple topics"""
        
        self.running = True
        success = True
        
        for topic in topics:
            if not self.start_consumer(topic):
                success = False
        
        return success
    
    def stop_all_consumers(self) -> bool:
        """Stop all consumers"""
        
        self.running = False
        success = True
        
        for topic in list(self.consumers.keys()):
            if not self.stop_consumer(topic):
                success = False
        
        return success
    
    def get_topic_metadata(self, topic: str) -> Dict[str, Any]:
        """Get metadata for a topic"""
        
        try:
            metadata = self.admin_client.describe_topics([topic])
            topic_metadata = metadata[topic]
            
            return {
                'name': topic_metadata.topic,
                'partitions': len(topic_metadata.partitions),
                'replication_factor': len(topic_metadata.partitions[0].replicas) if topic_metadata.partitions else 0,
                'partition_details': [
                    {
                        'partition': p.partition,
                        'leader': p.leader,
                        'replicas': p.replicas,
                        'isr': p.isr
                    }
                    for p in topic_metadata.partitions
                ]
            }
            
        except Exception as e:
            logger.error(f"Failed to get metadata for topic {topic}: {e}")
            return {}
    
    def list_topics(self) -> List[str]:
        """List all topics"""
        
        try:
            metadata = self.admin_client.list_topics()
            return list(metadata.topics)
            
        except Exception as e:
            logger.error(f"Failed to list topics: {e}")
            return []
    
    def delete_topic(self, topic: str) -> bool:
        """Delete a topic"""
        
        try:
            self.admin_client.delete_topics([topic])
            logger.info(f"Deleted topic: {topic}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete topic {topic}: {e}")
            return False
    
    def flush_producer(self) -> bool:
        """Flush producer to ensure all messages are sent"""
        
        try:
            self.producer.flush()
            return True
        except Exception as e:
            logger.error(f"Failed to flush producer: {e}")
            return False
    
    def get_consumer_lag(self, topic: str, group_id: Optional[str] = None) -> Dict[str, Any]:
        """Get consumer lag information"""
        
        # This would require additional Kafka admin operations
        # Implementation depends on specific Kafka version and setup
        logger.info(f"Consumer lag check for topic {topic} not implemented")
        return {}
    
    def close(self):
        """Close all Kafka connections"""
        
        # Stop all consumers
        self.stop_all_consumers()
        
        # Close producer
        if self.producer:
            self.producer.close()
        
        # Close admin client
        if self.admin_client:
            self.admin_client.close()
        
        logger.info("All Kafka connections closed")


class EventStreamProcessor:
    """High-level event stream processor"""
    
    def __init__(self, kafka_manager: KafkaManager):
        self.kafka_manager = kafka_manager
        self.processors = {}
        self.setup_default_topics()
        self.setup_default_handlers()
    
    def setup_default_topics(self):
        """Setup default topics for the system"""
        
        default_topics = [
            ('price_updates', 6, 2),  # High throughput
            ('risk_alerts', 3, 2),
            ('trade_executions', 3, 2),
            ('portfolio_updates', 3, 2),
            ('market_events', 3, 2),
            ('sentiment_updates', 3, 1),
            ('system_alerts', 1, 2),
            ('user_actions', 3, 1)
        ]
        
        for topic_name, partitions, replication in default_topics:
            self.kafka_manager.create_topic(topic_name, partitions, replication)
    
    def setup_default_handlers(self):
        """Setup default message handlers"""
        
        # Risk alert handler
        self.kafka_manager.register_message_handler(
            MessageType.RISK_ALERT,
            self._handle_risk_alert
        )
        
        # Price update handler
        self.kafka_manager.register_message_handler(
            MessageType.PRICE_UPDATE,
            self._handle_price_update
        )
        
        # Trade execution handler
        self.kafka_manager.register_message_handler(
            MessageType.TRADE_EXECUTION,
            self._handle_trade_execution
        )
    
    def _handle_risk_alert(self, message: Message):
        """Handle risk alert messages"""
        
        alert_data = message.data
        severity = alert_data.get('severity', 'medium')
        
        logger.info(f"Risk alert received: {alert_data.get('alert_type')} - {severity}")
        
        # Forward critical alerts to system alerts
        if severity == 'critical':
            system_alert = Message(
                message_type=MessageType.SYSTEM_ALERT,
                source="risk_processor",
                user_id=message.user_id,
                data={
                    'alert_type': 'critical_risk',
                    'original_message': message.to_dict()
                }
            )
            
            self.kafka_manager.send_message('system_alerts', system_alert)
    
    def _handle_price_update(self, message: Message):
        """Handle price update messages"""
        
        price_data = message.data
        symbol = price_data.get('symbol')
        
        logger.debug(f"Price update received for {symbol}")
        
        # Could trigger additional processing like:
        # - Risk recalculation
        # - Portfolio valuation updates
        # - Alert checking
    
    def _handle_trade_execution(self, message: Message):
        """Handle trade execution messages"""
        
        trade_data = message.data
        portfolio_id = trade_data.get('portfolio_id')
        
        logger.info(f"Trade execution received for portfolio {portfolio_id}")
        
        # Could trigger:
        # - Portfolio update
        # - Risk recalculation
        # - Audit logging
    
    def start_processing(self):
        """Start event stream processing"""
        
        topics = [
            'price_updates',
            'risk_alerts', 
            'trade_executions',
            'portfolio_updates',
            'market_events',
            'sentiment_updates',
            'system_alerts',
            'user_actions'
        ]
        
        return self.kafka_manager.start_all_consumers(topics)
    
    def stop_processing(self):
        """Stop event stream processing"""
        
        return self.kafka_manager.stop_all_consumers()