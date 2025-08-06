# backtest_genie/data/fundamental_data.py

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import requests
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import time

logger = logging.getLogger(__name__)


class FundamentalMetric(Enum):
    # Valuation Ratios
    PE_RATIO = "pe_ratio"
    PB_RATIO = "pb_ratio"
    PS_RATIO = "ps_ratio"
    PEG_RATIO = "peg_ratio"
    EV_EBITDA = "ev_ebitda"
    EV_SALES = "ev_sales"
    
    # Profitability Ratios
    ROE = "roe"
    ROA = "roa"
    ROIC = "roic"
    GROSS_MARGIN = "gross_margin"
    OPERATING_MARGIN = "operating_margin"
    NET_MARGIN = "net_margin"
    
    # Liquidity Ratios
    CURRENT_RATIO = "current_ratio"
    QUICK_RATIO = "quick_ratio"
    CASH_RATIO = "cash_ratio"
    
    # Leverage Ratios
    DEBT_TO_EQUITY = "debt_to_equity"
    DEBT_TO_ASSETS = "debt_to_assets"
    INTEREST_COVERAGE = "interest_coverage"
    
    # Efficiency Ratios
    ASSET_TURNOVER = "asset_turnover"
    INVENTORY_TURNOVER = "inventory_turnover"
    RECEIVABLES_TURNOVER = "receivables_turnover"
    
    # Growth Metrics
    REVENUE_GROWTH = "revenue_growth"
    EARNINGS_GROWTH = "earnings_growth"
    DIVIDEND_GROWTH = "dividend_growth"
    
    # Financial Statement Items
    REVENUE = "revenue"
    NET_INCOME = "net_income"
    TOTAL_ASSETS = "total_assets"
    TOTAL_DEBT = "total_debt"
    SHAREHOLDERS_EQUITY = "shareholders_equity"
    FREE_CASH_FLOW = "free_cash_flow"
    BOOK_VALUE_PER_SHARE = "book_value_per_share"
    EARNINGS_PER_SHARE = "earnings_per_share"
    DIVIDEND_PER_SHARE = "dividend_per_share"


@dataclass
class FundamentalData:
    """Fundamental data point"""
    symbol: str
    metric: FundamentalMetric
    value: float
    period: str  # 'Q1 2023', 'FY 2023', etc.
    period_end_date: datetime
    report_date: datetime
    currency: str = "USD"
    source: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'symbol': self.symbol,
            'metric': self.metric.value,
            'value': self.value,
            'period': self.period,
            'period_end_date': self.period_end_date.isoformat(),
            'report_date': self.report_date.isoformat(),
            'currency': self.currency,
            'source': self.source,
            'metadata': json.dumps(self.metadata)
        }


class FundamentalDataProvider:
    """Base class for fundamental data providers"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key
        self.rate_limit_delay = 1.0  # seconds between requests
        self.last_request_time = 0
    
    def _rate_limit(self):
        """Implement rate limiting"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - time_since_last)
        self.last_request_time = time.time()
    
    def get_financial_statements(self, symbol: str, 
                               statement_type: str = 'income') -> pd.DataFrame:
        """Get financial statements (income, balance, cash_flow)"""
        raise NotImplementedError
    
    def get_key_metrics(self, symbol: str) -> Dict[str, float]:
        """Get key financial metrics"""
        raise NotImplementedError
    
    def get_ratios(self, symbol: str) -> Dict[str, float]:
        """Get financial ratios"""
        raise NotImplementedError


class AlphaVantageProvider(FundamentalDataProvider):
    """Alpha Vantage fundamental data provider"""
    
    def __init__(self, api_key: str):
        super().__init__(api_key)
        self.base_url = "https://www.alphavantage.co/query"
        self.rate_limit_delay = 12.0  # 5 requests per minute
    
    def get_financial_statements(self, symbol: str, 
                               statement_type: str = 'income') -> pd.DataFrame:
        """Get financial statements from Alpha Vantage"""
        self._rate_limit()
        
        function_map = {
            'income': 'INCOME_STATEMENT',
            'balance': 'BALANCE_SHEET',
            'cash_flow': 'CASH_FLOW'
        }
        
        if statement_type not in function_map:
            raise ValueError(f"Invalid statement type: {statement_type}")
        
        params = {
            'function': function_map[statement_type],
            'symbol': symbol,
            'apikey': self.api_key
        }
        
        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if 'Error Message' in data:
                logger.error(f"Alpha Vantage error: {data['Error Message']}")
                return pd.DataFrame()
            
            # Parse annual reports
            annual_reports = data.get('annualReports', [])
            if not annual_reports:
                return pd.DataFrame()
            
            df = pd.DataFrame(annual_reports)
            df['fiscalDateEnding'] = pd.to_datetime(df['fiscalDateEnding'])
            df.set_index('fiscalDateEnding', inplace=True)
            df.sort_index(ascending=False, inplace=True)
            
            # Convert string numbers to float
            for col in df.columns:
                if col != 'fiscalDateEnding':
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            return df
            
        except Exception as e:
            logger.error(f"Error fetching {statement_type} statement for {symbol}: {e}")
            return pd.DataFrame()
    
    def get_key_metrics(self, symbol: str) -> Dict[str, float]:
        """Get key metrics from Alpha Vantage"""
        self._rate_limit()
        
        params = {
            'function': 'OVERVIEW',
            'symbol': symbol,
            'apikey': self.api_key
        }
        
        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if 'Error Message' in data:
                logger.error(f"Alpha Vantage error: {data['Error Message']}")
                return {}
            
            # Extract key metrics
            metrics = {}
            metric_mapping = {
                'PERatio': FundamentalMetric.PE_RATIO,
                'PriceToBookRatio': FundamentalMetric.PB_RATIO,
                'PriceToSalesRatioTTM': FundamentalMetric.PS_RATIO,
                'PEGRatio': FundamentalMetric.PEG_RATIO,
                'ReturnOnEquityTTM': FundamentalMetric.ROE,
                'ReturnOnAssetsTTM': FundamentalMetric.ROA,
                'GrossProfitTTM': FundamentalMetric.GROSS_MARGIN,
                'OperatingMarginTTM': FundamentalMetric.OPERATING_MARGIN,
                'ProfitMargin': FundamentalMetric.NET_MARGIN,
                'DebtToEquityRatio': FundamentalMetric.DEBT_TO_EQUITY,
                'CurrentRatio': FundamentalMetric.CURRENT_RATIO,
                'QuickRatio': FundamentalMetric.QUICK_RATIO,
                'RevenuePerShareTTM': FundamentalMetric.REVENUE,
                'EPS': FundamentalMetric.EARNINGS_PER_SHARE,
                'DividendPerShare': FundamentalMetric.DIVIDEND_PER_SHARE,
                'BookValue': FundamentalMetric.BOOK_VALUE_PER_SHARE
            }
            
            for api_key, metric_enum in metric_mapping.items():
                if api_key in data and data[api_key] not in ['None', '-', '']:
                    try:
                        metrics[metric_enum.value] = float(data[api_key])
                    except (ValueError, TypeError):
                        continue
            
            return metrics
            
        except Exception as e:
            logger.error(f"Error fetching key metrics for {symbol}: {e}")
            return {}


class FundamentalDataManager:
    """Comprehensive fundamental data management system"""
    
    def __init__(self, db_path: str = "fundamental_data.db"):
        self.db_path = db_path
        self.providers = {}
        self.conn = None
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize SQLite database for fundamental data"""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create tables
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS fundamental_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                metric TEXT NOT NULL,
                value REAL NOT NULL,
                period TEXT NOT NULL,
                period_end_date TEXT NOT NULL,
                report_date TEXT NOT NULL,
                currency TEXT DEFAULT 'USD',
                source TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, metric, period, source)
            )
        ''')
        
        # Create indexes
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_symbol_metric ON fundamental_data(symbol, metric)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_period_end ON fundamental_data(period_end_date)')
        
        self.conn.commit()
    
    def add_provider(self, name: str, provider: FundamentalDataProvider):
        """Add a fundamental data provider"""
        self.providers[name] = provider
        logger.info(f"Added fundamental data provider: {name}")
    
    def update_fundamental_data(self, symbol: str, provider_name: str = None):
        """Update fundamental data for a symbol"""
        providers_to_use = [provider_name] if provider_name else list(self.providers.keys())
        
        for prov_name in providers_to_use:
            if prov_name not in self.providers:
                logger.warning(f"Provider {prov_name} not found")
                continue
            
            provider = self.providers[prov_name]
            
            try:
                # Get key metrics
                metrics = provider.get_key_metrics(symbol)
                current_date = datetime.now()
                
                for metric_name, value in metrics.items():
                    fundamental_data = FundamentalData(
                        symbol=symbol,
                        metric=FundamentalMetric(metric_name),
                        value=value,
                        period="TTM",  # Trailing Twelve Months
                        period_end_date=current_date,
                        report_date=current_date,
                        source=prov_name
                    )
                    
                    self._store_fundamental_data(fundamental_data)
                
                # Get financial statements
                for statement_type in ['income', 'balance', 'cash_flow']:
                    df = provider.get_financial_statements(symbol, statement_type)
                    if not df.empty:
                        self._store_financial_statement(symbol, df, statement_type, prov_name)
                
                logger.info(f"Updated fundamental data for {symbol} from {prov_name}")
                
            except Exception as e:
                logger.error(f"Error updating fundamental data for {symbol} from {prov_name}: {e}")
    
    def _store_fundamental_data(self, data: FundamentalData):
        """Store fundamental data in database"""
        data_dict = data.to_dict()
        
        query = '''
            INSERT OR REPLACE INTO fundamental_data (
                symbol, metric, value, period, period_end_date,
                report_date, currency, source, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''
        
        self.conn.execute(query, (
            data_dict['symbol'], data_dict['metric'], data_dict['value'],
            data_dict['period'], data_dict['period_end_date'],
            data_dict['report_date'], data_dict['currency'],
            data_dict['source'], data_dict['metadata']
        ))
        
        self.conn.commit()
    
    def _store_financial_statement(self, symbol: str, df: pd.DataFrame,
                                 statement_type: str, source: str):
        """Store financial statement data"""
        for date, row in df.iterrows():
            period = f"{statement_type.upper()}_{date.year}"
            
            for column, value in row.items():
                if pd.notna(value) and isinstance(value, (int, float)):
                    # Map column names to metrics (simplified)
                    metric_name = self._map_column_to_metric(column, statement_type)
                    if metric_name:
                        fundamental_data = FundamentalData(
                            symbol=symbol,
                            metric=metric_name,
                            value=float(value),
                            period=period,
                            period_end_date=date.to_pydatetime(),
                            report_date=datetime.now(),
                            source=source,
                            metadata={'statement_type': statement_type, 'column': column}
                        )
                        
                        self._store_fundamental_data(fundamental_data)
    
    def _map_column_to_metric(self, column: str, statement_type: str) -> Optional[FundamentalMetric]:
        """Map financial statement column to metric enum"""
        column_lower = column.lower()
        
        # Income statement mappings
        if statement_type == 'income':
            if 'totalrevenue' in column_lower or 'revenue' in column_lower:
                return FundamentalMetric.REVENUE
            elif 'netincome' in column_lower:
                return FundamentalMetric.NET_INCOME
            elif 'grossprofit' in column_lower:
                return FundamentalMetric.GROSS_MARGIN
        
        # Balance sheet mappings
        elif statement_type == 'balance':
            if 'totalassets' in column_lower:
                return FundamentalMetric.TOTAL_ASSETS
            elif 'totaldebt' in column_lower or 'longtermdebttotal' in column_lower:
                return FundamentalMetric.TOTAL_DEBT
            elif 'totalsharehoderequity' in column_lower:
                return FundamentalMetric.SHAREHOLDERS_EQUITY
        
        # Cash flow mappings
        elif statement_type == 'cash_flow':
            if 'operatingcashflow' in column_lower:
                return FundamentalMetric.FREE_CASH_FLOW
        
        return None
    
    def get_fundamental_data(self, symbol: str, 
                           metrics: List[FundamentalMetric] = None,
                           start_date: datetime = None,
                           end_date: datetime = None) -> pd.DataFrame:
        """Retrieve fundamental data"""
        
        query = "SELECT * FROM fundamental_data WHERE symbol = ?"
        params = [symbol]
        
        if metrics:
            placeholders = ','.join(['?' for _ in metrics])
            query += f" AND metric IN ({placeholders})"
            params.extend([m.value for m in metrics])
        
        if start_date:
            query += " AND period_end_date >= ?"
            params.append(start_date.isoformat())
        
        if end_date:
            query += " AND period_end_date <= ?"
            params.append(end_date.isoformat())
        
        query += " ORDER BY period_end_date DESC, metric"
        
        cursor = self.conn.execute(query, params)
        rows = cursor.fetchall()
        
        if not rows:
            return pd.DataFrame()
        
        data = []
        for row in rows:
            data.append({
                'symbol': row['symbol'],
                'metric': row['metric'],
                'value': row['value'],
                'period': row['period'],
                'period_end_date': pd.to_datetime(row['period_end_date']),
                'source': row['source']
            })
        
        df = pd.DataFrame(data)
        return df
    
    def calculate_derived_metrics(self, symbol: str) -> Dict[str, float]:
        """Calculate derived financial metrics"""
        
        # Get latest fundamental data
        df = self.get_fundamental_data(symbol)
        if df.empty:
            return {}
        
        # Get most recent values for each metric
        latest_data = df.groupby('metric')['value'].last().to_dict()
        
        derived_metrics = {}
        
        # Calculate ratios if base metrics are available
        try:
            # P/E ratio calculation (if we have price data)
            if 'earnings_per_share' in latest_data and latest_data['earnings_per_share'] > 0:
                # Would need current price - placeholder
                pass
            
            # ROE calculation
            if ('net_income' in latest_data and 
                'shareholders_equity' in latest_data and 
                latest_data['shareholders_equity'] > 0):
                derived_metrics['roe'] = (latest_data['net_income'] / 
                                        latest_data['shareholders_equity']) * 100
            
            # Debt-to-Equity ratio
            if ('total_debt' in latest_data and 
                'shareholders_equity' in latest_data and 
                latest_data['shareholders_equity'] > 0):
                derived_metrics['debt_to_equity'] = (latest_data['total_debt'] / 
                                                   latest_data['shareholders_equity'])
            
            # Asset turnover
            if ('revenue' in latest_data and 
                'total_assets' in latest_data and 
                latest_data['total_assets'] > 0):
                derived_metrics['asset_turnover'] = (latest_data['revenue'] / 
                                                   latest_data['total_assets'])
            
        except Exception as e:
            logger.error(f"Error calculating derived metrics for {symbol}: {e}")
        
        return derived_metrics
    
    def get_peer_comparison(self, symbol: str, 
                          peer_symbols: List[str],
                          metrics: List[FundamentalMetric]) -> pd.DataFrame:
        """Compare fundamental metrics across peer companies"""
        
        all_symbols = [symbol] + peer_symbols
        comparison_data = []
        
        for sym in all_symbols:
            df = self.get_fundamental_data(sym, metrics)
            if not df.empty:
                # Get latest values
                latest = df.groupby('metric')['value'].last()
                row_data = {'symbol': sym}
                row_data.update(latest.to_dict())
                comparison_data.append(row_data)
        
        if not comparison_data:
            return pd.DataFrame()
        
        comparison_df = pd.DataFrame(comparison_data)
        comparison_df.set_index('symbol', inplace=True)
        
        return comparison_df
    
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()