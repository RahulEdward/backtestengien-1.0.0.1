"""
Comprehensive transaction cost calculation system for Indian markets.
Includes STT, GST, exchange charges, SEBI fees, stamp duty, and brokerage.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class TransactionType(Enum):
    """Types of transactions."""
    EQUITY_DELIVERY = "equity_delivery"
    EQUITY_INTRADAY = "equity_intraday"
    FUTURES = "futures"
    OPTIONS_BUY = "options_buy"
    OPTIONS_SELL = "options_sell"


class Exchange(Enum):
    """Stock exchanges."""
    NSE = "NSE"
    BSE = "BSE"
    MCX = "MCX"


class State(Enum):
    """Indian states for stamp duty calculation."""
    MAHARASHTRA = "MH"
    GUJARAT = "GJ"
    KARNATAKA = "KA"
    TAMIL_NADU = "TN"
    DELHI = "DL"
    WEST_BENGAL = "WB"
    RAJASTHAN = "RJ"
    UTTAR_PRADESH = "UP"
    ANDHRA_PRADESH = "AP"
    TELANGANA = "TS"
    # Add more states as needed
    DEFAULT = "DEFAULT"


@dataclass
class TransactionCostConfig:
    """Configuration for transaction cost calculation."""
    # Brokerage settings
    equity_delivery_brokerage: float = 0.0  # Flat fee or percentage
    equity_intraday_brokerage: float = 0.03  # 0.03% or ₹20 per order, whichever is lower
    futures_brokerage: float = 0.03  # 0.03% or ₹20 per order, whichever is lower
    options_brokerage: float = 20.0  # Flat ₹20 per lot
    
    # Brokerage caps
    equity_intraday_brokerage_cap: float = 20.0
    futures_brokerage_cap: float = 20.0
    
    # Exchange and regulatory charges
    exchange: Exchange = Exchange.NSE
    state: State = State.MAHARASHTRA
    
    # DP charges
    dp_charges_per_scrip: float = 13.5  # ₹13.5 per scrip for delivery
    
    # GST rate
    gst_rate: float = 0.18  # 18%


@dataclass
class TransactionCost:
    """Represents the cost breakdown of a transaction."""
    brokerage: float = 0.0
    stt: float = 0.0  # Securities Transaction Tax
    exchange_charges: float = 0.0
    gst: float = 0.0  # GST on brokerage + exchange charges
    sebi_charges: float = 0.0
    stamp_duty: float = 0.0
    dp_charges: float = 0.0  # Demat charges
    total_cost: float = 0.0
    
    def __post_init__(self):
        self.total_cost = (self.brokerage + self.stt + self.exchange_charges + 
                          self.gst + self.sebi_charges + self.stamp_duty + self.dp_charges)
    
    def to_dict(self) -> Dict[str, float]:
        return {
            'brokerage': self.brokerage,
            'stt': self.stt,
            'exchange_charges': self.exchange_charges,
            'gst': self.gst,
            'sebi_charges': self.sebi_charges,
            'stamp_duty': self.stamp_duty,
            'dp_charges': self.dp_charges,
            'total_cost': self.total_cost
        }


class STTCalculator:
    """Securities Transaction Tax calculator."""
    
    # STT rates as per current regulations
    STT_RATES = {
        TransactionType.EQUITY_DELIVERY: {
            'buy': 0.0,      # No STT on buy side for delivery
            'sell': 0.1      # 0.1% on sell side for delivery
        },
        TransactionType.EQUITY_INTRADAY: {
            'buy': 0.025,    # 0.025% on buy side for intraday
            'sell': 0.025    # 0.025% on sell side for intraday
        },
        TransactionType.FUTURES: {
            'buy': 0.02,     # 0.02% on buy side
            'sell': 0.02     # 0.02% on sell side
        },
        TransactionType.OPTIONS_BUY: {
            'buy': 0.05,     # 0.05% on premium for options buy
            'sell': 0.0      # No STT on sell side for options buy
        },
        TransactionType.OPTIONS_SELL: {
            'buy': 0.0,      # No STT on buy side for options sell
            'sell': 0.05     # 0.05% on premium for options sell
        }
    }
    
    @classmethod
    def calculate_stt(cls, transaction_type: TransactionType, side: str,
                     turnover: float, premium: float = 0.0) -> float:
        """Calculate STT for a transaction."""
        rates = cls.STT_RATES.get(transaction_type, {})
        rate = rates.get(side.lower(), 0.0)
        
        if transaction_type in [TransactionType.OPTIONS_BUY, TransactionType.OPTIONS_SELL]:
            # For options, STT is on premium
            return premium * rate / 100
        else:
            # For equity and futures, STT is on turnover
            return turnover * rate / 100


class ExchangeChargesCalculator:
    """Exchange transaction charges calculator."""
    
    # Exchange charges (per crore of turnover)
    EXCHANGE_CHARGES = {
        Exchange.NSE: {
            TransactionType.EQUITY_DELIVERY: 0.00345,    # 0.00345%
            TransactionType.EQUITY_INTRADAY: 0.00345,    # 0.00345%
            TransactionType.FUTURES: 0.002,              # 0.002%
            TransactionType.OPTIONS_BUY: 0.05,           # 0.05%
            TransactionType.OPTIONS_SELL: 0.05           # 0.05%
        },
        Exchange.BSE: {
            TransactionType.EQUITY_DELIVERY: 0.00375,    # 0.00375%
            TransactionType.EQUITY_INTRADAY: 0.00375,    # 0.00375%
            TransactionType.FUTURES: 0.0026,             # 0.0026%
            TransactionType.OPTIONS_BUY: 0.05,           # 0.05%
            TransactionType.OPTIONS_SELL: 0.05           # 0.05%
        }
    }
    
    @classmethod
    def calculate_exchange_charges(cls, exchange: Exchange, transaction_type: TransactionType,
                                 turnover: float, premium: float = 0.0) -> float:
        """Calculate exchange charges."""
        rates = cls.EXCHANGE_CHARGES.get(exchange, cls.EXCHANGE_CHARGES[Exchange.NSE])
        rate = rates.get(transaction_type, 0.0)
        
        if transaction_type in [TransactionType.OPTIONS_BUY, TransactionType.OPTIONS_SELL]:
            # For options, charges are on premium
            return premium * rate / 100
        else:
            # For equity and futures, charges are on turnover
            return turnover * rate / 100


class SEBIChargesCalculator:
    """SEBI turnover charges calculator."""
    
    SEBI_RATE = 0.0001  # 0.0001% or ₹1 per crore, whichever is higher
    MINIMUM_CHARGE = 0.01  # Minimum ₹0.01
    
    @classmethod
    def calculate_sebi_charges(cls, turnover: float) -> float:
        """Calculate SEBI charges."""
        charges = turnover * cls.SEBI_RATE / 100
        return max(charges, cls.MINIMUM_CHARGE)


class StampDutyCalculator:
    """Stamp duty calculator (state-wise)."""
    
    # Stamp duty rates by state (% of turnover)
    STAMP_DUTY_RATES = {
        State.MAHARASHTRA: 0.002,    # 0.002%
        State.GUJARAT: 0.002,        # 0.002%
        State.KARNATAKA: 0.003,      # 0.003%
        State.TAMIL_NADU: 0.002,     # 0.002%
        State.DELHI: 0.002,          # 0.002%
        State.WEST_BENGAL: 0.002,    # 0.002%
        State.RAJASTHAN: 0.003,      # 0.003%
        State.UTTAR_PRADESH: 0.002,  # 0.002%
        State.ANDHRA_PRADESH: 0.002, # 0.002%
        State.TELANGANA: 0.002,      # 0.002%
        State.DEFAULT: 0.003         # Default 0.003%
    }
    
    @classmethod
    def calculate_stamp_duty(cls, state: State, turnover: float,
                           transaction_type: TransactionType) -> float:
        """Calculate stamp duty."""
        # Stamp duty is only on buy side
        rate = cls.STAMP_DUTY_RATES.get(state, cls.STAMP_DUTY_RATES[State.DEFAULT])
        
        # Different rates for different transaction types
        if transaction_type == TransactionType.EQUITY_DELIVERY:
            return turnover * rate / 100
        elif transaction_type == TransactionType.EQUITY_INTRADAY:
            return turnover * rate / 100
        elif transaction_type == TransactionType.FUTURES:
            return turnover * rate / 100
        else:  # Options
            return turnover * rate / 100


class BrokerageCalculator:
    """Brokerage calculator with different models."""
    
    @classmethod
    def calculate_brokerage(cls, transaction_type: TransactionType, turnover: float,
                          quantity: int, config: TransactionCostConfig) -> float:
        """Calculate brokerage based on transaction type."""
        
        if transaction_type == TransactionType.EQUITY_DELIVERY:
            if config.equity_delivery_brokerage == 0.0:
                return 0.0  # Zero brokerage
            else:
                return turnover * config.equity_delivery_brokerage / 100
        
        elif transaction_type == TransactionType.EQUITY_INTRADAY:
            percentage_brokerage = turnover * config.equity_intraday_brokerage / 100
            return min(percentage_brokerage, config.equity_intraday_brokerage_cap)
        
        elif transaction_type == TransactionType.FUTURES:
            percentage_brokerage = turnover * config.futures_brokerage / 100
            return min(percentage_brokerage, config.futures_brokerage_cap)
        
        elif transaction_type in [TransactionType.OPTIONS_BUY, TransactionType.OPTIONS_SELL]:
            # Flat rate per lot
            lots = quantity  # Assuming quantity is in lots
            return lots * config.options_brokerage
        
        return 0.0


class TransactionCostCalculator:
    """Main transaction cost calculator."""
    
    def __init__(self, config: TransactionCostConfig = None):
        self.config = config or TransactionCostConfig()
        self.stt_calculator = STTCalculator()
        self.exchange_calculator = ExchangeChargesCalculator()
        self.sebi_calculator = SEBIChargesCalculator()
        self.stamp_duty_calculator = StampDutyCalculator()
        self.brokerage_calculator = BrokerageCalculator()
    
    def calculate_transaction_cost(self, transaction_type: TransactionType,
                                 side: str, price: float, quantity: int,
                                 lot_size: int = 1, is_delivery: bool = False) -> TransactionCost:
        """Calculate comprehensive transaction cost."""
        
        # Calculate turnover
        turnover = price * quantity * lot_size
        premium = turnover if transaction_type in [TransactionType.OPTIONS_BUY, 
                                                 TransactionType.OPTIONS_SELL] else 0.0
        
        # Calculate individual components
        brokerage = self.brokerage_calculator.calculate_brokerage(
            transaction_type, turnover, quantity, self.config
        )
        
        stt = self.stt_calculator.calculate_stt(
            transaction_type, side, turnover, premium
        )
        
        exchange_charges = self.exchange_calculator.calculate_exchange_charges(
            self.config.exchange, transaction_type, turnover, premium
        )
        
        sebi_charges = self.sebi_calculator.calculate_sebi_charges(turnover)
        
        stamp_duty = 0.0
        if side.lower() == 'buy':  # Stamp duty only on buy side
            stamp_duty = self.stamp_duty_calculator.calculate_stamp_duty(
                self.config.state, turnover, transaction_type
            )
        
        # DP charges (only for delivery transactions)
        dp_charges = 0.0
        if is_delivery and side.lower() == 'sell':
            dp_charges = self.config.dp_charges_per_scrip
        
        # GST on brokerage and exchange charges
        gst_base = brokerage + exchange_charges
        gst = gst_base * self.config.gst_rate
        
        return TransactionCost(
            brokerage=brokerage,
            stt=stt,
            exchange_charges=exchange_charges,
            gst=gst,
            sebi_charges=sebi_charges,
            stamp_duty=stamp_duty,
            dp_charges=dp_charges
        )
    
    def calculate_round_trip_cost(self, transaction_type: TransactionType,
                                price: float, quantity: int, lot_size: int = 1,
                                is_delivery: bool = False) -> Dict[str, TransactionCost]:
        """Calculate round trip (buy + sell) transaction costs."""
        
        buy_cost = self.calculate_transaction_cost(
            transaction_type, 'buy', price, quantity, lot_size, is_delivery
        )
        
        sell_cost = self.calculate_transaction_cost(
            transaction_type, 'sell', price, quantity, lot_size, is_delivery
        )
        
        # Total cost
        total_cost = TransactionCost(
            brokerage=buy_cost.brokerage + sell_cost.brokerage,
            stt=buy_cost.stt + sell_cost.stt,
            exchange_charges=buy_cost.exchange_charges + sell_cost.exchange_charges,
            gst=buy_cost.gst + sell_cost.gst,
            sebi_charges=buy_cost.sebi_charges + sell_cost.sebi_charges,
            stamp_duty=buy_cost.stamp_duty + sell_cost.stamp_duty,
            dp_charges=buy_cost.dp_charges + sell_cost.dp_charges
        )
        
        return {
            'buy': buy_cost,
            'sell': sell_cost,
            'total': total_cost
        }
    
    def get_cost_breakdown_dataframe(self, transactions: List[Dict]) -> pd.DataFrame:
        """Get cost breakdown as DataFrame for multiple transactions."""
        
        cost_data = []
        
        for i, txn in enumerate(transactions):
            cost = self.calculate_transaction_cost(
                txn['transaction_type'],
                txn['side'],
                txn['price'],
                txn['quantity'],
                txn.get('lot_size', 1),
                txn.get('is_delivery', False)
            )
            
            cost_dict = cost.to_dict()
            cost_dict.update({
                'transaction_id': i + 1,
                'symbol': txn.get('symbol', ''),
                'side': txn['side'],
                'price': txn['price'],
                'quantity': txn['quantity'],
                'turnover': txn['price'] * txn['quantity'] * txn.get('lot_size', 1)
            })
            
            cost_data.append(cost_dict)
        
        return pd.DataFrame(cost_data)


class DynamicBrokerageCalculator:
    """Dynamic brokerage calculator based on volume slabs."""
    
    def __init__(self):
        # Volume slabs (monthly turnover in lakhs)
        self.volume_slabs = {
            'retail': {
                'threshold': 0,      # ₹0 - ₹10 lakhs
                'equity_delivery': 0.0,
                'equity_intraday': 0.03,
                'futures': 0.03,
                'options': 20.0
            },
            'active': {
                'threshold': 10,     # ₹10 - ₹50 lakhs
                'equity_delivery': 0.0,
                'equity_intraday': 0.025,
                'futures': 0.025,
                'options': 15.0
            },
            'pro': {
                'threshold': 50,     # ₹50 lakhs+
                'equity_delivery': 0.0,
                'equity_intraday': 0.02,
                'futures': 0.02,
                'options': 10.0
            }
        }
    
    def get_brokerage_slab(self, monthly_turnover_lakhs: float) -> str:
        """Determine brokerage slab based on monthly turnover."""
        if monthly_turnover_lakhs >= 50:
            return 'pro'
        elif monthly_turnover_lakhs >= 10:
            return 'active'
        else:
            return 'retail'
    
    def calculate_dynamic_brokerage(self, transaction_type: TransactionType,
                                  turnover: float, quantity: int,
                                  monthly_turnover_lakhs: float) -> float:
        """Calculate brokerage based on volume slab."""
        slab = self.get_brokerage_slab(monthly_turnover_lakhs)
        rates = self.volume_slabs[slab]
        
        if transaction_type == TransactionType.EQUITY_DELIVERY:
            return turnover * rates['equity_delivery'] / 100
        elif transaction_type == TransactionType.EQUITY_INTRADAY:
            percentage_brokerage = turnover * rates['equity_intraday'] / 100
            return min(percentage_brokerage, 20.0)  # Cap at ₹20
        elif transaction_type == TransactionType.FUTURES:
            percentage_brokerage = turnover * rates['futures'] / 100
            return min(percentage_brokerage, 20.0)  # Cap at ₹20
        elif transaction_type in [TransactionType.OPTIONS_BUY, TransactionType.OPTIONS_SELL]:
            return quantity * rates['options']
        
        return 0.0


# Example usage and testing
if __name__ == "__main__":
    # Create configuration
    config = TransactionCostConfig(
        equity_delivery_brokerage=0.0,  # Zero brokerage for delivery
        equity_intraday_brokerage=0.03,
        futures_brokerage=0.03,
        options_brokerage=20.0,
        exchange=Exchange.NSE,
        state=State.MAHARASHTRA
    )
    
    # Create calculator
    calculator = TransactionCostCalculator(config)
    
    # Test equity delivery transaction
    equity_cost = calculator.calculate_transaction_cost(
        TransactionType.EQUITY_DELIVERY,
        'buy',
        price=1000.0,
        quantity=100,
        lot_size=1,
        is_delivery=True
    )
    
    print("Equity Delivery Cost Breakdown:")
    for key, value in equity_cost.to_dict().items():
        print(f"{key}: ₹{value:.2f}")
    
    # Test options transaction
    options_cost = calculator.calculate_transaction_cost(
        TransactionType.OPTIONS_BUY,
        'buy',
        price=50.0,
        quantity=2,  # 2 lots
        lot_size=50
    )
    
    print("\nOptions Cost Breakdown:")
    for key, value in options_cost.to_dict().items():
        print(f"{key}: ₹{value:.2f}")
    
    # Test round trip cost
    round_trip = calculator.calculate_round_trip_cost(
        TransactionType.FUTURES,
        price=18500.0,
        quantity=1,
        lot_size=50
    )
    
    print(f"\nFutures Round Trip Total Cost: ₹{round_trip['total'].total_cost:.2f}")