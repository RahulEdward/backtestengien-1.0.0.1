# backtest_genie/infrastructure/database.py

import asyncio
import asyncpg
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import json
from contextlib import asynccontextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, String, Float, DateTime, Boolean, Text, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import uuid

logger = logging.getLogger(__name__)

Base = declarative_base()


@dataclass
class DatabaseConfig:
    """Database configuration"""
    host: str = "localhost"
    port: int = 5432
    database: str = "backtest_genie"
    username: str = "postgres"
    password: str = ""
    pool_size: int = 20
    max_overflow: int = 30
    pool_timeout: int = 30
    pool_recycle: int = 3600
    ssl_mode: str = "prefer"
    application_name: str = "backtest_genie"


class PostgreSQLManager:
    """Production-ready PostgreSQL database manager"""
    
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self.engine = None
        self.session_factory = None
        self.connection_pool = None
        self._initialize_engine()
    
    def _initialize_engine(self):
        """Initialize SQLAlchemy engine with connection pooling"""
        connection_string = (
            f"postgresql://{self.config.username}:{self.config.password}@"
            f"{self.config.host}:{self.config.port}/{self.config.database}"
            f"?sslmode={self.config.ssl_mode}&application_name={self.config.application_name}"
        )
        
        self.engine = create_engine(
            connection_string,
            pool_size=self.config.pool_size,
            max_overflow=self.config.max_overflow,
            pool_timeout=self.config.pool_timeout,
            pool_recycle=self.config.pool_recycle,
            echo=False  # Set to True for SQL debugging
        )
        
        self.session_factory = sessionmaker(bind=self.engine)
        logger.info(f"PostgreSQL engine initialized for {self.config.host}:{self.config.port}")
    
    async def initialize_async_pool(self):
        """Initialize async connection pool"""
        self.connection_pool = await asyncpg.create_pool(
            host=self.config.host,
            port=self.config.port,
            user=self.config.username,
            password=self.config.password,
            database=self.config.database,
            min_size=5,
            max_size=self.config.pool_size,
            command_timeout=60
        )
        logger.info("Async PostgreSQL connection pool initialized")
    
    def create_tables(self):
        """Create all database tables"""
        
        # Historical price data table
        price_data_table = Table(
            'price_data', Base.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('symbol', String(20), nullable=False, index=True),
            Column('timestamp', DateTime, nullable=False, index=True),
            Column('open_price', Float, nullable=False),
            Column('high_price', Float, nullable=False),
            Column('low_price', Float, nullable=False),
            Column('close_price', Float, nullable=False),
            Column('volume', Integer, nullable=False),
            Column('adjusted_close', Float),
            Column('data_source', String(50), nullable=False),
            Column('created_at', DateTime, default=datetime.utcnow),
            Column('updated_at', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow),
            Index('idx_symbol_timestamp', 'symbol', 'timestamp'),
            Index('idx_timestamp_symbol', 'timestamp', 'symbol')
        )
        
        # Portfolio positions table
        positions_table = Table(
            'portfolio_positions', Base.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('user_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('portfolio_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('symbol', String(20), nullable=False),
            Column('quantity', Float, nullable=False),
            Column('average_price', Float, nullable=False),
            Column('current_price', Float),
            Column('market_value', Float),
            Column('unrealized_pnl', Float),
            Column('realized_pnl', Float, default=0.0),
            Column('position_type', String(10), nullable=False),  # 'long' or 'short'
            Column('entry_date', DateTime, nullable=False),
            Column('last_updated', DateTime, default=datetime.utcnow, onupdate=datetime.utcnow),
            Column('metadata', JSONB),
            Index('idx_user_portfolio', 'user_id', 'portfolio_id'),
            Index('idx_symbol_entry_date', 'symbol', 'entry_date')
        )
        
        # Risk metrics table
        risk_metrics_table = Table(
            'risk_metrics', Base.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('portfolio_id', UUID(as_uuid=True), nullable=False, index=True),
            Column('calculation_date', DateTime, nullable=False, index=True),
            Column('var_95', Float),
            Column('var_99', Float),
            Column('cvar_95', Float),
            Column('cvar_99', Float),
            Column('max_drawdown', Float),
            Column('sharpe_ratio', Float),
            Column('sortino_ratio', Float),
            Column('beta', Float),
            Column('alpha', Float),
            Column('volatility', Float),
            Column('correlation_matrix', JSONB),
            Column('stress_test_results', JSONB),
            Column('created_at', DateTime, default=datetime.utcnow),
            Index('idx_portfolio_calc_date', 'portfolio_id', 'calculation_date')
        )
        
        # Audit log table
        audit_log_table = Table(
            'audit_log', Base.metadata,
            Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
            Column('user_id', UUID(as_uuid=True), index=True),
            Column('session_id', String(100), index=True),
            Column('action', String(100), nullable=False),
            Column('resource_type', String(50), nullable=False),
            Column('resource_id', String(100)),
            Column('details', JSONB),
            Column('ip_address', String(45)),
            Column('user_agent', Text),
            Column('timestamp', DateTime, default=datetime.utcnow, index=True),
            Column('success', Boolean, default=True),
            Column('error_message', Text),
            Index('idx_user_timestamp', 'user_id', 'timestamp'),
            Index('idx_action_timestamp', 'action', 'timestamp')
        )
        
        # Create all tables
        Base.metadata.create_all(self.engine)
        logger.info("Database tables created successfully")
    
    @asynccontextmanager
    async def get_async_connection(self):
        """Get async database connection from pool"""
        if not self.connection_pool:
            await self.initialize_async_pool()
        
        async with self.connection_pool.acquire() as connection:
            yield connection
    
    def get_session(self):
        """Get database session"""
        return self.session_factory()
    
    async def execute_query(self, query: str, params: Dict = None) -> List[Dict]:
        """Execute async query and return results"""
        async with self.get_async_connection() as conn:
            if params:
                result = await conn.fetch(query, *params.values())
            else:
                result = await conn.fetch(query)
            
            return [dict(row) for row in result]
    
    async def execute_command(self, command: str, params: Dict = None) -> str:
        """Execute async command (INSERT, UPDATE, DELETE)"""
        async with self.get_async_connection() as conn:
            if params:
                result = await conn.execute(command, *params.values())
            else:
                result = await conn.execute(command)
            
            return result
    
    async def bulk_insert_price_data(self, price_data: pd.DataFrame, 
                                   data_source: str = "unknown"):
        """Bulk insert price data efficiently"""
        
        if price_data.empty:
            return
        
        # Prepare data for insertion
        records = []
        for idx, row in price_data.iterrows():
            record = (
                str(uuid.uuid4()),  # id
                row.get('symbol', 'UNKNOWN'),  # symbol
                idx if isinstance(idx, datetime) else datetime.now(),  # timestamp
                float(row.get('Open', row.get('open', 0))),  # open_price
                float(row.get('High', row.get('high', 0))),  # high_price
                float(row.get('Low', row.get('low', 0))),  # low_price
                float(row.get('Close', row.get('close', 0))),  # close_price
                int(row.get('Volume', row.get('volume', 0))),  # volume
                float(row.get('Adj Close', row.get('adjusted_close', 0))),  # adjusted_close
                data_source,  # data_source
                datetime.utcnow(),  # created_at
                datetime.utcnow()   # updated_at
            )
            records.append(record)
        
        # Bulk insert using COPY
        async with self.get_async_connection() as conn:
            await conn.copy_records_to_table(
                'price_data',
                records=records,
                columns=[
                    'id', 'symbol', 'timestamp', 'open_price', 'high_price',
                    'low_price', 'close_price', 'volume', 'adjusted_close',
                    'data_source', 'created_at', 'updated_at'
                ]
            )
        
        logger.info(f"Bulk inserted {len(records)} price records")
    
    async def get_price_data(self, symbol: str, start_date: datetime,
                           end_date: datetime) -> pd.DataFrame:
        """Retrieve price data for a symbol"""
        
        query = """
            SELECT timestamp, open_price, high_price, low_price, 
                   close_price, volume, adjusted_close
            FROM price_data 
            WHERE symbol = $1 AND timestamp >= $2 AND timestamp <= $3
            ORDER BY timestamp ASC
        """
        
        async with self.get_async_connection() as conn:
            rows = await conn.fetch(query, symbol, start_date, end_date)
        
        if not rows:
            return pd.DataFrame()
        
        df = pd.DataFrame([dict(row) for row in rows])
        df.set_index('timestamp', inplace=True)
        df.columns = ['Open', 'High', 'Low', 'Close', 'Volume', 'Adj Close']
        
        return df
    
    async def store_risk_metrics(self, portfolio_id: str, metrics: Dict[str, Any]):
        """Store calculated risk metrics"""
        
        query = """
            INSERT INTO risk_metrics (
                id, portfolio_id, calculation_date, var_95, var_99, cvar_95, cvar_99,
                max_drawdown, sharpe_ratio, sortino_ratio, beta, alpha, volatility,
                correlation_matrix, stress_test_results
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
        """
        
        params = (
            str(uuid.uuid4()),
            portfolio_id,
            datetime.utcnow(),
            metrics.get('var_95'),
            metrics.get('var_99'),
            metrics.get('cvar_95'),
            metrics.get('cvar_99'),
            metrics.get('max_drawdown'),
            metrics.get('sharpe_ratio'),
            metrics.get('sortino_ratio'),
            metrics.get('beta'),
            metrics.get('alpha'),
            metrics.get('volatility'),
            json.dumps(metrics.get('correlation_matrix', {})),
            json.dumps(metrics.get('stress_test_results', {}))
        )
        
        async with self.get_async_connection() as conn:
            await conn.execute(query, *params)
        
        logger.info(f"Risk metrics stored for portfolio {portfolio_id}")
    
    def close(self):
        """Close database connections"""
        if self.engine:
            self.engine.dispose()
        
        if self.connection_pool:
            asyncio.create_task(self.connection_pool.close())
        
        logger.info("Database connections closed")


class TimescaleDBManager(PostgreSQLManager):
    """TimescaleDB extension for time-series data optimization"""
    
    def __init__(self, config: DatabaseConfig):
        super().__init__(config)
        self.hypertables_created = False
    
    def create_hypertables(self):
        """Create TimescaleDB hypertables for time-series optimization"""
        
        with self.engine.connect() as conn:
            # Enable TimescaleDB extension
            try:
                conn.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;")
                logger.info("TimescaleDB extension enabled")
            except Exception as e:
                logger.warning(f"Could not enable TimescaleDB extension: {e}")
                return
            
            # Create hypertable for price data
            try:
                conn.execute("""
                    SELECT create_hypertable('price_data', 'timestamp',
                                           chunk_time_interval => INTERVAL '1 day',
                                           if_not_exists => TRUE);
                """)
                logger.info("Price data hypertable created")
            except Exception as e:
                logger.warning(f"Could not create price_data hypertable: {e}")
            
            # Create hypertable for risk metrics
            try:
                conn.execute("""
                    SELECT create_hypertable('risk_metrics', 'calculation_date',
                                           chunk_time_interval => INTERVAL '1 day',
                                           if_not_exists => TRUE);
                """)
                logger.info("Risk metrics hypertable created")
            except Exception as e:
                logger.warning(f"Could not create risk_metrics hypertable: {e}")
            
            # Create continuous aggregates for common queries
            self._create_continuous_aggregates(conn)
            
            conn.commit()
            self.hypertables_created = True
    
    def _create_continuous_aggregates(self, conn):
        """Create continuous aggregates for performance optimization"""
        
        # Daily OHLCV aggregation
        try:
            conn.execute("""
                CREATE MATERIALIZED VIEW IF NOT EXISTS daily_ohlcv
                WITH (timescaledb.continuous) AS
                SELECT 
                    symbol,
                    time_bucket('1 day', timestamp) AS day,
                    first(open_price, timestamp) AS open,
                    max(high_price) AS high,
                    min(low_price) AS low,
                    last(close_price, timestamp) AS close,
                    sum(volume) AS volume,
                    avg(close_price) AS avg_price
                FROM price_data
                GROUP BY symbol, day
                WITH NO DATA;
            """)
            
            # Add refresh policy
            conn.execute("""
                SELECT add_continuous_aggregate_policy('daily_ohlcv',
                    start_offset => INTERVAL '3 days',
                    end_offset => INTERVAL '1 hour',
                    schedule_interval => INTERVAL '1 hour');
            """)
            
            logger.info("Daily OHLCV continuous aggregate created")
            
        except Exception as e:
            logger.warning(f"Could not create daily OHLCV aggregate: {e}")
        
        # Weekly risk metrics aggregation
        try:
            conn.execute("""
                CREATE MATERIALIZED VIEW IF NOT EXISTS weekly_risk_metrics
                WITH (timescaledb.continuous) AS
                SELECT 
                    portfolio_id,
                    time_bucket('1 week', calculation_date) AS week,
                    avg(var_95) AS avg_var_95,
                    avg(var_99) AS avg_var_99,
                    avg(sharpe_ratio) AS avg_sharpe_ratio,
                    avg(volatility) AS avg_volatility,
                    min(max_drawdown) AS min_drawdown
                FROM risk_metrics
                GROUP BY portfolio_id, week
                WITH NO DATA;
            """)
            
            conn.execute("""
                SELECT add_continuous_aggregate_policy('weekly_risk_metrics',
                    start_offset => INTERVAL '1 week',
                    end_offset => INTERVAL '1 day',
                    schedule_interval => INTERVAL '1 day');
            """)
            
            logger.info("Weekly risk metrics continuous aggregate created")
            
        except Exception as e:
            logger.warning(f"Could not create weekly risk metrics aggregate: {e}")
    
    async def get_aggregated_ohlcv(self, symbol: str, start_date: datetime,
                                 end_date: datetime, interval: str = '1 day') -> pd.DataFrame:
        """Get aggregated OHLCV data using continuous aggregates"""
        
        if interval == '1 day':
            query = """
                SELECT day as timestamp, open, high, low, close, volume, avg_price
                FROM daily_ohlcv
                WHERE symbol = $1 AND day >= $2 AND day <= $3
                ORDER BY day ASC
            """
        else:
            # For other intervals, use time_bucket
            query = f"""
                SELECT 
                    time_bucket('{interval}', timestamp) AS timestamp,
                    first(open_price, timestamp) AS open,
                    max(high_price) AS high,
                    min(low_price) AS low,
                    last(close_price, timestamp) AS close,
                    sum(volume) AS volume
                FROM price_data
                WHERE symbol = $1 AND timestamp >= $2 AND timestamp <= $3
                GROUP BY time_bucket('{interval}', timestamp)
                ORDER BY timestamp ASC
            """
        
        async with self.get_async_connection() as conn:
            rows = await conn.fetch(query, symbol, start_date, end_date)
        
        if not rows:
            return pd.DataFrame()
        
        df = pd.DataFrame([dict(row) for row in rows])
        df.set_index('timestamp', inplace=True)
        
        return df
    
    def setup_data_retention(self, table_name: str, retention_period: str):
        """Setup automatic data retention policies"""
        
        with self.engine.connect() as conn:
            try:
                conn.execute(f"""
                    SELECT add_retention_policy('{table_name}', INTERVAL '{retention_period}');
                """)
                logger.info(f"Retention policy set for {table_name}: {retention_period}")
            except Exception as e:
                logger.warning(f"Could not set retention policy for {table_name}: {e}")
    
    def setup_compression(self, table_name: str, compress_after: str = '7 days'):
        """Setup automatic compression for old data"""
        
        with self.engine.connect() as conn:
            try:
                conn.execute(f"""
                    ALTER TABLE {table_name} SET (
                        timescaledb.compress,
                        timescaledb.compress_segmentby = 'symbol'
                    );
                """)
                
                conn.execute(f"""
                    SELECT add_compression_policy('{table_name}', INTERVAL '{compress_after}');
                """)
                
                logger.info(f"Compression policy set for {table_name}: {compress_after}")
                
            except Exception as e:
                logger.warning(f"Could not set compression policy for {table_name}: {e}")


class MultiTenantDatabaseManager:
    """Multi-tenant database manager with user isolation"""
    
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self.tenant_managers = {}
        self.master_manager = PostgreSQLManager(config)
    
    def get_tenant_manager(self, tenant_id: str) -> PostgreSQLManager:
        """Get database manager for specific tenant"""
        
        if tenant_id not in self.tenant_managers:
            # Create tenant-specific database configuration
            tenant_config = DatabaseConfig(
                host=self.config.host,
                port=self.config.port,
                database=f"{self.config.database}_{tenant_id}",
                username=self.config.username,
                password=self.config.password,
                pool_size=max(5, self.config.pool_size // 4),  # Smaller pool per tenant
                max_overflow=max(10, self.config.max_overflow // 4)
            )
            
            self.tenant_managers[tenant_id] = PostgreSQLManager(tenant_config)
            
            # Create tenant database if it doesn't exist
            self._create_tenant_database(tenant_id)
        
        return self.tenant_managers[tenant_id]
    
    def _create_tenant_database(self, tenant_id: str):
        """Create database for new tenant"""
        
        database_name = f"{self.config.database}_{tenant_id}"
        
        with self.master_manager.engine.connect() as conn:
            # Check if database exists
            result = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (database_name,)
            )
            
            if not result.fetchone():
                # Create new database for tenant
                conn.execute(f"CREATE DATABASE {database_name}")
                logger.info(f"Created database for tenant: {tenant_id}")
                
                # Initialize tables for tenant
                tenant_manager = self.tenant_managers[tenant_id]
                tenant_manager.create_tables()
    
    def close_all(self):
        """Close all tenant database connections"""
        for manager in self.tenant_managers.values():
            manager.close()
        
        self.master_manager.close()
        logger.info("All tenant database connections closed")