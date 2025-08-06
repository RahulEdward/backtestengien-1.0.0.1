"""
Derivatives-enabled backtesting engine
"""

import pandas as pd
import numpy as np
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
import logging

from ..derivatives import (
    OptionsChain, OptionContract, FuturesContract, FuturesChain,
    OptionsStrategy, MarginCalculator, VolatilitySurface,
    OptionsAssignmentEngine, FuturesRolloverManager
)


@dataclass
class DerivativesBacktestConfig:
    """Configuration for derivatives backtesting"""
    initial_capital: float = 1000000
    margin_multiplier: float = 1.0  # Safety margin multiplier
    assignment_method: str = 'random'  # random, fifo, pro_rata
    auto_rollover: bool = True
    rollover_days_before_expiry: int = 5
    risk_free_rate: float = 0.06
    enable_early_exercise: bool = True
    enable_assignment: bool = True
    exchange: str = 'NSE'  # NSE or BSE
    
    # Risk management
    max_portfolio_delta: float = 1000
    max_portfolio_gamma: float = 500
    max_portfolio_vega: float = 2000
    max_single_position_size: float = 0.1  # 10% of capital
    
    # Slippage and costs
    futures_commission: float = 0.0003  # 0.03%
    options_commission: float = 0.0005  # 0.05%
    slippage_bps: float = 2.0  # 2 basis points


class DerivativesBacktestEngine:
    """Advanced backtesting engine with full F&O support"""
    
    def __init__(self, config: DerivativesBacktestConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
        
        # Initialize components
        self.margin_calculator = MarginCalculator(config.exchange)
        self.assignment_engine = OptionsAssignmentEngine()
        self.rollover_manager = FuturesRolloverManager()
        self.volatility_surface = {}  # underlying -> VolatilitySurface
        
        # Portfolio state
        self.cash = config.initial_capital
        self.positions = {}  # position_id -> position_data
        self.options_chains = {}  # underlying -> OptionsChain
        self.futures_chains = {}  # underlying -> FuturesChain
        
        # Performance tracking
        self.portfolio_history = []
        self.trade_history = []
        self.margin_history = []
        self.greeks_history = []
        
    def add_options_chain(self, underlying: str, chain: OptionsChain):
        """Add options chain for an underlying"""
        self.options_chains[underlying] = chain
        
    def add_futures_chain(self, underlying: str, chain: FuturesChain):
        """Add futures chain for an underlying"""
        self.futures_chains[underlying] = chain
        
    def execute_trade(
        self,
        instrument: Union[OptionContract, FuturesContract, OptionsStrategy],
        quantity: int,
        trade_date: date,
        price: float = None,
        underlying_price: float = None
    ) -> Dict:
        """Execute a derivatives trade"""
        
        trade_id = f"TRADE_{trade_date}_{len(self.trade_history)}"
        
        try:
            # Calculate margin requirement
            margin_req = self.margin_calculator.calculate_margin(
                instrument=instrument,
                quantity=quantity,
                price=price,
                spot_price=underlying_price,
                options_chain=self.options_chains.get(getattr(instrument, 'underlying', ''))
            )
            
            # Check if sufficient margin available
            if margin_req.total_margin > self.cash:
                return {
                    'success': False,
                    'error': 'Insufficient margin',
                    'required_margin': margin_req.total_margin,
                    'available_cash': self.cash
                }
            
            # Calculate transaction costs
            if isinstance(instrument, FuturesContract):
                commission = abs(quantity) * price * instrument.lot_size * self.config.futures_commission
            elif isinstance(instrument, OptionContract):
                commission = abs(quantity) * price * instrument.lot_size * self.config.options_commission
            else:  # Strategy
                commission = self._calculate_strategy_commission(instrument, price)
            
            # Apply slippage
            slippage = price * self.config.slippage_bps / 10000
            effective_price = price + (slippage if quantity > 0 else -slippage)
            
            # Execute trade
            position_data = {
                'trade_id': trade_id,
                'instrument': instrument,
                'quantity': quantity,
                'entry_price': effective_price,
                'entry_date': trade_date,
                'margin_requirement': margin_req.total_margin,
                'commission': commission,
                'underlying_price': underlying_price
            }
            
            self.positions[trade_id] = position_data
            
            # Update cash
            if isinstance(instrument, OptionContract) and quantity > 0:
                # Long options: pay premium
                self.cash -= quantity * effective_price * instrument.lot_size + commission
            elif isinstance(instrument, OptionContract) and quantity < 0:
                # Short options: receive premium, block margin
                self.cash += abs(quantity) * effective_price * instrument.lot_size - commission
                self.cash -= margin_req.total_margin
            else:
                # Futures: block margin
                self.cash -= margin_req.total_margin + commission
            
            # Record trade
            trade_record = {
                'trade_id': trade_id,
                'date': trade_date,
                'instrument_type': type(instrument).__name__,
                'underlying': getattr(instrument, 'underlying', ''),
                'quantity': quantity,
                'price': effective_price,
                'commission': commission,
                'margin_blocked': margin_req.total_margin,
                'cash_after_trade': self.cash
            }
            
            self.trade_history.append(trade_record)
            
            # Add to assignment engine if option
            if isinstance(instrument, OptionContract):
                from ..derivatives.assignment import OptionPosition
                option_position = OptionPosition(
                    contract=instrument,
                    quantity=quantity,
                    holder_id='BACKTEST',
                    entry_date=trade_date,
                    entry_price=effective_price
                )
                self.assignment_engine.add_position(option_position)
            
            return {
                'success': True,
                'trade_id': trade_id,
                'effective_price': effective_price,
                'commission': commission,
                'margin_blocked': margin_req.total_margin,
                'remaining_cash': self.cash
            }
            
        except Exception as e:
            self.logger.error(f"Trade execution failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _calculate_strategy_commission(self, strategy: OptionsStrategy, avg_price: float) -> float:
        """Calculate commission for options strategy"""
        total_commission = 0
        for leg in strategy.legs:
            leg_commission = abs(leg.quantity) * avg_price * leg.contract.lot_size * self.config.options_commission
            total_commission += leg_commission
        return total_commission
    
    def update_portfolio(self, current_date: date, market_data: Dict[str, Dict]):
        """Update portfolio with current market data"""
        
        portfolio_value = self.cash
        total_margin_used = 0
        portfolio_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        
        # Update positions
        for trade_id, position in self.positions.items():
            instrument = position['instrument']
            underlying = getattr(instrument, 'underlying', '')
            
            if underlying not in market_data:
                continue
            
            spot_price = market_data[underlying].get('spot_price', 0)
            
            # Calculate current position value and Greeks
            if isinstance(instrument, OptionContract):
                current_value, greeks = self._value_option_position(
                    position, spot_price, current_date
                )
            elif isinstance(instrument, FuturesContract):
                current_value, greeks = self._value_futures_position(
                    position, spot_price, current_date
                )
            else:  # Strategy
                current_value, greeks = self._value_strategy_position(
                    position, spot_price, current_date
                )
            
            portfolio_value += current_value
            total_margin_used += position['margin_requirement']
            
            # Aggregate Greeks
            if greeks:
                for greek, value in greeks.items():
                    portfolio_greeks[greek] += value
        
        # Check for assignments and exercises
        if self.config.enable_assignment:
            exercises, assignments = self.assignment_engine.simulate_daily_assignment(
                current_date, market_data, self.config.risk_free_rate
            )
            
            # Process assignment impacts
            for assignment in assignments:
                self._process_assignment(assignment, market_data)
        
        # Check for futures rollovers
        if self.config.auto_rollover:
            self._check_futures_rollovers(current_date, market_data)
        
        # Record portfolio state
        portfolio_record = {
            'date': current_date,
            'cash': self.cash,
            'portfolio_value': portfolio_value,
            'margin_used': total_margin_used,
            'margin_available': self.cash,
            'total_positions': len(self.positions),
            **portfolio_greeks
        }
        
        self.portfolio_history.append(portfolio_record)
        self.greeks_history.append({
            'date': current_date,
            **portfolio_greeks
        })
        
        # Risk checks
        self._perform_risk_checks(portfolio_greeks, portfolio_value)
    
    def _value_option_position(
        self, 
        position: Dict, 
        spot_price: float, 
        current_date: date
    ) -> Tuple[float, Dict]:
        """Value option position and calculate Greeks"""
        
        instrument = position['instrument']
        quantity = position['quantity']
        
        # Get current option price from chain
        underlying = instrument.underlying
        if underlying in self.options_chains:
            chain = self.options_chains[underlying]
            contract_id = chain._get_contract_id(instrument)
            market_data = chain.market_data.get(contract_id, {})
            current_price = market_data.get('last_price', 0)
            
            # Calculate Greeks
            greeks = chain.calculate_greeks(contract_id, spot_price, self.config.risk_free_rate)
            
            if greeks:
                position_greeks = {
                    'delta': greeks.delta * quantity * instrument.lot_size,
                    'gamma': greeks.gamma * quantity * instrument.lot_size,
                    'theta': greeks.theta * quantity * instrument.lot_size,
                    'vega': greeks.vega * quantity * instrument.lot_size,
                    'rho': greeks.rho * quantity * instrument.lot_size
                }
            else:
                position_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        else:
            current_price = 0
            position_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        
        # Calculate P&L
        entry_price = position['entry_price']
        pnl = (current_price - entry_price) * quantity * instrument.lot_size
        
        return pnl, position_greeks
    
    def _value_futures_position(
        self, 
        position: Dict, 
        spot_price: float, 
        current_date: date
    ) -> Tuple[float, Dict]:
        """Value futures position"""
        
        instrument = position['instrument']
        quantity = position['quantity']
        entry_price = position['entry_price']
        
        # For futures, current price approximates spot price
        current_price = spot_price
        pnl = (current_price - entry_price) * quantity * instrument.lot_size
        
        # Futures have delta = 1, other Greeks = 0
        position_greeks = {
            'delta': quantity * instrument.lot_size,
            'gamma': 0,
            'theta': 0,
            'vega': 0,
            'rho': 0
        }
        
        return pnl, position_greeks
    
    def _value_strategy_position(
        self, 
        position: Dict, 
        spot_price: float, 
        current_date: date
    ) -> Tuple[float, Dict]:
        """Value options strategy position"""
        
        strategy = position['instrument']
        underlying = strategy.legs[0].contract.underlying
        
        if underlying in self.options_chains:
            chain = self.options_chains[underlying]
            
            # Calculate strategy P&L and Greeks
            pnl = strategy.calculate_current_pnl(spot_price, chain, self.config.risk_free_rate)
            greeks = strategy.calculate_greeks(spot_price, chain, self.config.risk_free_rate)
            
            position_greeks = {
                'delta': greeks.delta,
                'gamma': greeks.gamma,
                'theta': greeks.theta,
                'vega': greeks.vega,
                'rho': greeks.rho
            }
        else:
            pnl = 0
            position_greeks = {'delta': 0, 'gamma': 0, 'theta': 0, 'vega': 0, 'rho': 0}
        
        return pnl, position_greeks
    
    def _process_assignment(self, assignment, market_data: Dict[str, Dict]):
        """Process option assignment"""
        
        # Find corresponding position
        contract_id = f"{assignment.contract.underlying}_{assignment.contract.expiry}_{assignment.contract.strike}_{assignment.contract.option_type}"
        
        # Update cash based on assignment
        if assignment.contract.is_call:
            # Call assignment: deliver shares, receive strike price
            cash_flow = assignment.quantity_assigned * assignment.contract.strike * assignment.contract.lot_size
            self.cash += cash_flow
        else:
            # Put assignment: buy shares, pay strike price
            cash_flow = assignment.quantity_assigned * assignment.contract.strike * assignment.contract.lot_size
            self.cash -= cash_flow
        
        self.logger.info(f"Assignment processed: {assignment.to_dict()}")
    
    def _check_futures_rollovers(self, current_date: date, market_data: Dict[str, Dict]):
        """Check and execute futures rollovers"""
        
        for trade_id, position in self.positions.items():
            instrument = position['instrument']
            
            if not isinstance(instrument, FuturesContract):
                continue
            
            underlying = instrument.underlying
            if underlying not in self.futures_chains:
                continue
            
            chain = self.futures_chains[underlying]
            
            # Check if rollover is needed
            if chain.should_rollover(instrument, current_date):
                next_contract = chain.get_next_contract(instrument)
                
                if next_contract:
                    # Execute rollover
                    rollover_record = self.rollover_manager.execute_rollover(
                        chain, instrument, next_contract, position['quantity']
                    )
                    
                    # Update position
                    position['instrument'] = next_contract
                    position['rollover_history'] = position.get('rollover_history', [])
                    position['rollover_history'].append(rollover_record)
                    
                    self.logger.info(f"Rollover executed: {rollover_record}")
    
    def _perform_risk_checks(self, portfolio_greeks: Dict, portfolio_value: float):
        """Perform portfolio risk checks"""
        
        warnings = []
        
        # Delta risk
        if abs(portfolio_greeks['delta']) > self.config.max_portfolio_delta:
            warnings.append(f"Portfolio delta ({portfolio_greeks['delta']:.2f}) exceeds limit")
        
        # Gamma risk
        if abs(portfolio_greeks['gamma']) > self.config.max_portfolio_gamma:
            warnings.append(f"Portfolio gamma ({portfolio_greeks['gamma']:.2f}) exceeds limit")
        
        # Vega risk
        if abs(portfolio_greeks['vega']) > self.config.max_portfolio_vega:
            warnings.append(f"Portfolio vega ({portfolio_greeks['vega']:.2f}) exceeds limit")
        
        # Log warnings
        for warning in warnings:
            self.logger.warning(warning)
    
    def get_performance_summary(self) -> Dict:
        """Get comprehensive performance summary"""
        
        if not self.portfolio_history:
            return {'error': 'No portfolio history available'}
        
        # Calculate returns
        initial_value = self.config.initial_capital
        final_value = self.portfolio_history[-1]['portfolio_value']
        total_return = (final_value - initial_value) / initial_value
        
        # Calculate Greeks statistics
        greeks_df = pd.DataFrame(self.greeks_history)
        
        # Assignment statistics
        assignment_stats = self.assignment_engine.get_assignment_statistics()
        
        # Rollover statistics
        rollover_stats = {}
        for underlying in self.futures_chains.keys():
            rollover_stats[underlying] = self.rollover_manager.calculate_rollover_impact(underlying)
        
        return {
            'total_return': total_return,
            'final_portfolio_value': final_value,
            'total_trades': len(self.trade_history),
            'assignment_statistics': assignment_stats,
            'rollover_statistics': rollover_stats,
            'greeks_summary': {
                'avg_delta': greeks_df['delta'].mean() if not greeks_df.empty else 0,
                'avg_gamma': greeks_df['gamma'].mean() if not greeks_df.empty else 0,
                'avg_theta': greeks_df['theta'].mean() if not greeks_df.empty else 0,
                'avg_vega': greeks_df['vega'].mean() if not greeks_df.empty else 0,
                'max_delta': greeks_df['delta'].max() if not greeks_df.empty else 0,
                'min_delta': greeks_df['delta'].min() if not greeks_df.empty else 0
            },
            'portfolio_history': self.portfolio_history,
            'trade_history': self.trade_history
        }