# backtest_genie/data/multi_source_manager.py

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import asyncio
import aiohttp
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json

logger = logging.getLogger(__name__)


class DataSource(Enum):
    YAHOO = "yahoo"
    NSE = "nse"
    BSE = "bse"
    ALPHA_VANTAGE = "alpha_vantage"
    QUANDL = "quandl"
    IEX = "iex"
    POLYGON = "polygon"
    CUSTOM_API = "custom_api"
    CSV_FILE = "csv_file"


class DataQuality(Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


@dataclass
class DataSourceConfig:
    """Configuration for a data source"""
    name: str
    source_type: DataSource
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    rate_limit: int = 100  # requests per minute
    priority: int = 1  # Higher number = higher priority
    quality_score: float = 1.0  # 0-1 quality rating
    enabled: bool = True
    timeout: int = 30
    retry_attempts: int = 3
    custom_headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class DataPoint:
    """Individual data point with metadata"""
    symbol: str
    timestamp: datetime
    value: float
    data_type: str  # 'price', 'volume', 'fundamental', etc.
    source: DataSource
    quality: DataQuality
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class ConflictResolutionStrategy(Enum):
    HIGHEST_PRIORITY = "highest_priority"
    HIGHEST_QUALITY = "highest_quality"
    AVERAGE_WEIGHTED = "average_weighted"
    MEDIAN = "median"
    MOST_RECENT = "most_recent"
    CONSENSUS = "consensus"


class MultiSourceDataManager:
    """Advanced multi-source data management with conflict resolution"""
    
    def __init__(self, sources: List[DataSourceConfig] = None):
        self.sources = {src.name: src for src in (sources or [])}
        self.data_cache = {}
        self.conflict_log = []
        self.quality_metrics = {}
        self.session_pool = {}
        
    def add_data_source(self, config: DataSourceConfig):
        """Add a new data source"""
        self.sources[config.name] = config
        logger.info(f"Added data source: {config.name}")
    
    def remove_data_source(self, source_name: str):
        """Remove a data source"""
        if source_name in self.sources:
            del self.sources[source_name]
            logger.info(f"Removed data source: {source_name}")
    
    async def fetch_data_from_source(self, source_name: str, symbol: str,
                                   start_date: datetime, end_date: datetime,
                                   data_type: str = 'price') -> List[DataPoint]:
        """Fetch data from a specific source"""
        if source_name not in self.sources:
            raise ValueError(f"Unknown data source: {source_name}")
        
        source_config = self.sources[source_name]
        
        if not source_config.enabled:
            logger.warning(f"Data source {source_name} is disabled")
            return []
        
        try:
            if source_config.source_type == DataSource.YAHOO:
                return await self._fetch_yahoo_data(source_config, symbol, start_date, end_date)
            elif source_config.source_type == DataSource.NSE:
                return await self._fetch_nse_data(source_config, symbol, start_date, end_date)
            elif source_config.source_type == DataSource.BSE:
                return await self._fetch_bse_data(source_config, symbol, start_date, end_date)
            elif source_config.source_type == DataSource.ALPHA_VANTAGE:
                return await self._fetch_alpha_vantage_data(source_config, symbol, start_date, end_date)
            elif source_config.source_type == DataSource.CUSTOM_API:
                return await self._fetch_custom_api_data(source_config, symbol, start_date, end_date)
            else:
                logger.error(f"Unsupported source type: {source_config.source_type}")
                return []
                
        except Exception as e:
            logger.error(f"Error fetching data from {source_name}: {e}")
            return []
    
    async def fetch_data_multi_source(self, symbol: str, start_date: datetime,
                                    end_date: datetime, data_type: str = 'price',
                                    conflict_strategy: ConflictResolutionStrategy = ConflictResolutionStrategy.HIGHEST_PRIORITY) -> pd.DataFrame:
        """Fetch data from multiple sources and resolve conflicts"""
        
        # Fetch from all enabled sources concurrently
        tasks = []
        for source_name, source_config in self.sources.items():
            if source_config.enabled:
                task = self.fetch_data_from_source(
                    source_name, symbol, start_date, end_date, data_type
                )
                tasks.append((source_name, task))
        
        # Execute all tasks
        source_data = {}
        for source_name, task in tasks:
            try:
                data_points = await task
                if data_points:
                    source_data[source_name] = data_points
            except Exception as e:
                logger.error(f"Failed to fetch from {source_name}: {e}")
        
        if not source_data:
            logger.warning(f"No data available for {symbol}")
            return pd.DataFrame()
        
        # Resolve conflicts and create unified dataset
        unified_data = self._resolve_data_conflicts(
            source_data, conflict_strategy
        )
        
        return self._convert_to_dataframe(unified_data)
    
    def _resolve_data_conflicts(self, source_data: Dict[str, List[DataPoint]],
                              strategy: ConflictResolutionStrategy) -> List[DataPoint]:
        """Resolve conflicts between multiple data sources"""
        
        # Group data points by timestamp
        timestamp_groups = {}
        for source_name, data_points in source_data.items():
            for point in data_points:
                ts_key = point.timestamp.strftime('%Y-%m-%d %H:%M:%S')
                if ts_key not in timestamp_groups:
                    timestamp_groups[ts_key] = []
                timestamp_groups[ts_key].append(point)
        
        resolved_data = []
        
        for timestamp_str, points in timestamp_groups.items():
            if len(points) == 1:
                # No conflict
                resolved_data.append(points[0])
            else:
                # Resolve conflict
                resolved_point = self._apply_conflict_resolution(points, strategy)
                resolved_data.append(resolved_point)
                
                # Log conflict
                self.conflict_log.append({
                    'timestamp': timestamp_str,
                    'symbol': points[0].symbol,
                    'num_sources': len(points),
                    'values': [p.value for p in points],
                    'sources': [p.source.value for p in points],
                    'resolved_value': resolved_point.value,
                    'strategy': strategy.value
                })
        
        return resolved_data
    
    def _apply_conflict_resolution(self, points: List[DataPoint],
                                 strategy: ConflictResolutionStrategy) -> DataPoint:
        """Apply specific conflict resolution strategy"""
        
        if strategy == ConflictResolutionStrategy.HIGHEST_PRIORITY:
            # Choose point from highest priority source
            priorities = [self.sources[self._get_source_name(p.source)].priority for p in points]
            max_priority_idx = np.argmax(priorities)
            return points[max_priority_idx]
        
        elif strategy == ConflictResolutionStrategy.HIGHEST_QUALITY:
            # Choose point with highest quality score
            quality_scores = [p.confidence * self.sources[self._get_source_name(p.source)].quality_score 
                            for p in points]
            max_quality_idx = np.argmax(quality_scores)
            return points[max_quality_idx]
        
        elif strategy == ConflictResolutionStrategy.AVERAGE_WEIGHTED:
            # Weighted average based on quality scores
            values = np.array([p.value for p in points])
            weights = np.array([p.confidence * self.sources[self._get_source_name(p.source)].quality_score 
                              for p in points])
            weights = weights / weights.sum()
            
            avg_value = np.average(values, weights=weights)
            
            # Create new data point with averaged value
            base_point = points[0]
            return DataPoint(
                symbol=base_point.symbol,
                timestamp=base_point.timestamp,
                value=avg_value,
                data_type=base_point.data_type,
                source=DataSource.CUSTOM_API,  # Mark as processed
                quality=DataQuality.HIGH,
                confidence=np.mean([p.confidence for p in points]),
                metadata={'resolution_strategy': 'weighted_average', 'num_sources': len(points)}
            )
        
        elif strategy == ConflictResolutionStrategy.MEDIAN:
            # Use median value
            values = [p.value for p in points]
            median_value = np.median(values)
            
            # Find point closest to median
            closest_idx = np.argmin([abs(v - median_value) for v in values])
            median_point = points[closest_idx]
            median_point.value = median_value
            median_point.metadata['resolution_strategy'] = 'median'
            return median_point
        
        elif strategy == ConflictResolutionStrategy.MOST_RECENT:
            # Choose most recently updated data
            most_recent_idx = 0
            for i, point in enumerate(points):
                if 'last_updated' in point.metadata:
                    if point.metadata['last_updated'] > points[most_recent_idx].metadata.get('last_updated', datetime.min):
                        most_recent_idx = i
            return points[most_recent_idx]
        
        elif strategy == ConflictResolutionStrategy.CONSENSUS:
            # Use consensus if values are close, otherwise flag as uncertain
            values = np.array([p.value for p in points])
            std_dev = np.std(values)
            mean_val = np.mean(values)
            
            # If standard deviation is less than 1% of mean, use average
            if std_dev / mean_val < 0.01:
                consensus_point = points[0]
                consensus_point.value = mean_val
                consensus_point.quality = DataQuality.HIGH
                consensus_point.metadata['resolution_strategy'] = 'consensus'
                return consensus_point
            else:
                # High disagreement - mark as low quality
                consensus_point = points[0]
                consensus_point.value = mean_val
                consensus_point.quality = DataQuality.LOW
                consensus_point.confidence = 0.5
                consensus_point.metadata['resolution_strategy'] = 'consensus_uncertain'
                return consensus_point
        
        # Default: return first point
        return points[0]
    
    def _get_source_name(self, source: DataSource) -> str:
        """Get source name from DataSource enum"""
        for name, config in self.sources.items():
            if config.source_type == source:
                return name
        return "unknown"
    
    def _convert_to_dataframe(self, data_points: List[DataPoint]) -> pd.DataFrame:
        """Convert data points to pandas DataFrame"""
        if not data_points:
            return pd.DataFrame()
        
        df_data = []
        for point in data_points:
            row = {
                'timestamp': point.timestamp,
                'symbol': point.symbol,
                'value': point.value,
                'data_type': point.data_type,
                'source': point.source.value,
                'quality': point.quality.value,
                'confidence': point.confidence
            }
            # Add metadata as separate columns
            for key, value in point.metadata.items():
                row[f'meta_{key}'] = value
            df_data.append(row)
        
        df = pd.DataFrame(df_data)
        df.set_index('timestamp', inplace=True)
        df.sort_index(inplace=True)
        
        return df
    
    # Data source specific implementations
    async def _fetch_yahoo_data(self, config: DataSourceConfig, symbol: str,
                              start_date: datetime, end_date: datetime) -> List[DataPoint]:
        """Fetch data from Yahoo Finance"""
        try:
            import yfinance as yf
            
            ticker = yf.Ticker(symbol)
            hist = ticker.history(start=start_date, end=end_date)
            
            data_points = []
            for date, row in hist.iterrows():
                data_points.append(DataPoint(
                    symbol=symbol,
                    timestamp=date.to_pydatetime(),
                    value=row['Close'],
                    data_type='price',
                    source=DataSource.YAHOO,
                    quality=DataQuality.HIGH,
                    confidence=0.9,
                    metadata={'volume': row['Volume'], 'high': row['High'], 'low': row['Low']}
                ))
            
            return data_points
            
        except Exception as e:
            logger.error(f"Yahoo Finance fetch error: {e}")
            return []
    
    async def _fetch_nse_data(self, config: DataSourceConfig, symbol: str,
                            start_date: datetime, end_date: datetime) -> List[DataPoint]:
        """Fetch data from NSE (National Stock Exchange of India)"""
        # Placeholder implementation - would need actual NSE API integration
        logger.info(f"Fetching NSE data for {symbol} (placeholder)")
        return []
    
    async def _fetch_bse_data(self, config: DataSourceConfig, symbol: str,
                            start_date: datetime, end_date: datetime) -> List[DataPoint]:
        """Fetch data from BSE (Bombay Stock Exchange)"""
        # Placeholder implementation - would need actual BSE API integration
        logger.info(f"Fetching BSE data for {symbol} (placeholder)")
        return []
    
    async def _fetch_alpha_vantage_data(self, config: DataSourceConfig, symbol: str,
                                      start_date: datetime, end_date: datetime) -> List[DataPoint]:
        """Fetch data from Alpha Vantage"""
        if not config.api_key:
            logger.error("Alpha Vantage API key not provided")
            return []
        
        # Placeholder implementation
        logger.info(f"Fetching Alpha Vantage data for {symbol} (placeholder)")
        return []
    
    async def _fetch_custom_api_data(self, config: DataSourceConfig, symbol: str,
                                   start_date: datetime, end_date: datetime) -> List[DataPoint]:
        """Fetch data from custom API endpoint"""
        if not config.base_url:
            logger.error("Custom API base URL not provided")
            return []
        
        # Placeholder implementation
        logger.info(f"Fetching custom API data for {symbol} (placeholder)")
        return []
    
    def get_data_quality_report(self) -> Dict[str, Any]:
        """Generate data quality report"""
        report = {
            'total_sources': len(self.sources),
            'enabled_sources': len([s for s in self.sources.values() if s.enabled]),
            'total_conflicts': len(self.conflict_log),
            'conflict_rate': len(self.conflict_log) / max(1, len(self.data_cache)),
            'source_quality_scores': {
                name: config.quality_score 
                for name, config in self.sources.items()
            },
            'recent_conflicts': self.conflict_log[-10:] if self.conflict_log else []
        }
        
        return report