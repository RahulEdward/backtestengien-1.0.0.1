"""
Futures trading module with contract rollovers, expiry handling, and margin calculations.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class DeliveryType(Enum):
    """Types of delivery for futures contracts."""
    CASH_SETTLED = "cash_settled"
    PHYSICAL_DELIVERY = "physical_delivery"


@dataclass
class FuturesContract:
    """Represents a futures contract."""
    symbol: str
    underlying: str
    expiry: date
    lot_size: int
    tick_size: float
    contract_multiplier: int = 1
    delivery_type: DeliveryType = DeliveryType.CASH_SETTLED
    margin_percentage: float = 0.10  # 10% default margin
    
    def __post_init__(self):
        self.contract_value = lambda price: price * self.lot_size * self.contract_multiplier
    
    def days_to_expiry(self, current_date: date = None) -> int:
        """Calculate days to expiry."""
        if current_date is None:
            current_date = date.today()
        return (self.expiry - current_date).days
    
    def is_expired(self, current_date: date = None) -> bool:
        """Check if contract is expired."""
        return self.days_to_expiry(current_date) <= 0


@dataclass
class FuturesPosition:
    """Represents a futures position."""
    contract: FuturesContract
    quantity: int  # Positive for long, negative for short
    entry_price: float
    entry_date: date
    current_price: float = 0.0
    margin_blocked: float = 0.0
    
    def __post_init__(self):
        self.update_margin()
    
    def update_price(self, new_price: float):
        """Update current price and recalculate margin."""
        self.current_price = new_price
        self.update_margin()
    
    def update_margin(self):
        """Update margin requirement."""
        contract_value = abs(self.quantity) * self.current_price * self.contract.lot_size
        self.margin_blocked = contract_value * self.contract.margin_percentage
    
    def unrealized_pnl(self) -> float:
        """Calculate unrealized P&L."""
        price_diff = self.current_price - self.entry_price
        return self.quantity * price_diff * self.contract.lot_size
    
    def is_long(self) -> bool:
        """Check if position is long."""
        return self.quantity > 0
    
    def is_short(self) -> bool:
        """Check if position is short."""
        return self.quantity < 0


class FuturesContractManager:
    """Manages futures contracts and their lifecycle."""
    
    def __init__(self):
        self.contracts: Dict[str, FuturesContract] = {}
        self.contract_series: Dict[str, List[FuturesContract]] = {}
        self.rollover_rules: Dict[str, Dict] = {}
        
    def add_contract(self, contract: FuturesContract):
        """Add a futures contract."""
        self.contracts[contract.symbol] = contract
        
        # Group by underlying
        if contract.underlying not in self.contract_series:
            self.contract_series[contract.underlying] = []
        self.contract_series[contract.underlying].append(contract)
        
        # Sort by expiry
        self.contract_series[contract.underlying].sort(key=lambda x: x.expiry)
    
    def get_active_contract(self, underlying: str, current_date: date = None) -> Optional[FuturesContract]:
        """Get the currently active (front month) contract."""
        if current_date is None:
            current_date = date.today()
        
        if underlying not in self.contract_series:
            return None
        
        for contract in self.contract_series[underlying]:
            if not contract.is_expired(current_date):
                return contract
        
        return None
    
    def get_next_contract(self, current_contract: FuturesContract, 
                         current_date: date = None) -> Optional[FuturesContract]:
        """Get the next contract in the series for rollover."""
        if current_date is None:
            current_date = date.today()
        
        underlying = current_contract.underlying
        if underlying not in self.contract_series:
            return None
        
        contracts = self.contract_series[underlying]
        current_index = None
        
        for i, contract in enumerate(contracts):
            if contract.symbol == current_contract.symbol:
                current_index = i
                break
        
        if current_index is None or current_index >= len(contracts) - 1:
            return None
        
        return contracts[current_index + 1]
    
    def should_rollover(self, contract: FuturesContract, 
                       current_date: date = None) -> bool:
        """Check if contract should be rolled over."""
        if current_date is None:
            current_date = date.today()
        
        underlying = contract.underlying
        rollover_rule = self.rollover_rules.get(underlying, {})
        
        # Default rollover: 5 days before expiry
        rollover_days = rollover_rule.get('rollover_days', 5)
        
        return contract.days_to_expiry(current_date) <= rollover_days
    
    def set_rollover_rule(self, underlying: str, rollover_days: int = 5,
                         rollover_volume_threshold: float = 0.5):
        """Set rollover rules for an underlying."""
        self.rollover_rules[underlying] = {
            'rollover_days': rollover_days,
            'volume_threshold': rollover_volume_threshold
        }


class FuturesMarginCalculator:
    """Calculate margins as per NSE/BSE rules."""
    
    # NSE margin parameters
    NSE_MARGIN_RATES = {
        'NIFTY': {'initial': 0.10, 'maintenance': 0.08, 'extreme_loss': 0.05},
        'BANKNIFTY': {'initial': 0.12, 'maintenance': 0.10, 'extreme_loss': 0.06},
        'FINNIFTY': {'initial': 0.11, 'maintenance': 0.09, 'extreme_loss': 0.055},
        'MIDCPNIFTY': {'initial': 0.13, 'maintenance': 0.11, 'extreme_loss': 0.065},
        'SENSEX': {'initial': 0.10, 'maintenance': 0.08, 'extreme_loss': 0.05},
        'BANKEX': {'initial': 0.12, 'maintenance': 0.10, 'extreme_loss': 0.06},
        'DEFAULT': {'initial': 0.15, 'maintenance': 0.12, 'extreme_loss': 0.075}
    }
    
    @classmethod
    def calculate_span_margin(cls, contract: FuturesContract, price: float,
                            quantity: int, volatility: float = 0.2) -> Dict[str, float]:
        """Calculate SPAN margin as per NSE methodology."""
        underlying = contract.underlying.upper()
        margin_rates = cls.NSE_MARGIN_RATES.get(underlying, cls.NSE_MARGIN_RATES['DEFAULT'])
        
        contract_value = abs(quantity) * price * contract.lot_size
        
        # SPAN margin calculation
        price_scan_range = price * 0.035  # 3.5% price scan range
        volatility_scan_range = price * volatility * 0.35  # Volatility scan range
        
        # Worst case loss scenarios
        scenarios = [
            price + price_scan_range,  # Price up
            price - price_scan_range,  # Price down
            price + volatility_scan_range,  # Volatility up
            price - volatility_scan_range,  # Volatility down
            price,  # No change
        ]
        
        worst_loss = 0
        for scenario_price in scenarios:
            pnl = quantity * (scenario_price - price) * contract.lot_size
            worst_loss = min(worst_loss, pnl)
        
        span_margin = abs(worst_loss)
        
        # Exposure margin (additional margin)
        exposure_margin = contract_value * margin_rates['extreme_loss']
        
        # Total initial margin
        initial_margin = span_margin + exposure_margin
        
        # Maintenance margin
        maintenance_margin = contract_value * margin_rates['maintenance']
        
        return {
            'span_margin': span_margin,
            'exposure_margin': exposure_margin,
            'initial_margin': initial_margin,
            'maintenance_margin': maintenance_margin,
            'contract_value': contract_value
        }
    
    @classmethod
    def calculate_portfolio_margin(cls, positions: List[FuturesPosition]) -> Dict[str, float]:
        """Calculate portfolio-level margin with netting benefits."""
        total_span = 0
        total_exposure = 0
        total_contract_value = 0
        
        # Group positions by underlying for netting
        underlying_positions = {}
        for position in positions:
            underlying = position.contract.underlying
            if underlying not in underlying_positions:
                underlying_positions[underlying] = []
            underlying_positions[underlying].append(position)
        
        for underlying, positions_list in underlying_positions.items():
            # Calculate net position
            net_quantity = sum(pos.quantity for pos in positions_list)
            avg_price = sum(pos.current_price * abs(pos.quantity) for pos in positions_list) / \
                       sum(abs(pos.quantity) for pos in positions_list) if positions_list else 0
            
            if net_quantity != 0 and positions_list:
                # Use first contract for margin calculation (assuming same underlying)
                sample_contract = positions_list[0].contract
                margin_info = cls.calculate_span_margin(
                    sample_contract, avg_price, net_quantity
                )
                
                total_span += margin_info['span_margin']
                total_exposure += margin_info['exposure_margin']
                total_contract_value += margin_info['contract_value']
        
        return {
            'total_span_margin': total_span,
            'total_exposure_margin': total_exposure,
            'total_initial_margin': total_span + total_exposure,
            'total_contract_value': total_contract_value,
            'margin_utilization': (total_span + total_exposure) / max(total_contract_value, 1)
        }


class FuturesRolloverManager:
    """Manages futures contract rollovers."""
    
    def __init__(self, contract_manager: FuturesContractManager):
        self.contract_manager = contract_manager
        self.rollover_history: List[Dict] = []
        
    def execute_rollover(self, position: FuturesPosition, 
                        current_date: date = None,
                        rollover_price_current: float = None,
                        rollover_price_next: float = None) -> Optional[FuturesPosition]:
        """Execute rollover from current to next contract."""
        if current_date is None:
            current_date = date.today()
        
        current_contract = position.contract
        next_contract = self.contract_manager.get_next_contract(current_contract, current_date)
        
        if not next_contract:
            logger.warning(f"No next contract available for rollover: {current_contract.symbol}")
            return None
        
        # Use provided prices or current prices
        if rollover_price_current is None:
            rollover_price_current = position.current_price
        if rollover_price_next is None:
            rollover_price_next = rollover_price_current  # Assume similar pricing
        
        # Calculate rollover cost/benefit
        rollover_differential = rollover_price_next - rollover_price_current
        rollover_cost = position.quantity * rollover_differential * current_contract.lot_size
        
        # Create new position in next contract
        new_position = FuturesPosition(
            contract=next_contract,
            quantity=position.quantity,
            entry_price=rollover_price_next,
            entry_date=current_date,
            current_price=rollover_price_next
        )
        
        # Record rollover
        rollover_record = {
            'date': current_date,
            'from_contract': current_contract.symbol,
            'to_contract': next_contract.symbol,
            'quantity': position.quantity,
            'from_price': rollover_price_current,
            'to_price': rollover_price_next,
            'rollover_cost': rollover_cost,
            'realized_pnl': position.unrealized_pnl()
        }
        
        self.rollover_history.append(rollover_record)
        
        logger.info(f"Rollover executed: {current_contract.symbol} -> {next_contract.symbol}")
        
        return new_position
    
    def get_rollover_calendar(self, underlying: str, 
                            start_date: date, end_date: date) -> pd.DataFrame:
        """Get rollover calendar for an underlying."""
        if underlying not in self.contract_manager.contract_series:
            return pd.DataFrame()
        
        contracts = self.contract_manager.contract_series[underlying]
        rollover_dates = []
        
        for contract in contracts:
            if start_date <= contract.expiry <= end_date:
                rollover_rule = self.contract_manager.rollover_rules.get(underlying, {})
                rollover_days = rollover_rule.get('rollover_days', 5)
                rollover_date = contract.expiry - timedelta(days=rollover_days)
                
                rollover_dates.append({
                    'contract': contract.symbol,
                    'expiry_date': contract.expiry,
                    'rollover_date': rollover_date,
                    'days_to_expiry': contract.days_to_expiry(rollover_date)
                })
        
        return pd.DataFrame(rollover_dates)


class PhysicalDeliveryHandler:
    """Handle physical delivery for stock futures."""
    
    def __init__(self):
        self.delivery_positions: List[Dict] = []
        self.delivery_charges = {
            'dp_charges': 13.5,  # Per scrip
            'transaction_charges': 0.00325,  # % of turnover
            'gst_on_brokerage': 0.18,
            'stamp_duty': 0.015  # % of turnover (varies by state)
        }
    
    def check_delivery_eligibility(self, position: FuturesPosition, 
                                 current_date: date = None) -> bool:
        """Check if position is eligible for physical delivery."""
        if current_date is None:
            current_date = date.today()
        
        contract = position.contract
        
        # Only stock futures can have physical delivery
        if contract.delivery_type != DeliveryType.PHYSICAL_DELIVERY:
            return False
        
        # Must be within delivery period (usually last 4 days)
        days_to_expiry = contract.days_to_expiry(current_date)
        return 0 <= days_to_expiry <= 4
    
    def calculate_delivery_charges(self, position: FuturesPosition) -> Dict[str, float]:
        """Calculate charges for physical delivery."""
        contract_value = abs(position.quantity) * position.current_price * position.contract.lot_size
        
        charges = {
            'dp_charges': self.delivery_charges['dp_charges'],
            'transaction_charges': contract_value * self.delivery_charges['transaction_charges'] / 100,
            'stamp_duty': contract_value * self.delivery_charges['stamp_duty'] / 100,
        }
        
        total_charges = sum(charges.values())
        charges['gst'] = total_charges * self.delivery_charges['gst_on_brokerage']
        charges['total'] = total_charges + charges['gst']
        
        return charges
    
    def initiate_delivery(self, position: FuturesPosition, 
                         current_date: date = None) -> Dict:
        """Initiate physical delivery process."""
        if not self.check_delivery_eligibility(position, current_date):
            raise ValueError("Position not eligible for physical delivery")
        
        charges = self.calculate_delivery_charges(position)
        
        delivery_record = {
            'position': position,
            'delivery_date': current_date or date.today(),
            'delivery_price': position.current_price,
            'charges': charges,
            'status': 'initiated'
        }
        
        self.delivery_positions.append(delivery_record)
        
        return delivery_record


# Example usage and testing
if __name__ == "__main__":
    # Create sample futures contract
    nifty_contract = FuturesContract(
        symbol="NIFTY24JAN",
        underlying="NIFTY",
        expiry=date(2024, 1, 25),
        lot_size=50,
        tick_size=0.05,
        margin_percentage=0.10
    )
    
    # Create position
    position = FuturesPosition(
        contract=nifty_contract,
        quantity=2,  # 2 lots long
        entry_price=18500,
        entry_date=date.today(),
        current_price=18600
    )
    
    print(f"Position P&L: {position.unrealized_pnl()}")
    print(f"Margin Required: {position.margin_blocked}")
    
    # Test margin calculation
    margin_info = FuturesMarginCalculator.calculate_span_margin(
        nifty_contract, 18600, 2, 0.2
    )
    print(f"SPAN Margin: {margin_info}")
    
    # Test contract manager
    manager = FuturesContractManager()
    manager.add_contract(nifty_contract)
    
    active_contract = manager.get_active_contract("NIFTY")
    print(f"Active Contract: {active_contract.symbol if active_contract else 'None'}")