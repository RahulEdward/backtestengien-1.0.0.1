# backtest_genie/data/corporate_actions_db.py

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import sqlite3
import logging
import json

logger = logging.getLogger(__name__)


class CorporateActionType(Enum):
    DIVIDEND = "dividend"
    STOCK_SPLIT = "stock_split"
    BONUS_ISSUE = "bonus_issue"
    RIGHTS_ISSUE = "rights_issue"
    SPIN_OFF = "spin_off"
    MERGER = "merger"
    ACQUISITION = "acquisition"
    DELISTING = "delisting"
    SYMBOL_CHANGE = "symbol_change"
    STOCK_DIVIDEND = "stock_dividend"
    SPECIAL_DIVIDEND = "special_dividend"


@dataclass
class CorporateAction:
    """Corporate action data structure"""
    symbol: str
    action_type: CorporateActionType
    ex_date: datetime
    record_date: Optional[datetime] = None
    payment_date: Optional[datetime] = None
    announcement_date: Optional[datetime] = None
    
    # Action-specific parameters
    dividend_amount: Optional[float] = None
    split_ratio: Optional[Tuple[int, int]] = None  # (new_shares, old_shares)
    bonus_ratio: Optional[Tuple[int, int]] = None  # (bonus_shares, existing_shares)
    rights_ratio: Optional[Tuple[int, int]] = None
    rights_price: Optional[float] = None
    
    # Additional metadata
    currency: str = "USD"
    description: str = ""
    source: str = ""
    verified: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage"""
        return {
            'symbol': self.symbol,
            'action_type': self.action_type.value,
            'ex_date': self.ex_date.isoformat(),
            'record_date': self.record_date.isoformat() if self.record_date else None,
            'payment_date': self.payment_date.isoformat() if self.payment_date else None,
            'announcement_date': self.announcement_date.isoformat() if self.announcement_date else None,
            'dividend_amount': self.dividend_amount,
            'split_ratio': list(self.split_ratio) if self.split_ratio else None,
            'bonus_ratio': list(self.bonus_ratio) if self.bonus_ratio else None,
            'rights_ratio': list(self.rights_ratio) if self.rights_ratio else None,
            'rights_price': self.rights_price,
            'currency': self.currency,
            'description': self.description,
            'source': self.source,
            'verified': self.verified,
            'metadata': json.dumps(self.metadata)
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CorporateAction':
        """Create from dictionary"""
        return cls(
            symbol=data['symbol'],
            action_type=CorporateActionType(data['action_type']),
            ex_date=datetime.fromisoformat(data['ex_date']),
            record_date=datetime.fromisoformat(data['record_date']) if data['record_date'] else None,
            payment_date=datetime.fromisoformat(data['payment_date']) if data['payment_date'] else None,
            announcement_date=datetime.fromisoformat(data['announcement_date']) if data['announcement_date'] else None,
            dividend_amount=data['dividend_amount'],
            split_ratio=tuple(data['split_ratio']) if data['split_ratio'] else None,
            bonus_ratio=tuple(data['bonus_ratio']) if data['bonus_ratio'] else None,
            rights_ratio=tuple(data['rights_ratio']) if data['rights_ratio'] else None,
            rights_price=data['rights_price'],
            currency=data['currency'],
            description=data['description'],
            source=data['source'],
            verified=data['verified'],
            metadata=json.loads(data['metadata']) if data['metadata'] else {}
        )


class CorporateActionsDatabase:
    """Corporate actions database with automatic adjustments"""
    
    def __init__(self, db_path: str = "corporate_actions.db"):
        self.db_path = db_path
        self.conn = None
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize SQLite database"""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create tables
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS corporate_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                action_type TEXT NOT NULL,
                ex_date TEXT NOT NULL,
                record_date TEXT,
                payment_date TEXT,
                announcement_date TEXT,
                dividend_amount REAL,
                split_ratio TEXT,
                bonus_ratio TEXT,
                rights_ratio TEXT,
                rights_price REAL,
                currency TEXT DEFAULT 'USD',
                description TEXT,
                source TEXT,
                verified BOOLEAN DEFAULT FALSE,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create indexes
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_symbol ON corporate_actions(symbol)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_ex_date ON corporate_actions(ex_date)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_action_type ON corporate_actions(action_type)')
        
        self.conn.commit()
    
    def add_corporate_action(self, action: CorporateAction) -> int:
        """Add corporate action to database"""
        data = action.to_dict()
        
        query = '''
            INSERT INTO corporate_actions (
                symbol, action_type, ex_date, record_date, payment_date,
                announcement_date, dividend_amount, split_ratio, bonus_ratio,
                rights_ratio, rights_price, currency, description, source,
                verified, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''
        
        cursor = self.conn.execute(query, (
            data['symbol'], data['action_type'], data['ex_date'],
            data['record_date'], data['payment_date'], data['announcement_date'],
            data['dividend_amount'], json.dumps(data['split_ratio']),
            json.dumps(data['bonus_ratio']), json.dumps(data['rights_ratio']),
            data['rights_price'], data['currency'], data['description'],
            data['source'], data['verified'], data['metadata']
        ))
        
        self.conn.commit()
        return cursor.lastrowid
    
    def get_corporate_actions(self, symbol: str = None,
                            start_date: datetime = None,
                            end_date: datetime = None,
                            action_types: List[CorporateActionType] = None) -> List[CorporateAction]:
        """Retrieve corporate actions with filters"""
        
        query = "SELECT * FROM corporate_actions WHERE 1=1"
        params = []
        
        if symbol:
            query += " AND symbol = ?"
            params.append(symbol)
        
        if start_date:
            query += " AND ex_date >= ?"
            params.append(start_date.isoformat())
        
        if end_date:
            query += " AND ex_date <= ?"
            params.append(end_date.isoformat())
        
        if action_types:
            placeholders = ','.join(['?' for _ in action_types])
            query += f" AND action_type IN ({placeholders})"
            params.extend([at.value for at in action_types])
        
        query += " ORDER BY ex_date DESC"
        
        cursor = self.conn.execute(query, params)
        rows = cursor.fetchall()
        
        actions = []
        for row in rows:
            # Convert row to dict and parse JSON fields
            data = dict(row)
            if data['split_ratio']:
                data['split_ratio'] = json.loads(data['split_ratio'])
            if data['bonus_ratio']:
                data['bonus_ratio'] = json.loads(data['bonus_ratio'])
            if data['rights_ratio']:
                data['rights_ratio'] = json.loads(data['rights_ratio'])
            
            actions.append(CorporateAction.from_dict(data))
        
        return actions
    
    def apply_price_adjustments(self, price_data: pd.DataFrame,
                              symbol: str) -> pd.DataFrame:
        """
        Apply corporate action adjustments to price data
        
        Args:
            price_data: DataFrame with OHLCV data
            symbol: Stock symbol
            
        Returns:
            Adjusted price DataFrame
        """
        if price_data.empty:
            return price_data
        
        # Get all corporate actions for this symbol
        start_date = price_data.index.min().to_pydatetime()
        end_date = price_data.index.max().to_pydatetime()
        
        actions = self.get_corporate_actions(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date
        )
        
        if not actions:
            return price_data
        
        # Sort actions by ex_date (oldest first for forward adjustment)
        actions.sort(key=lambda x: x.ex_date)
        
        adjusted_data = price_data.copy()
        
        for action in actions:
            adjusted_data = self._apply_single_adjustment(
                adjusted_data, action
            )
        
        return adjusted_data
    
    def _apply_single_adjustment(self, data: pd.DataFrame,
                               action: CorporateAction) -> pd.DataFrame:
        """Apply single corporate action adjustment"""
        
        ex_date = pd.Timestamp(action.ex_date)
        
        # Only adjust data before ex-date
        mask = data.index < ex_date
        
        if action.action_type == CorporateActionType.DIVIDEND:
            # Dividend adjustment: P_adj = P * (1 - dividend/P_close)
            if action.dividend_amount and mask.any():
                # Get closing price on day before ex-date
                pre_ex_data = data[data.index < ex_date]
                if not pre_ex_data.empty:
                    close_price = pre_ex_data['Close'].iloc[-1]
                    adjustment_factor = 1 - (action.dividend_amount / close_price)
                    
                    # Adjust OHLC prices
                    for col in ['Open', 'High', 'Low', 'Close']:
                        if col in data.columns:
                            data.loc[mask, col] *= adjustment_factor
        
        elif action.action_type == CorporateActionType.STOCK_SPLIT:
            # Stock split adjustment: P_adj = P * (old_shares / new_shares)
            if action.split_ratio and mask.any():
                new_shares, old_shares = action.split_ratio
                adjustment_factor = old_shares / new_shares
                
                # Adjust OHLC prices
                for col in ['Open', 'High', 'Low', 'Close']:
                    if col in data.columns:
                        data.loc[mask, col] *= adjustment_factor
                
                # Adjust volume (inverse adjustment)
                if 'Volume' in data.columns:
                    data.loc[mask, 'Volume'] *= (new_shares / old_shares)
        
        elif action.action_type == CorporateActionType.BONUS_ISSUE:
            # Bonus issue adjustment: similar to stock split
            if action.bonus_ratio and mask.any():
                bonus_shares, existing_shares = action.bonus_ratio
                total_shares = existing_shares + bonus_shares
                adjustment_factor = existing_shares / total_shares
                
                # Adjust OHLC prices
                for col in ['Open', 'High', 'Low', 'Close']:
                    if col in data.columns:
                        data.loc[mask, col] *= adjustment_factor
                
                # Adjust volume
                if 'Volume' in data.columns:
                    data.loc[mask, 'Volume'] *= (total_shares / existing_shares)
        
        elif action.action_type == CorporateActionType.RIGHTS_ISSUE:
            # Rights issue adjustment
            if action.rights_ratio and action.rights_price and mask.any():
                rights_shares, existing_shares = action.rights_ratio
                
                # Get closing price on day before ex-date
                pre_ex_data = data[data.index < ex_date]
                if not pre_ex_data.empty:
                    close_price = pre_ex_data['Close'].iloc[-1]
                    
                    # Calculate theoretical ex-rights price
                    total_shares = existing_shares + rights_shares
                    total_value = (existing_shares * close_price + 
                                 rights_shares * action.rights_price)
                    theoretical_price = total_value / total_shares
                    
                    adjustment_factor = theoretical_price / close_price
                    
                    # Adjust OHLC prices
                    for col in ['Open', 'High', 'Low', 'Close']:
                        if col in data.columns:
                            data.loc[mask, col] *= adjustment_factor
        
        return data
    
    def get_adjustment_factors(self, symbol: str, start_date: datetime,
                             end_date: datetime) -> pd.Series:
        """
        Get cumulative adjustment factors for a symbol over time period
        """
        actions = self.get_corporate_actions(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date
        )
        
        # Create date range
        date_range = pd.date_range(start=start_date, end=end_date, freq='D')
        adjustment_factors = pd.Series(1.0, index=date_range)
        
        for action in actions:
            ex_date = pd.Timestamp(action.ex_date)
            
            if ex_date in adjustment_factors.index:
                factor = self._calculate_adjustment_factor(action)
                
                # Apply factor to all dates before ex-date
                mask = adjustment_factors.index < ex_date
                adjustment_factors.loc[mask] *= factor
        
        return adjustment_factors
    
    def _calculate_adjustment_factor(self, action: CorporateAction) -> float:
        """Calculate adjustment factor for a corporate action"""
        
        if action.action_type == CorporateActionType.STOCK_SPLIT:
            if action.split_ratio:
                new_shares, old_shares = action.split_ratio
                return old_shares / new_shares
        
        elif action.action_type == CorporateActionType.BONUS_ISSUE:
            if action.bonus_ratio:
                bonus_shares, existing_shares = action.bonus_ratio
                return existing_shares / (existing_shares + bonus_shares)
        
        # For dividends and rights issues, factor depends on price
        # Return 1.0 as default (no adjustment without price context)
        return 1.0
    
    def update_from_external_source(self, source_name: str,
                                  fetch_function: callable):
        """Update database from external data source"""
        try:
            new_actions = fetch_function()
            
            added_count = 0
            for action in new_actions:
                # Check if action already exists
                existing = self.get_corporate_actions(
                    symbol=action.symbol,
                    start_date=action.ex_date,
                    end_date=action.ex_date,
                    action_types=[action.action_type]
                )
                
                if not existing:
                    action.source = source_name
                    self.add_corporate_action(action)
                    added_count += 1
            
            logger.info(f"Added {added_count} new corporate actions from {source_name}")
            
        except Exception as e:
            logger.error(f"Failed to update from {source_name}: {e}")
    
    def validate_data_integrity(self) -> Dict[str, Any]:
        """Validate database integrity and return report"""
        
        # Check for duplicates
        duplicate_query = '''
            SELECT symbol, action_type, ex_date, COUNT(*) as count
            FROM corporate_actions
            GROUP BY symbol, action_type, ex_date
            HAVING COUNT(*) > 1
        '''
        
        cursor = self.conn.execute(duplicate_query)
        duplicates = cursor.fetchall()
        
        # Check for missing required fields
        missing_fields_query = '''
            SELECT COUNT(*) as count
            FROM corporate_actions
            WHERE symbol IS NULL OR action_type IS NULL OR ex_date IS NULL
        '''
        
        cursor = self.conn.execute(missing_fields_query)
        missing_fields = cursor.fetchone()['count']
        
        # Check for future ex-dates
        future_dates_query = '''
            SELECT COUNT(*) as count
            FROM corporate_actions
            WHERE ex_date > date('now')
        '''
        
        cursor = self.conn.execute(future_dates_query)
        future_dates = cursor.fetchone()['count']
        
        return {
            'total_records': self._get_total_records(),
            'duplicates': len(duplicates),
            'missing_required_fields': missing_fields,
            'future_ex_dates': future_dates,
            'duplicate_details': [dict(row) for row in duplicates]
        }
    
    def _get_total_records(self) -> int:
        """Get total number of records"""
        cursor = self.conn.execute('SELECT COUNT(*) as count FROM corporate_actions')
        return cursor.fetchone()['count']
    
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()