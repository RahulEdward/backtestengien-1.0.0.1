"""
Corporate action handling for stock splits, bonuses, dividends, and mergers.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from enum import Enum
from decimal import Decimal, ROUND_HALF_UP
import logging

logger = logging.getLogger(__name__)


class CorporateActionType(Enum):
    """Types of corporate actions."""
    STOCK_SPLIT = "stock_split"
    BONUS_ISSUE = "bonus_issue"
    DIVIDEND = "dividend"
    RIGHTS_ISSUE = "rights_issue"
    MERGER = "merger"
    SPIN_OFF = "spin_off"
    BUYBACK = "buyback"
    DELISTING = "delisting"


class CorporateActionStatus(Enum):
    """Status of corporate action."""
    ANNOUNCED = "announced"
    RECORD_DATE_SET = "record_date_set"
    EX_DATE = "ex_date"
    EXECUTED = "executed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class CorporateActionEvent:
    """Base class for corporate action events."""
    action_id: str
    symbol: str
    action_type: CorporateActionType
    announcement_date: date
    record_date: date
    ex_date: date
    execution_date: date
    status: CorporateActionStatus = CorporateActionStatus.ANNOUNCED
    description: str = ""
    
    def is_effective(self, current_date: date) -> bool:
        """Check if corporate action is effective on given date."""
        return current_date >= self.ex_date and self.status == CorporateActionStatus.EXECUTED


@dataclass
class StockSplit(CorporateActionEvent):
    """Stock split corporate action."""
    split_ratio_from: int  # e.g., 1 in 1:2 split
    split_ratio_to: int    # e.g., 2 in 1:2 split
    
    def __post_init__(self):
        if self.split_ratio_from <= 0 or self.split_ratio_to <= 0:
            raise ValueError("Split ratios must be positive")
        
        self.split_factor = self.split_ratio_to / self.split_ratio_from
        
        if not self.description:
            self.description = f"Stock split {self.split_ratio_from}:{self.split_ratio_to}"
    
    def adjust_price(self, price: float) -> float:
        """Adjust price for stock split."""
        return price / self.split_factor
    
    def adjust_quantity(self, quantity: int) -> int:
        """Adjust quantity for stock split."""
        return int(quantity * self.split_factor)


@dataclass
class BonusIssue(CorporateActionEvent):
    """Bonus issue corporate action."""
    bonus_ratio_from: int  # e.g., 1 in 1:1 bonus
    bonus_ratio_to: int    # e.g., 1 in 1:1 bonus
    
    def __post_init__(self):
        if self.bonus_ratio_from <= 0 or self.bonus_ratio_to <= 0:
            raise ValueError("Bonus ratios must be positive")
        
        self.bonus_factor = self.bonus_ratio_to / self.bonus_ratio_from
        
        if not self.description:
            self.description = f"Bonus issue {self.bonus_ratio_from}:{self.bonus_ratio_to}"
    
    def adjust_price(self, price: float) -> float:
        """Adjust price for bonus issue."""
        return price / (1 + self.bonus_factor)
    
    def adjust_quantity(self, quantity: int) -> int:
        """Adjust quantity for bonus issue."""
        return int(quantity * (1 + self.bonus_factor))
    
    def calculate_bonus_shares(self, holding_quantity: int) -> int:
        """Calculate bonus shares to be received."""
        return int((holding_quantity * self.bonus_factor))


@dataclass
class Dividend(CorporateActionEvent):
    """Dividend corporate action."""
    dividend_per_share: float
    dividend_type: str = "cash"  # cash, stock, special
    tax_rate: float = 0.0  # Dividend distribution tax
    
    def __post_init__(self):
        if self.dividend_per_share < 0:
            raise ValueError("Dividend per share cannot be negative")
        
        if not self.description:
            self.description = f"{self.dividend_type.title()} dividend ₹{self.dividend_per_share:.2f} per share"
    
    def calculate_dividend_amount(self, quantity: int) -> float:
        """Calculate total dividend amount."""
        gross_dividend = quantity * self.dividend_per_share
        tax_amount = gross_dividend * self.tax_rate
        net_dividend = gross_dividend - tax_amount
        
        return net_dividend
    
    def adjust_price_ex_dividend(self, price: float) -> float:
        """Adjust price on ex-dividend date."""
        return price - self.dividend_per_share


@dataclass
class RightsIssue(CorporateActionEvent):
    """Rights issue corporate action."""
    rights_ratio_from: int  # e.g., 1 in 1:3 rights
    rights_ratio_to: int    # e.g., 3 in 1:3 rights
    rights_price: float     # Price at which rights can be exercised
    
    def __post_init__(self):
        if self.rights_ratio_from <= 0 or self.rights_ratio_to <= 0:
            raise ValueError("Rights ratios must be positive")
        if self.rights_price < 0:
            raise ValueError("Rights price cannot be negative")
        
        self.rights_factor = self.rights_ratio_to / self.rights_ratio_from
        
        if not self.description:
            self.description = f"Rights issue {self.rights_ratio_from}:{self.rights_ratio_to} @ ₹{self.rights_price:.2f}"
    
    def calculate_rights_entitlement(self, holding_quantity: int) -> int:
        """Calculate rights shares entitled."""
        return int(holding_quantity * self.rights_factor)
    
    def calculate_theoretical_ex_rights_price(self, current_price: float) -> float:
        """Calculate theoretical ex-rights price."""
        # TERP = (n × P + m × S) / (n + m)
        # where n = existing shares, P = current price, m = rights shares, S = rights price
        n = self.rights_ratio_from
        m = self.rights_ratio_to
        P = current_price
        S = self.rights_price
        
        terp = (n * P + m * S) / (n + m)
        return terp


@dataclass
class Merger(CorporateActionEvent):
    """Merger corporate action."""
    acquiring_company: str
    exchange_ratio: float  # Shares of acquiring company per share of target
    cash_component: float = 0.0  # Cash per share if any
    merger_type: str = "stock"  # stock, cash, mixed
    
    def __post_init__(self):
        if self.exchange_ratio < 0:
            raise ValueError("Exchange ratio cannot be negative")
        if self.cash_component < 0:
            raise ValueError("Cash component cannot be negative")
        
        if not self.description:
            self.description = f"Merger with {self.acquiring_company} - {self.exchange_ratio:.4f}:1 ratio"
    
    def calculate_merger_consideration(self, quantity: int, 
                                    acquiring_company_price: float) -> Dict[str, float]:
        """Calculate merger consideration."""
        
        stock_value = quantity * self.exchange_ratio * acquiring_company_price
        cash_value = quantity * self.cash_component
        total_value = stock_value + cash_value
        
        return {
            'stock_value': stock_value,
            'cash_value': cash_value,
            'total_value': total_value,
            'new_shares': quantity * self.exchange_ratio
        }


class CorporateActionManager:
    """Manages corporate actions and their impact on portfolios."""
    
    def __init__(self):
        self.corporate_actions: Dict[str, List[CorporateActionEvent]] = {}
        self.processed_actions: List[str] = []
        self.portfolio_adjustments: List[Dict] = []
        
    def add_corporate_action(self, action: CorporateActionEvent):
        """Add a corporate action."""
        symbol = action.symbol
        
        if symbol not in self.corporate_actions:
            self.corporate_actions[symbol] = []
        
        self.corporate_actions[symbol].append(action)
        
        # Sort by ex-date
        self.corporate_actions[symbol].sort(key=lambda x: x.ex_date)
        
        logger.info(f"Added corporate action: {action.description} for {symbol}")
    
    def get_pending_actions(self, symbol: str = None, 
                          current_date: date = None) -> List[CorporateActionEvent]:
        """Get pending corporate actions."""
        
        if current_date is None:
            current_date = date.today()
        
        pending_actions = []
        
        symbols_to_check = [symbol] if symbol else self.corporate_actions.keys()
        
        for sym in symbols_to_check:
            if sym in self.corporate_actions:
                for action in self.corporate_actions[sym]:
                    if (action.ex_date >= current_date and 
                        action.status not in [CorporateActionStatus.EXECUTED, 
                                            CorporateActionStatus.COMPLETED,
                                            CorporateActionStatus.CANCELLED]):
                        pending_actions.append(action)
        
        return pending_actions
    
    def get_effective_actions(self, symbol: str, current_date: date) -> List[CorporateActionEvent]:
        """Get corporate actions effective on given date."""
        
        if symbol not in self.corporate_actions:
            return []
        
        effective_actions = []
        for action in self.corporate_actions[symbol]:
            if action.is_effective(current_date):
                effective_actions.append(action)
        
        return effective_actions
    
    def process_corporate_action(self, action: CorporateActionEvent,
                               portfolio_positions: Dict[str, Dict]) -> Dict[str, Dict]:
        """Process corporate action and adjust portfolio positions."""
        
        if action.action_id in self.processed_actions:
            logger.warning(f"Corporate action {action.action_id} already processed")
            return portfolio_positions
        
        symbol = action.symbol
        
        if symbol not in portfolio_positions:
            logger.info(f"No position in {symbol} for corporate action {action.action_id}")
            return portfolio_positions
        
        position = portfolio_positions[symbol]
        original_quantity = position.get('quantity', 0)
        original_avg_price = position.get('avg_price', 0)
        
        if original_quantity == 0:
            return portfolio_positions
        
        # Process based on action type
        if isinstance(action, StockSplit):
            new_quantity = action.adjust_quantity(original_quantity)
            new_avg_price = action.adjust_price(original_avg_price)
            
            adjustment = {
                'action_id': action.action_id,
                'symbol': symbol,
                'action_type': 'stock_split',
                'original_quantity': original_quantity,
                'new_quantity': new_quantity,
                'original_avg_price': original_avg_price,
                'new_avg_price': new_avg_price,
                'split_factor': action.split_factor
            }
            
        elif isinstance(action, BonusIssue):
            bonus_shares = action.calculate_bonus_shares(original_quantity)
            new_quantity = original_quantity + bonus_shares
            new_avg_price = action.adjust_price(original_avg_price)
            
            adjustment = {
                'action_id': action.action_id,
                'symbol': symbol,
                'action_type': 'bonus_issue',
                'original_quantity': original_quantity,
                'new_quantity': new_quantity,
                'bonus_shares': bonus_shares,
                'original_avg_price': original_avg_price,
                'new_avg_price': new_avg_price
            }
            
        elif isinstance(action, Dividend):
            dividend_amount = action.calculate_dividend_amount(original_quantity)
            
            adjustment = {
                'action_id': action.action_id,
                'symbol': symbol,
                'action_type': 'dividend',
                'quantity': original_quantity,
                'dividend_per_share': action.dividend_per_share,
                'total_dividend': dividend_amount,
                'tax_rate': action.tax_rate
            }
            
            # For dividend, quantity and avg_price don't change
            new_quantity = original_quantity
            new_avg_price = original_avg_price
            
        elif isinstance(action, RightsIssue):
            rights_entitlement = action.calculate_rights_entitlement(original_quantity)
            
            adjustment = {
                'action_id': action.action_id,
                'symbol': symbol,
                'action_type': 'rights_issue',
                'original_quantity': original_quantity,
                'rights_entitlement': rights_entitlement,
                'rights_price': action.rights_price,
                'rights_ratio': f"{action.rights_ratio_from}:{action.rights_ratio_to}"
            }
            
            # Rights issue doesn't automatically change position
            new_quantity = original_quantity
            new_avg_price = original_avg_price
            
        elif isinstance(action, Merger):
            # For merger, position gets converted
            acquiring_price = 1000.0  # Would get from market data
            consideration = action.calculate_merger_consideration(
                original_quantity, acquiring_price
            )
            
            adjustment = {
                'action_id': action.action_id,
                'symbol': symbol,
                'action_type': 'merger',
                'original_quantity': original_quantity,
                'acquiring_company': action.acquiring_company,
                'exchange_ratio': action.exchange_ratio,
                'new_shares': consideration['new_shares'],
                'cash_component': consideration['cash_value'],
                'total_value': consideration['total_value']
            }
            
            # Remove original position and add new position
            new_quantity = 0  # Original position closed
            new_avg_price = 0
            
            # Would add new position in acquiring company
            
        else:
            logger.warning(f"Unsupported corporate action type: {type(action)}")
            return portfolio_positions
        
        # Update position
        portfolio_positions[symbol]['quantity'] = new_quantity
        portfolio_positions[symbol]['avg_price'] = new_avg_price
        
        # Record adjustment
        self.portfolio_adjustments.append(adjustment)
        self.processed_actions.append(action.action_id)
        
        # Update action status
        action.status = CorporateActionStatus.EXECUTED
        
        logger.info(f"Processed corporate action {action.action_id}: {adjustment}")
        
        return portfolio_positions
    
    def adjust_historical_prices(self, symbol: str, price_data: pd.DataFrame,
                               end_date: date = None) -> pd.DataFrame:
        """Adjust historical prices for corporate actions."""
        
        if symbol not in self.corporate_actions:
            return price_data
        
        if end_date is None:
            end_date = date.today()
        
        # Make a copy of price data
        adjusted_data = price_data.copy()
        
        # Get all corporate actions for the symbol
        actions = self.corporate_actions[symbol]
        
        # Sort actions by ex-date in reverse order (latest first)
        actions = sorted(actions, key=lambda x: x.ex_date, reverse=True)
        
        for action in actions:
            if action.ex_date > end_date:
                continue
            
            # Find data before ex-date
            if hasattr(adjusted_data.index, 'date'):
                mask = adjusted_data.index.date < action.ex_date
            else:
                mask = pd.to_datetime(adjusted_data.index).date < action.ex_date
            
            if isinstance(action, (StockSplit, BonusIssue)):
                # Adjust OHLC prices
                price_columns = ['open', 'high', 'low', 'close']
                for col in price_columns:
                    if col in adjusted_data.columns:
                        adjusted_data.loc[mask, col] = adjusted_data.loc[mask, col].apply(
                            action.adjust_price
                        )
                
                # Adjust volume
                if 'volume' in adjusted_data.columns:
                    if isinstance(action, StockSplit):
                        adjusted_data.loc[mask, 'volume'] = adjusted_data.loc[mask, 'volume'] * action.split_factor
                    elif isinstance(action, BonusIssue):
                        adjusted_data.loc[mask, 'volume'] = adjusted_data.loc[mask, 'volume'] * (1 + action.bonus_factor)
            
            elif isinstance(action, Dividend):
                # Adjust prices for dividend
                price_columns = ['open', 'high', 'low', 'close']
                for col in price_columns:
                    if col in adjusted_data.columns:
                        adjusted_data.loc[mask, col] = adjusted_data.loc[mask, col] - action.dividend_per_share
        
        return adjusted_data
    
    def get_corporate_action_calendar(self, start_date: date, end_date: date,
                                    symbol: str = None) -> pd.DataFrame:
        """Get corporate action calendar."""
        
        calendar_data = []
        
        symbols_to_check = [symbol] if symbol else self.corporate_actions.keys()
        
        for sym in symbols_to_check:
            if sym in self.corporate_actions:
                for action in self.corporate_actions[sym]:
                    if start_date <= action.ex_date <= end_date:
                        calendar_data.append({
                            'symbol': sym,
                            'action_type': action.action_type.value,
                            'description': action.description,
                            'announcement_date': action.announcement_date,
                            'record_date': action.record_date,
                            'ex_date': action.ex_date,
                            'execution_date': action.execution_date,
                            'status': action.status.value
                        })
        
        if calendar_data:
            df = pd.DataFrame(calendar_data)
            df = df.sort_values(['ex_date', 'symbol'])
            return df
        else:
            return pd.DataFrame()
    
    def get_adjustment_history(self, symbol: str = None) -> pd.DataFrame:
        """Get portfolio adjustment history."""
        
        if not self.portfolio_adjustments:
            return pd.DataFrame()
        
        adjustments = self.portfolio_adjustments
        
        if symbol:
            adjustments = [adj for adj in adjustments if adj['symbol'] == symbol]
        
        return pd.DataFrame(adjustments)


# Example usage and testing
if __name__ == "__main__":
    # Create corporate action manager
    ca_manager = CorporateActionManager()
    
    print("=== Corporate Actions Testing ===")
    
    # Create sample corporate actions
    
    # 1. Stock Split
    stock_split = StockSplit(
        action_id="RELIANCE_SPLIT_2024",
        symbol="RELIANCE",
        action_type=CorporateActionType.STOCK_SPLIT,
        announcement_date=date(2024, 1, 15),
        record_date=date(2024, 2, 1),
        ex_date=date(2024, 2, 5),
        execution_date=date(2024, 2, 5),
        split_ratio_from=1,
        split_ratio_to=2,
        description="Stock split 1:2"
    )
    
    # 2. Bonus Issue
    bonus_issue = BonusIssue(
        action_id="TCS_BONUS_2024",
        symbol="TCS",
        action_type=CorporateActionType.BONUS_ISSUE,
        announcement_date=date(2024, 3, 1),
        record_date=date(2024, 3, 15),
        ex_date=date(2024, 3, 20),
        execution_date=date(2024, 3, 20),
        bonus_ratio_from=1,
        bonus_ratio_to=1,
        description="Bonus issue 1:1"
    )
    
    # 3. Dividend
    dividend = Dividend(
        action_id="INFY_DIV_2024",
        symbol="INFY",
        action_type=CorporateActionType.DIVIDEND,
        announcement_date=date(2024, 4, 1),
        record_date=date(2024, 4, 15),
        ex_date=date(2024, 4, 20),
        execution_date=date(2024, 4, 25),
        dividend_per_share=25.0,
        dividend_type="cash",
        tax_rate=0.1
    )
    
    # Add corporate actions
    ca_manager.add_corporate_action(stock_split)
    ca_manager.add_corporate_action(bonus_issue)
    ca_manager.add_corporate_action(dividend)
    
    # Test portfolio adjustment
    print(f"\n=== Portfolio Adjustment Testing ===")
    
    # Sample portfolio
    portfolio = {
        "RELIANCE": {"quantity": 100, "avg_price": 2500.0},
        "TCS": {"quantity": 50, "avg_price": 3500.0},
        "INFY": {"quantity": 200, "avg_price": 1800.0}
    }
    
    print("Original Portfolio:")
    for symbol, position in portfolio.items():
        print(f"  {symbol}: {position['quantity']} shares @ ₹{position['avg_price']:.2f}")
    
    # Process stock split
    stock_split.status = CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(stock_split, portfolio)
    
    print(f"\nAfter Stock Split (1:2):")
    reliance_pos = portfolio["RELIANCE"]
    print(f"  RELIANCE: {reliance_pos['quantity']} shares @ ₹{reliance_pos['avg_price']:.2f}")
    
    # Process bonus issue
    bonus_issue.status = CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(bonus_issue, portfolio)
    
    print(f"\nAfter Bonus Issue (1:1):")
    tcs_pos = portfolio["TCS"]
    print(f"  TCS: {tcs_pos['quantity']} shares @ ₹{tcs_pos['avg_price']:.2f}")
    
    # Process dividend
    dividend.status = CorporateActionStatus.EXECUTED
    portfolio = ca_manager.process_corporate_action(dividend, portfolio)
    
    print(f"\nAfter Dividend (₹25 per share):")
    infy_pos = portfolio["INFY"]
    print(f"  INFY: {infy_pos['quantity']} shares @ ₹{infy_pos['avg_price']:.2f}")
    
    # Get adjustment history
    print(f"\n=== Adjustment History ===")
    adjustment_history = ca_manager.get_adjustment_history()
    if not adjustment_history.empty:
        print(adjustment_history[['symbol', 'action_type', 'original_quantity', 'new_quantity']].to_string())
    
    # Test corporate action calendar
    print(f"\n=== Corporate Action Calendar ===")
    calendar = ca_manager.get_corporate_action_calendar(
        start_date=date(2024, 1, 1),
        end_date=date(2024, 12, 31)
    )
    
    if not calendar.empty:
        print(calendar[['symbol', 'action_type', 'ex_date', 'description']].to_string())
    
    # Test historical price adjustment
    print(f"\n=== Historical Price Adjustment ===")
    
    # Create sample price data
    dates = pd.date_range('2024-01-01', '2024-03-01', freq='D')
    sample_prices = pd.DataFrame({
        'open': 2500 + np.random.normal(0, 10, len(dates)),
        'high': 2500 + np.random.normal(5, 10, len(dates)),
        'low': 2500 + np.random.normal(-5, 10, len(dates)),
        'close': 2500 + np.random.normal(0, 10, len(dates)),
        'volume': np.random.randint(10000, 100000, len(dates))
    }, index=dates)
    
    # Adjust for corporate actions
    adjusted_prices = ca_manager.adjust_historical_prices("RELIANCE", sample_prices, date(2024, 3, 1))
    
    print(f"Original price on 2024-01-31: ₹{sample_prices.loc['2024-01-31', 'close']:.2f}")
    print(f"Adjusted price on 2024-01-31: ₹{adjusted_prices.loc['2024-01-31', 'close']:.2f}")
    print(f"Price on 2024-02-28: ₹{adjusted_prices.loc['2024-02-28', 'close']:.2f}")
    
    # Test specific corporate action calculations
    print(f"\n=== Corporate Action Calculations ===")
    
    # Rights issue example
    rights_issue = RightsIssue(
        action_id="HDFC_RIGHTS_2024",
        symbol="HDFC",
        action_type=CorporateActionType.RIGHTS_ISSUE,
        announcement_date=date(2024, 5, 1),
        record_date=date(2024, 5, 15),
        ex_date=date(2024, 5, 20),
        execution_date=date(2024, 5, 25),
        rights_ratio_from=1,
        rights_ratio_to=3,
        rights_price=1500.0
    )
    
    holding = 100  # shares
    rights_entitlement = rights_issue.calculate_rights_entitlement(holding)
    terp = rights_issue.calculate_theoretical_ex_rights_price(2000.0)
    
    print(f"Rights Issue Example:")
    print(f"  Holding: {holding} shares")
    print(f"  Rights entitlement: {rights_entitlement} shares")
    print(f"  Rights price: ₹{rights_issue.rights_price:.2f}")
    print(f"  Current price: ₹2000.00")
    print(f"  Theoretical ex-rights price: ₹{terp:.2f}")
    
    # Merger example
    merger = Merger(
        action_id="MERGER_2024",
        symbol="TARGET_CO",
        action_type=CorporateActionType.MERGER,
        announcement_date=date(2024, 6, 1),
        record_date=date(2024, 6, 15),
        ex_date=date(2024, 6, 20),
        execution_date=date(2024, 6, 25),
        acquiring_company="ACQUIRING_CO",
        exchange_ratio=0.75,
        cash_component=100.0,
        merger_type="mixed"
    )
    
    merger_consideration = merger.calculate_merger_consideration(100, 1500.0)
    print(f"\nMerger Example:")
    print(f"  Original holding: 100 shares")
    print(f"  Exchange ratio: {merger.exchange_ratio}:1")
    print(f"  Cash component: ₹{merger.cash_component:.2f} per share")
    print(f"  New shares: {merger_consideration['new_shares']:.2f}")
    print(f"  Cash received: ₹{merger_consideration['cash_value']:.2f}")
    print(f"  Total value: ₹{merger_consideration['total_value']:.2f}")