"""
Options assignment and exercise simulation
"""

import numpy as np
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import random
from .options import OptionContract


class ExerciseType(Enum):
    AMERICAN = "american"
    EUROPEAN = "european"


class AssignmentMethod(Enum):
    RANDOM = "random"
    FIFO = "fifo"  # First In, First Out
    PRO_RATA = "pro_rata"


@dataclass
class ExerciseEvent:
    """Represents an option exercise event"""
    contract: OptionContract
    exercise_date: date
    exercise_price: float
    quantity_exercised: int
    holder_id: str
    intrinsic_value: float
    
    def to_dict(self) -> Dict:
        return {
            'contract_id': f"{self.contract.underlying}_{self.contract.expiry}_{self.contract.strike}_{self.contract.option_type}",
            'exercise_date': self.exercise_date.isoformat(),
            'exercise_price': self.exercise_price,
            'quantity_exercised': self.quantity_exercised,
            'holder_id': self.holder_id,
            'intrinsic_value': self.intrinsic_value
        }


@dataclass
class AssignmentEvent:
    """Represents an option assignment event"""
    contract: OptionContract
    assignment_date: date
    assignment_price: float
    quantity_assigned: int
    writer_id: str
    exercise_event_id: str
    
    def to_dict(self) -> Dict:
        return {
            'contract_id': f"{self.contract.underlying}_{self.contract.expiry}_{self.contract.strike}_{self.contract.option_type}",
            'assignment_date': self.assignment_date.isoformat(),
            'assignment_price': self.assignment_price,
            'quantity_assigned': self.quantity_assigned,
            'writer_id': self.writer_id,
            'exercise_event_id': self.exercise_event_id
        }


@dataclass
class OptionPosition:
    """Represents an option position"""
    contract: OptionContract
    quantity: int  # Positive for long, negative for short
    holder_id: str
    entry_date: date
    entry_price: float
    
    @property
    def is_long(self) -> bool:
        return self.quantity > 0
    
    @property
    def is_short(self) -> bool:
        return self.quantity < 0


class EarlyExerciseDecisionEngine:
    """Determines when American options should be exercised early"""
    
    def __init__(self):
        self.exercise_threshold = 0.95  # Exercise when intrinsic >= 95% of option value
        
    def should_exercise_early(
        self,
        contract: OptionContract,
        spot_price: float,
        option_price: float,
        time_to_expiry: float,
        risk_free_rate: float = 0.06,
        dividend_yield: float = 0.0
    ) -> bool:
        """
        Determine if American option should be exercised early
        
        Uses optimal exercise boundary approximation
        """
        if time_to_expiry <= 0:
            return True  # Must exercise at expiry if ITM
        
        # Calculate intrinsic value
        if contract.is_call:
            intrinsic_value = max(0, spot_price - contract.strike)
        else:
            intrinsic_value = max(0, contract.strike - spot_price)
        
        if intrinsic_value <= 0:
            return False  # Never exercise OTM options
        
        # For calls: consider dividend impact
        if contract.is_call and dividend_yield > 0:
            # Exercise before ex-dividend if dividend > time value
            time_value = option_price - intrinsic_value
            expected_dividend = spot_price * dividend_yield * (1/365)  # Daily dividend
            
            if expected_dividend > time_value:
                return True
        
        # For puts: exercise if deep ITM and interest rate is high
        if contract.is_put:
            # Exercise boundary approximation for American puts
            critical_price = contract.strike * (1 - risk_free_rate * time_to_expiry / 2)
            if spot_price <= critical_price:
                return True
        
        # General rule: exercise if intrinsic value is very close to option price
        if option_price > 0 and intrinsic_value / option_price >= self.exercise_threshold:
            return True
        
        return False
    
    def calculate_exercise_probability(
        self,
        contract: OptionContract,
        spot_price: float,
        option_price: float,
        time_to_expiry: float,
        volatility: float = 0.2
    ) -> float:
        """Calculate probability of early exercise"""
        
        if contract.is_call:
            intrinsic_value = max(0, spot_price - contract.strike)
        else:
            intrinsic_value = max(0, contract.strike - spot_price)
        
        if intrinsic_value <= 0:
            return 0.0
        
        if time_to_expiry <= 0:
            return 1.0 if intrinsic_value > 0 else 0.0
        
        # Simplified probability model based on moneyness and time
        moneyness = spot_price / contract.strike if contract.is_call else contract.strike / spot_price
        
        if moneyness > 1.2:  # Deep ITM
            base_prob = 0.3
        elif moneyness > 1.1:  # ITM
            base_prob = 0.1
        else:  # ATM/OTM
            base_prob = 0.01
        
        # Adjust for time to expiry
        time_factor = max(0.1, 1 - time_to_expiry)  # Higher probability closer to expiry
        
        return min(1.0, base_prob * time_factor)


class OptionsAssignmentEngine:
    """Handles options assignment and exercise simulation"""
    
    def __init__(self, assignment_method: AssignmentMethod = AssignmentMethod.RANDOM):
        self.assignment_method = assignment_method
        self.positions: Dict[str, List[OptionPosition]] = {}  # contract_id -> positions
        self.exercise_events: List[ExerciseEvent] = []
        self.assignment_events: List[AssignmentEvent] = []
        self.early_exercise_engine = EarlyExerciseDecisionEngine()
        
    def add_position(self, position: OptionPosition):
        """Add option position to tracking"""
        contract_id = self._get_contract_id(position.contract)
        
        if contract_id not in self.positions:
            self.positions[contract_id] = []
        
        self.positions[contract_id].append(position)
    
    def _get_contract_id(self, contract: OptionContract) -> str:
        """Generate contract ID"""
        return f"{contract.underlying}_{contract.expiry}_{contract.strike}_{contract.option_type}"
    
    def check_early_exercise(
        self,
        contract_id: str,
        spot_price: float,
        option_price: float,
        current_date: date,
        risk_free_rate: float = 0.06,
        exercise_type: ExerciseType = ExerciseType.AMERICAN
    ) -> List[ExerciseEvent]:
        """Check for early exercise opportunities"""
        
        if exercise_type == ExerciseType.EUROPEAN:
            return []  # No early exercise for European options
        
        if contract_id not in self.positions:
            return []
        
        exercises = []
        positions = self.positions[contract_id]
        long_positions = [p for p in positions if p.is_long]
        
        for position in long_positions:
            time_to_expiry = (position.contract.expiry - current_date).days / 365.0
            
            if time_to_expiry <= 0:
                continue  # Handle expiry separately
            
            # Check if should exercise early
            should_exercise = self.early_exercise_engine.should_exercise_early(
                position.contract, spot_price, option_price, time_to_expiry, risk_free_rate
            )
            
            if should_exercise:
                # Calculate intrinsic value
                if position.contract.is_call:
                    intrinsic_value = max(0, spot_price - position.contract.strike)
                else:
                    intrinsic_value = max(0, position.contract.strike - spot_price)
                
                if intrinsic_value > 0:
                    exercise_event = ExerciseEvent(
                        contract=position.contract,
                        exercise_date=current_date,
                        exercise_price=spot_price,
                        quantity_exercised=position.quantity,
                        holder_id=position.holder_id,
                        intrinsic_value=intrinsic_value * position.quantity * position.contract.lot_size
                    )
                    exercises.append(exercise_event)
        
        return exercises
    
    def process_expiry_exercise(
        self,
        contract_id: str,
        spot_price: float,
        expiry_date: date
    ) -> List[ExerciseEvent]:
        """Process automatic exercise at expiry for ITM options"""
        
        if contract_id not in self.positions:
            return []
        
        exercises = []
        positions = self.positions[contract_id]
        long_positions = [p for p in positions if p.is_long]
        
        for position in long_positions:
            if position.contract.expiry != expiry_date:
                continue
            
            # Calculate intrinsic value
            if position.contract.is_call:
                intrinsic_value = max(0, spot_price - position.contract.strike)
            else:
                intrinsic_value = max(0, position.contract.strike - spot_price)
            
            # Auto-exercise ITM options
            if intrinsic_value > 0:
                exercise_event = ExerciseEvent(
                    contract=position.contract,
                    exercise_date=expiry_date,
                    exercise_price=spot_price,
                    quantity_exercised=position.quantity,
                    holder_id=position.holder_id,
                    intrinsic_value=intrinsic_value * position.quantity * position.contract.lot_size
                )
                exercises.append(exercise_event)
        
        return exercises
    
    def process_assignment(
        self,
        exercise_events: List[ExerciseEvent]
    ) -> List[AssignmentEvent]:
        """Process assignment of short positions when options are exercised"""
        
        assignments = []
        
        for exercise_event in exercise_events:
            contract_id = self._get_contract_id(exercise_event.contract)
            
            if contract_id not in self.positions:
                continue
            
            # Find short positions for assignment
            short_positions = [p for p in self.positions[contract_id] if p.is_short]
            
            if not short_positions:
                continue  # No short positions to assign
            
            # Calculate total short quantity available
            total_short_quantity = sum(abs(p.quantity) for p in short_positions)
            
            if total_short_quantity < exercise_event.quantity_exercised:
                # Not enough short positions (shouldn't happen in normal market)
                continue
            
            # Assign based on method
            if self.assignment_method == AssignmentMethod.RANDOM:
                assignments.extend(self._random_assignment(exercise_event, short_positions))
            elif self.assignment_method == AssignmentMethod.FIFO:
                assignments.extend(self._fifo_assignment(exercise_event, short_positions))
            elif self.assignment_method == AssignmentMethod.PRO_RATA:
                assignments.extend(self._pro_rata_assignment(exercise_event, short_positions))
        
        return assignments
    
    def _random_assignment(
        self,
        exercise_event: ExerciseEvent,
        short_positions: List[OptionPosition]
    ) -> List[AssignmentEvent]:
        """Random assignment method"""
        
        assignments = []
        remaining_quantity = exercise_event.quantity_exercised
        
        # Shuffle positions for random assignment
        available_positions = short_positions.copy()
        random.shuffle(available_positions)
        
        for position in available_positions:
            if remaining_quantity <= 0:
                break
            
            assign_quantity = min(remaining_quantity, abs(position.quantity))
            
            assignment = AssignmentEvent(
                contract=exercise_event.contract,
                assignment_date=exercise_event.exercise_date,
                assignment_price=exercise_event.exercise_price,
                quantity_assigned=assign_quantity,
                writer_id=position.holder_id,
                exercise_event_id=f"EX_{exercise_event.exercise_date}_{exercise_event.holder_id}"
            )
            
            assignments.append(assignment)
            remaining_quantity -= assign_quantity
        
        return assignments
    
    def _fifo_assignment(
        self,
        exercise_event: ExerciseEvent,
        short_positions: List[OptionPosition]
    ) -> List[AssignmentEvent]:
        """First In, First Out assignment method"""
        
        assignments = []
        remaining_quantity = exercise_event.quantity_exercised
        
        # Sort by entry date (earliest first)
        sorted_positions = sorted(short_positions, key=lambda p: p.entry_date)
        
        for position in sorted_positions:
            if remaining_quantity <= 0:
                break
            
            assign_quantity = min(remaining_quantity, abs(position.quantity))
            
            assignment = AssignmentEvent(
                contract=exercise_event.contract,
                assignment_date=exercise_event.exercise_date,
                assignment_price=exercise_event.exercise_price,
                quantity_assigned=assign_quantity,
                writer_id=position.holder_id,
                exercise_event_id=f"EX_{exercise_event.exercise_date}_{exercise_event.holder_id}"
            )
            
            assignments.append(assignment)
            remaining_quantity -= assign_quantity
        
        return assignments
    
    def _pro_rata_assignment(
        self,
        exercise_event: ExerciseEvent,
        short_positions: List[OptionPosition]
    ) -> List[AssignmentEvent]:
        """Pro-rata assignment method"""
        
        assignments = []
        total_short_quantity = sum(abs(p.quantity) for p in short_positions)
        
        for position in short_positions:
            # Calculate pro-rata share
            position_share = abs(position.quantity) / total_short_quantity
            assign_quantity = int(exercise_event.quantity_exercised * position_share)
            
            if assign_quantity > 0:
                assignment = AssignmentEvent(
                    contract=exercise_event.contract,
                    assignment_date=exercise_event.exercise_date,
                    assignment_price=exercise_event.exercise_price,
                    quantity_assigned=assign_quantity,
                    writer_id=position.holder_id,
                    exercise_event_id=f"EX_{exercise_event.exercise_date}_{exercise_event.holder_id}"
                )
                
                assignments.append(assignment)
        
        return assignments
    
    def simulate_daily_assignment(
        self,
        current_date: date,
        market_data: Dict[str, Dict],
        risk_free_rate: float = 0.06
    ) -> Tuple[List[ExerciseEvent], List[AssignmentEvent]]:
        """Simulate daily assignment and exercise activity"""
        
        all_exercises = []
        all_assignments = []
        
        for contract_id, spot_data in market_data.items():
            spot_price = spot_data.get('spot_price', 0)
            option_price = spot_data.get('option_price', 0)
            
            if spot_price <= 0:
                continue
            
            # Check for early exercises
            exercises = self.check_early_exercise(
                contract_id, spot_price, option_price, current_date, risk_free_rate
            )
            
            # Check for expiry exercises
            if contract_id in self.positions:
                sample_contract = self.positions[contract_id][0].contract
                if sample_contract.expiry == current_date:
                    expiry_exercises = self.process_expiry_exercise(
                        contract_id, spot_price, current_date
                    )
                    exercises.extend(expiry_exercises)
            
            # Process assignments
            if exercises:
                assignments = self.process_assignment(exercises)
                all_assignments.extend(assignments)
            
            all_exercises.extend(exercises)
        
        # Store events
        self.exercise_events.extend(all_exercises)
        self.assignment_events.extend(all_assignments)
        
        return all_exercises, all_assignments
    
    def get_assignment_statistics(self, start_date: date = None, end_date: date = None) -> Dict:
        """Get assignment and exercise statistics"""
        
        # Filter events by date range
        exercises = self.exercise_events
        assignments = self.assignment_events
        
        if start_date:
            exercises = [e for e in exercises if e.exercise_date >= start_date]
            assignments = [a for a in assignments if a.assignment_date >= start_date]
        
        if end_date:
            exercises = [e for e in exercises if e.exercise_date <= end_date]
            assignments = [a for a in assignments if a.assignment_date <= end_date]
        
        # Calculate statistics
        total_exercises = len(exercises)
        total_assignments = len(assignments)
        
        exercise_volume = sum(e.quantity_exercised for e in exercises)
        assignment_volume = sum(a.quantity_assigned for a in assignments)
        
        total_intrinsic_value = sum(e.intrinsic_value for e in exercises)
        
        # Group by contract type
        call_exercises = [e for e in exercises if e.contract.is_call]
        put_exercises = [e for e in exercises if e.contract.is_put]
        
        return {
            'total_exercises': total_exercises,
            'total_assignments': total_assignments,
            'exercise_volume': exercise_volume,
            'assignment_volume': assignment_volume,
            'total_intrinsic_value': total_intrinsic_value,
            'call_exercises': len(call_exercises),
            'put_exercises': len(put_exercises),
            'avg_intrinsic_per_exercise': total_intrinsic_value / total_exercises if total_exercises > 0 else 0,
            'assignment_rate': total_assignments / total_exercises if total_exercises > 0 else 0
        }
    
    def get_position_summary(self) -> Dict:
        """Get summary of all tracked positions"""
        
        summary = {
            'total_contracts': len(self.positions),
            'total_positions': sum(len(positions) for positions in self.positions.values()),
            'long_positions': 0,
            'short_positions': 0,
            'call_positions': 0,
            'put_positions': 0
        }
        
        for positions in self.positions.values():
            for position in positions:
                if position.is_long:
                    summary['long_positions'] += 1
                else:
                    summary['short_positions'] += 1
                
                if position.contract.is_call:
                    summary['call_positions'] += 1
                else:
                    summary['put_positions'] += 1
        
        return summary