# backtest_genie/infrastructure/cache.py

import redis
import redis.asyncio as aioredis
import json
import pickle
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import logging
import asyncio
import hashlib
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)


@dataclass
class RedisConfig:
    """Redis configuration"""
    host: str = "localhost"
    port: int = 6379
    db: int = 0
    password: Optional[str] = None
    ssl: bool = False
    ssl_cert_reqs: str = "required"
    ssl_ca_certs: Optional[str] = None
    ssl_certfile: Optional[str] = None
    ssl_keyfile: Optional[str] = None
    max_connections: int = 50
    retry_on_timeout: bool = True
    socket_timeout: int = 30
    socket_connect_timeout: int = 30
    health_check_interval: int = 30


class CacheKeyType(Enum):
    PRICE_DATA = "price"
    RISK_METRICS = "risk"
    PORTFOLIO_DATA = "portfolio"
    USER_SESSION = "session"
    MARKET_DATA = "market"
    SENTIMENT_DATA = "sentiment"
    FUNDAMENTAL_DATA = "fundamental"


class RedisManager:
    """Production-ready Redis cache manager with pub/sub support"""
    
    def __init__(self, config: RedisConfig):
        self.config = config
        self.sync_client = None
        self.async_client = None
        self.pubsub_client = None
        self.subscribers = {}
        self._initialize_clients()
    
    def _initialize_clients(self):
        """Initialize Redis clients"""
        
        # Connection parameters
        connection_params = {
            'host': self.config.host,
            'port': self.config.port,
            'db': self.config.db,
            'password': self.config.password,
            'ssl': self.config.ssl,
            'socket_timeout': self.config.socket_timeout,
            'socket_connect_timeout': self.config.socket_connect_timeout,
            'retry_on_timeout': self.config.retry_on_timeout,
            'health_check_interval': self.config.health_check_interval
        }
        
        if self.config.ssl:
            connection_params.update({
                'ssl_cert_reqs': self.config.ssl_cert_reqs,
                'ssl_ca_certs': self.config.ssl_ca_certs,
                'ssl_certfile': self.config.ssl_certfile,
                'ssl_keyfile': self.config.ssl_keyfile
            })
        
        # Synchronous client with connection pool
        self.sync_client = redis.Redis(
            connection_pool=redis.ConnectionPool(
                max_connections=self.config.max_connections,
                **connection_params
            )
        )
        
        # Test connection
        try:
            self.sync_client.ping()
            logger.info(f"Redis sync client connected to {self.config.host}:{self.config.port}")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    
    async def initialize_async_client(self):
        """Initialize async Redis client"""
        
        connection_params = {
            'host': self.config.host,
            'port': self.config.port,
            'db': self.config.db,
            'password': self.config.password,
            'ssl': self.config.ssl,
            'socket_timeout': self.config.socket_timeout,
            'socket_connect_timeout': self.config.socket_connect_timeout,
            'retry_on_timeout': self.config.retry_on_timeout,
            'health_check_interval': self.config.health_check_interval
        }
        
        if self.config.ssl:
            connection_params.update({
                'ssl_cert_reqs': self.config.ssl_cert_reqs,
                'ssl_ca_certs': self.config.ssl_ca_certs,
                'ssl_certfile': self.config.ssl_certfile,
                'ssl_keyfile': self.config.ssl_keyfile
            })
        
        self.async_client = aioredis.Redis(**connection_params)
        
        try:
            await self.async_client.ping()
            logger.info("Redis async client connected")
        except Exception as e:
            logger.error(f"Failed to connect async Redis client: {e}")
            raise
    
    def _generate_cache_key(self, key_type: CacheKeyType, identifier: str,
                          **kwargs) -> str:
        """Generate standardized cache key"""
        
        base_key = f"{key_type.value}:{identifier}"
        
        if kwargs:
            # Sort kwargs for consistent key generation
            sorted_kwargs = sorted(kwargs.items())
            params_str = ":".join([f"{k}={v}" for k, v in sorted_kwargs])
            base_key += f":{params_str}"
        
        return base_key
    
    def _serialize_data(self, data: Any) -> bytes:
        """Serialize data for Redis storage"""
        
        if isinstance(data, (pd.DataFrame, pd.Series)):
            # Use pickle for pandas objects
            return pickle.dumps(data)
        elif isinstance(data, np.ndarray):
            # Use pickle for numpy arrays
            return pickle.dumps(data)
        elif isinstance(data, (dict, list, str, int, float, bool)):
            # Use JSON for simple types
            return json.dumps(data, default=str).encode('utf-8')
        else:
            # Use pickle as fallback
            return pickle.dumps(data)
    
    def _deserialize_data(self, data: bytes) -> Any:
        """Deserialize data from Redis"""
        
        try:
            # Try JSON first (faster)
            return json.loads(data.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Fall back to pickle
            return pickle.loads(data)
    
    def set(self, key_type: CacheKeyType, identifier: str, data: Any,
            ttl: Optional[int] = None, **kwargs) -> bool:
        """Set data in cache with optional TTL"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        serialized_data = self._serialize_data(data)
        
        try:
            if ttl:
                result = self.sync_client.setex(cache_key, ttl, serialized_data)
            else:
                result = self.sync_client.set(cache_key, serialized_data)
            
            logger.debug(f"Cached data with key: {cache_key}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to cache data: {e}")
            return False
    
    def get(self, key_type: CacheKeyType, identifier: str, **kwargs) -> Optional[Any]:
        """Get data from cache"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            data = self.sync_client.get(cache_key)
            if data is None:
                return None
            
            return self._deserialize_data(data)
            
        except Exception as e:
            logger.error(f"Failed to retrieve cached data: {e}")
            return None
    
    async def async_set(self, key_type: CacheKeyType, identifier: str, data: Any,
                       ttl: Optional[int] = None, **kwargs) -> bool:
        """Async set data in cache"""
        
        if not self.async_client:
            await self.initialize_async_client()
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        serialized_data = self._serialize_data(data)
        
        try:
            if ttl:
                result = await self.async_client.setex(cache_key, ttl, serialized_data)
            else:
                result = await self.async_client.set(cache_key, serialized_data)
            
            logger.debug(f"Async cached data with key: {cache_key}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to async cache data: {e}")
            return False
    
    async def async_get(self, key_type: CacheKeyType, identifier: str, **kwargs) -> Optional[Any]:
        """Async get data from cache"""
        
        if not self.async_client:
            await self.initialize_async_client()
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            data = await self.async_client.get(cache_key)
            if data is None:
                return None
            
            return self._deserialize_data(data)
            
        except Exception as e:
            logger.error(f"Failed to async retrieve cached data: {e}")
            return None
    
    def delete(self, key_type: CacheKeyType, identifier: str, **kwargs) -> bool:
        """Delete data from cache"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            result = self.sync_client.delete(cache_key)
            logger.debug(f"Deleted cache key: {cache_key}")
            return bool(result)
            
        except Exception as e:
            logger.error(f"Failed to delete cached data: {e}")
            return False
    
    def delete_pattern(self, pattern: str) -> int:
        """Delete all keys matching pattern"""
        
        try:
            keys = self.sync_client.keys(pattern)
            if keys:
                result = self.sync_client.delete(*keys)
                logger.info(f"Deleted {result} keys matching pattern: {pattern}")
                return result
            return 0
            
        except Exception as e:
            logger.error(f"Failed to delete keys with pattern {pattern}: {e}")
            return 0
    
    def exists(self, key_type: CacheKeyType, identifier: str, **kwargs) -> bool:
        """Check if key exists in cache"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            return bool(self.sync_client.exists(cache_key))
        except Exception as e:
            logger.error(f"Failed to check key existence: {e}")
            return False
    
    def get_ttl(self, key_type: CacheKeyType, identifier: str, **kwargs) -> int:
        """Get TTL for a key"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            return self.sync_client.ttl(cache_key)
        except Exception as e:
            logger.error(f"Failed to get TTL: {e}")
            return -1
    
    def extend_ttl(self, key_type: CacheKeyType, identifier: str, 
                   ttl: int, **kwargs) -> bool:
        """Extend TTL for existing key"""
        
        cache_key = self._generate_cache_key(key_type, identifier, **kwargs)
        
        try:
            result = self.sync_client.expire(cache_key, ttl)
            return bool(result)
        except Exception as e:
            logger.error(f"Failed to extend TTL: {e}")
            return False
    
    # Pub/Sub functionality
    async def publish(self, channel: str, message: Any) -> int:
        """Publish message to channel"""
        
        if not self.async_client:
            await self.initialize_async_client()
        
        try:
            serialized_message = self._serialize_data(message)
            result = await self.async_client.publish(channel, serialized_message)
            logger.debug(f"Published message to channel {channel}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to publish message: {e}")
            return 0
    
    async def subscribe(self, channel: str, callback: callable):
        """Subscribe to channel with callback"""
        
        if not self.async_client:
            await self.initialize_async_client()
        
        try:
            pubsub = self.async_client.pubsub()
            await pubsub.subscribe(channel)
            
            self.subscribers[channel] = {
                'pubsub': pubsub,
                'callback': callback,
                'task': None
            }
            
            # Start listening task
            task = asyncio.create_task(self._listen_to_channel(channel))
            self.subscribers[channel]['task'] = task
            
            logger.info(f"Subscribed to channel: {channel}")
            
        except Exception as e:
            logger.error(f"Failed to subscribe to channel {channel}: {e}")
    
    async def _listen_to_channel(self, channel: str):
        """Listen to messages on subscribed channel"""
        
        subscriber_info = self.subscribers.get(channel)
        if not subscriber_info:
            return
        
        pubsub = subscriber_info['pubsub']
        callback = subscriber_info['callback']
        
        try:
            async for message in pubsub.listen():
                if message['type'] == 'message':
                    try:
                        data = self._deserialize_data(message['data'])
                        await callback(channel, data)
                    except Exception as e:
                        logger.error(f"Error processing message from {channel}: {e}")
                        
        except Exception as e:
            logger.error(f"Error listening to channel {channel}: {e}")
        finally:
            await pubsub.unsubscribe(channel)
    
    async def unsubscribe(self, channel: str):
        """Unsubscribe from channel"""
        
        if channel in self.subscribers:
            subscriber_info = self.subscribers[channel]
            
            # Cancel listening task
            if subscriber_info['task']:
                subscriber_info['task'].cancel()
            
            # Unsubscribe from channel
            await subscriber_info['pubsub'].unsubscribe(channel)
            
            # Remove from subscribers
            del self.subscribers[channel]
            
            logger.info(f"Unsubscribed from channel: {channel}")
    
    # Advanced caching patterns
    def cache_aside_get(self, key_type: CacheKeyType, identifier: str,
                       fetch_function: callable, ttl: Optional[int] = None,
                       **kwargs) -> Any:
        """Cache-aside pattern: get from cache or fetch and cache"""
        
        # Try to get from cache first
        cached_data = self.get(key_type, identifier, **kwargs)
        if cached_data is not None:
            return cached_data
        
        # Fetch from source
        try:
            data = fetch_function()
            if data is not None:
                # Cache the fetched data
                self.set(key_type, identifier, data, ttl, **kwargs)
            return data
            
        except Exception as e:
            logger.error(f"Failed to fetch data for cache-aside: {e}")
            return None
    
    async def async_cache_aside_get(self, key_type: CacheKeyType, identifier: str,
                                  fetch_function: callable, ttl: Optional[int] = None,
                                  **kwargs) -> Any:
        """Async cache-aside pattern"""
        
        # Try to get from cache first
        cached_data = await self.async_get(key_type, identifier, **kwargs)
        if cached_data is not None:
            return cached_data
        
        # Fetch from source
        try:
            if asyncio.iscoroutinefunction(fetch_function):
                data = await fetch_function()
            else:
                data = fetch_function()
                
            if data is not None:
                # Cache the fetched data
                await self.async_set(key_type, identifier, data, ttl, **kwargs)
            return data
            
        except Exception as e:
            logger.error(f"Failed to fetch data for async cache-aside: {e}")
            return None
    
    def write_through(self, key_type: CacheKeyType, identifier: str,
                     data: Any, write_function: callable,
                     ttl: Optional[int] = None, **kwargs) -> bool:
        """Write-through pattern: write to cache and storage simultaneously"""
        
        try:
            # Write to storage first
            write_result = write_function(data)
            
            if write_result:
                # Write to cache
                cache_result = self.set(key_type, identifier, data, ttl, **kwargs)
                return cache_result
            
            return False
            
        except Exception as e:
            logger.error(f"Failed write-through operation: {e}")
            return False
    
    def write_behind(self, key_type: CacheKeyType, identifier: str,
                    data: Any, ttl: Optional[int] = None, **kwargs) -> bool:
        """Write-behind pattern: write to cache immediately, storage later"""
        
        try:
            # Write to cache immediately
            cache_result = self.set(key_type, identifier, data, ttl, **kwargs)
            
            if cache_result:
                # Queue for background write to storage
                write_queue_key = f"write_queue:{key_type.value}:{identifier}"
                queue_data = {
                    'key_type': key_type.value,
                    'identifier': identifier,
                    'data': data,
                    'kwargs': kwargs,
                    'timestamp': datetime.utcnow().isoformat()
                }
                
                self.sync_client.lpush(write_queue_key, 
                                     json.dumps(queue_data, default=str))
                
            return cache_result
            
        except Exception as e:
            logger.error(f"Failed write-behind operation: {e}")
            return False
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        
        try:
            info = self.sync_client.info()
            
            return {
                'connected_clients': info.get('connected_clients', 0),
                'used_memory': info.get('used_memory', 0),
                'used_memory_human': info.get('used_memory_human', '0B'),
                'keyspace_hits': info.get('keyspace_hits', 0),
                'keyspace_misses': info.get('keyspace_misses', 0),
                'hit_rate': (info.get('keyspace_hits', 0) / 
                           max(1, info.get('keyspace_hits', 0) + info.get('keyspace_misses', 0))),
                'total_commands_processed': info.get('total_commands_processed', 0),
                'uptime_in_seconds': info.get('uptime_in_seconds', 0)
            }
            
        except Exception as e:
            logger.error(f"Failed to get cache stats: {e}")
            return {}
    
    def flush_cache(self, pattern: Optional[str] = None) -> bool:
        """Flush cache (all keys or matching pattern)"""
        
        try:
            if pattern:
                return self.delete_pattern(pattern) > 0
            else:
                result = self.sync_client.flushdb()
                logger.warning("Flushed entire cache database")
                return result
                
        except Exception as e:
            logger.error(f"Failed to flush cache: {e}")
            return False
    
    def close(self):
        """Close Redis connections"""
        
        # Cancel all subscriber tasks
        for channel, subscriber_info in self.subscribers.items():
            if subscriber_info['task']:
                subscriber_info['task'].cancel()
        
        # Close connections
        if self.sync_client:
            self.sync_client.close()
        
        if self.async_client:
            asyncio.create_task(self.async_client.close())
        
        logger.info("Redis connections closed")


class CacheDecorator:
    """Decorator for automatic caching"""
    
    def __init__(self, redis_manager: RedisManager, key_type: CacheKeyType,
                 ttl: Optional[int] = None):
        self.redis_manager = redis_manager
        self.key_type = key_type
        self.ttl = ttl
    
    def __call__(self, func):
        def wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            func_name = func.__name__
            args_hash = hashlib.md5(str(args + tuple(sorted(kwargs.items()))).encode()).hexdigest()
            cache_key = f"{func_name}:{args_hash}"
            
            # Try to get from cache
            cached_result = self.redis_manager.get(self.key_type, cache_key)
            if cached_result is not None:
                return cached_result
            
            # Execute function and cache result
            result = func(*args, **kwargs)
            if result is not None:
                self.redis_manager.set(self.key_type, cache_key, result, self.ttl)
            
            return result
        
        return wrapper


class AsyncCacheDecorator:
    """Async decorator for automatic caching"""
    
    def __init__(self, redis_manager: RedisManager, key_type: CacheKeyType,
                 ttl: Optional[int] = None):
        self.redis_manager = redis_manager
        self.key_type = key_type
        self.ttl = ttl
    
    def __call__(self, func):
        async def wrapper(*args, **kwargs):
            # Generate cache key from function name and arguments
            func_name = func.__name__
            args_hash = hashlib.md5(str(args + tuple(sorted(kwargs.items()))).encode()).hexdigest()
            cache_key = f"{func_name}:{args_hash}"
            
            # Try to get from cache
            cached_result = await self.redis_manager.async_get(self.key_type, cache_key)
            if cached_result is not None:
                return cached_result
            
            # Execute function and cache result
            result = await func(*args, **kwargs)
            if result is not None:
                await self.redis_manager.async_set(self.key_type, cache_key, result, self.ttl)
            
            return result
        
        return wrapper