"""
Trading halts and resumption logic implementation.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Set
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class HaltReason(Enum):
    """Reasons for trading halts."""
    CIRCUIT_BREAKER = "circuit_breaker"
    NEWS_PENDING = "news_pending"
    REGULATORY_ACTION = "regulatory_action"
    TECHNICAL_GLITCH = "technical_glitch"
    CORPORATE_ACTION = "corporate_action"
    VOLATILITY = "volatility"
    LIQUIDITY_CONCERN = "liquidity_concern"
    INVESTIGATION = "investigation"
    MARKET_MANIPULATION = "market_manipulation"
    SYSTEM_MAINTENANCE = "system_maintenance"


class HaltType(Enum):
    """Types of trading halts."""
    TEMPORARY = "temporary"        # Short-term halt with automatic resumption
    INDEFINITE = "indefinite"     # Halt until further notice
    SESSION_END = "session_end"   # Halt for remainder of session
    MARKET_WIDE = "market_wide"   # Affects entire market
    SECTOR_WIDE = "sector_wide"   # Affects entire sector
    STOCK_SPECIFIC = "stock_specific"  # Affects single stock


class HaltStatus(Enum):
    """Status of trading halt."""
    ACTIVE = "active"
    RESUMED = "resumed"
    EXTENDED = "extended"
    CANCELLED = "cancelled"


@dataclass
class TradingHalt:
    """Represents a trading halt."""
    symbol: str
    halt_reason: HaltReason
    halt_type: HaltType
    start_time: datetime
    expected_duration_minutes: Optional[int] = None
    expected_resume_time: Optional[datetime] = None
    actual_resume_time: Optional[datetime] = None
    status: HaltStatus = HaltStatus.ACTIVE
    halt_message: str = ""
    affected_symbols: Set[str] = field(default_factory=set)
    
    def __post_init__(self):
        if self.expected_duration_minutes and not self.expected_resume_time:
            self.expected_resume_time = self.start_time + timedelta(
                minutes=self.expected_duration_minutes
            )
        
        # Add primary symbol to affected symbols
        self.affected_symbols.add(self.symbol)
    
    def is_active(self, timestamp: datetime) -> bool:
        """Check if halt is currently active."""
        if self.status != HaltStatus.ACTIVE:
            return False
        
        if self.actual_resume_time and timestamp >= self.actual_resume_time:
            return False
        
        return True
    
    def extend_halt(self, additional_minutes: int, reason: str = ""):
        """Extend the halt duration."""
        if self.expected_resume_time:
            self.expected_resume_time += timedelta(minutes=additional_minutes)
        
        self.status = HaltStatus.EXTENDED
        if reason:
            self.halt_message += f" Extended: {reason}"
        
        logger.info(f"Extended halt for {self.symbol} by {additional_minutes} minutes")
    
    def resume_trading(self, resume_time: datetime, message: str = ""):
        """Resume trading."""
        self.actual_resume_time = resume_time
        self.status = HaltStatus.RESUMED
        if message:
            self.halt_message += f" Resumed: {message}"
        
        logger.info(f"Resumed trading for {self.symbol} at {resume_time}")


@dataclass
class HaltEvent:
    """Event related to trading halt."""
    timestamp: datetime
    event_type: str  # "halt_triggered", "halt_extended", "trading_resumed"
    halt_id: str
    symbol: str
    details: Dict = field(default_factory=dict)


class TradingHaltManager:
    """Manages trading halts and resumptions."""
    
    def __init__(self):
        self.active_halts: Dict[str, TradingHalt] = {}  # symbol -> halt
        self.halt_history: List[TradingHalt] = []
        self.halt_events: List[HaltEvent] = []
        self.sector_mappings: Dict[str, str] = {}  # symbol -> sector
        
        # Default halt durations by reason (in minutes)
        self.default_durations = {
            HaltReason.CIRCUIT_BREAKER: 15,
            HaltReason.NEWS_PENDING: 30,
            HaltReason.REGULATORY_ACTION: None,  # Indefinite
            HaltReason.TECHNICAL_GLITCH: 10,
            HaltReason.CORPORATE_ACTION: 60,
            HaltReason.VOLATILITY: 20,
            HaltReason.LIQUIDITY_CONCERN: 45,
            HaltReason.INVESTIGATION: None,  # Indefinite
            HaltReason.MARKET_MANIPULATION: None,  # Indefinite
            HaltReason.SYSTEM_MAINTENANCE: 30
        }
    
    def add_sector_mapping(self, symbol: str, sector: str):
        """Add sector mapping for a symbol."""
        self.sector_mappings[symbol] = sector
    
    def trigger_halt(self, symbol: str, halt_reason: HaltReason,
                    halt_type: HaltType = HaltType.STOCK_SPECIFIC,
                    timestamp: datetime = None,
                    duration_minutes: Optional[int] = None,
                    message: str = "") -> str:
        """Trigger a trading halt."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        # Use default duration if not specified
        if duration_minutes is None:
            duration_minutes = self.default_durations.get(halt_reason)
        
        # Generate halt ID
        halt_id = f"halt_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}"
        
        # Create halt object
        halt = TradingHalt(
            symbol=symbol,
            halt_reason=halt_reason,
            halt_type=halt_type,
            start_time=timestamp,
            expected_duration_minutes=duration_minutes,
            halt_message=message
        )
        
        # Handle different halt types
        if halt_type == HaltType.SECTOR_WIDE:
            # Find all symbols in the same sector
            sector = self.sector_mappings.get(symbol)
            if sector:
                for sym, sec in self.sector_mappings.items():
                    if sec == sector:
                        halt.affected_symbols.add(sym)
                        self.active_halts[sym] = halt
        elif halt_type == HaltType.MARKET_WIDE:
            # Halt all symbols
            for sym in self.sector_mappings.keys():
                halt.affected_symbols.add(sym)
                self.active_halts[sym] = halt
        else:
            # Stock-specific halt
            self.active_halts[symbol] = halt
        
        # Record event
        event = HaltEvent(
            timestamp=timestamp,
            event_type="halt_triggered",
            halt_id=halt_id,
            symbol=symbol,
            details={
                'reason': halt_reason.value,
                'type': halt_type.value,
                'expected_duration': duration_minutes,
                'affected_symbols': list(halt.affected_symbols)
            }
        )
        self.halt_events.append(event)
        
        logger.warning(f"Trading halt triggered for {symbol}: {halt_reason.value} "
                      f"({halt_type.value}) - Duration: {duration_minutes} minutes")
        
        return halt_id
    
    def resume_trading(self, symbol: str, timestamp: datetime = None,
                      message: str = "") -> bool:
        """Resume trading for a symbol."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if symbol not in self.active_halts:
            logger.warning(f"No active halt found for {symbol}")
            return False
        
        halt = self.active_halts[symbol]
        halt.resume_trading(timestamp, message)
        
        # Remove from active halts for all affected symbols
        symbols_to_remove = list(halt.affected_symbols)
        for sym in symbols_to_remove:
            if sym in self.active_halts:
                del self.active_halts[sym]
        
        # Move to history
        self.halt_history.append(halt)
        
        # Record event
        event = HaltEvent(
            timestamp=timestamp,
            event_type="trading_resumed",
            halt_id=f"resume_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            details={
                'resume_message': message,
                'halt_duration_minutes': (timestamp - halt.start_time).total_seconds() / 60
            }
        )
        self.halt_events.append(event)
        
        logger.info(f"Trading resumed for {symbol} at {timestamp}")
        return True
    
    def extend_halt(self, symbol: str, additional_minutes: int,
                   reason: str = "", timestamp: datetime = None) -> bool:
        """Extend an existing halt."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if symbol not in self.active_halts:
            logger.warning(f"No active halt found for {symbol}")
            return False
        
        halt = self.active_halts[symbol]
        halt.extend_halt(additional_minutes, reason)
        
        # Record event
        event = HaltEvent(
            timestamp=timestamp,
            event_type="halt_extended",
            halt_id=f"extend_{symbol}_{timestamp.strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            details={
                'additional_minutes': additional_minutes,
                'extension_reason': reason,
                'new_expected_resume': halt.expected_resume_time.isoformat() if halt.expected_resume_time else None
            }
        )
        self.halt_events.append(event)
        
        return True
    
    def is_trading_halted(self, symbol: str, timestamp: datetime = None) -> bool:
        """Check if trading is halted for a symbol."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if symbol not in self.active_halts:
            return False
        
        halt = self.active_halts[symbol]
        return halt.is_active(timestamp)
    
    def get_halt_info(self, symbol: str) -> Optional[TradingHalt]:
        """Get halt information for a symbol."""
        return self.active_halts.get(symbol)
    
    def get_active_halts(self, timestamp: datetime = None) -> List[TradingHalt]:
        """Get all currently active halts."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        active = []
        for halt in self.active_halts.values():
            if halt.is_active(timestamp):
                active.append(halt)
        
        return active
    
    def auto_resume_expired_halts(self, timestamp: datetime = None):
        """Automatically resume halts that have expired."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        symbols_to_resume = []
        
        for symbol, halt in self.active_halts.items():
            if (halt.expected_resume_time and 
                timestamp >= halt.expected_resume_time and
                halt.status == HaltStatus.ACTIVE):
                symbols_to_resume.append(symbol)
        
        # Resume expired halts
        for symbol in symbols_to_resume:
            self.resume_trading(symbol, timestamp, "Automatic resumption after halt period")
    
    def trigger_volatility_halt(self, symbol: str, price_moves: List[float],
                               timestamp: datetime = None,
                               volatility_threshold: float = 0.05) -> Optional[str]:
        """Trigger halt based on volatility analysis."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        if len(price_moves) < 5:
            return None
        
        # Calculate recent volatility
        recent_volatility = np.std(price_moves[-10:]) if len(price_moves) >= 10 else np.std(price_moves)
        
        if recent_volatility > volatility_threshold:
            message = f"High volatility detected: {recent_volatility:.4f}"
            return self.trigger_halt(
                symbol=symbol,
                halt_reason=HaltReason.VOLATILITY,
                halt_type=HaltType.TEMPORARY,
                timestamp=timestamp,
                duration_minutes=20,
                message=message
            )
        
        return None
    
    def trigger_news_halt(self, symbol: str, news_type: str = "material_news",
                         timestamp: datetime = None) -> str:
        """Trigger halt pending news announcement."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        message = f"Trading halted pending {news_type} announcement"
        
        return self.trigger_halt(
            symbol=symbol,
            halt_reason=HaltReason.NEWS_PENDING,
            halt_type=HaltType.TEMPORARY,
            timestamp=timestamp,
            duration_minutes=30,
            message=message
        )
    
    def trigger_technical_halt(self, symbol: str, issue_description: str,
                              timestamp: datetime = None) -> str:
        """Trigger halt due to technical issues."""
        
        if timestamp is None:
            timestamp = datetime.now()
        
        message = f"Technical halt: {issue_description}"
        
        return self.trigger_halt(
            symbol=symbol,
            halt_reason=HaltReason.TECHNICAL_GLITCH,
            halt_type=HaltType.TEMPORARY,
            timestamp=timestamp,
            duration_minutes=10,
            message=message
        )
    
    def get_halt_statistics(self) -> Dict[str, Union[int, float]]:
        """Get trading halt statistics."""
        
        all_halts = self.halt_history + list(self.active_halts.values())
        
        if not all_halts:
            return {}
        
        # Count by reason
        reason_counts = {}
        for halt in all_halts:
            reason = halt.halt_reason.value
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
        
        # Count by type
        type_counts = {}
        for halt in all_halts:
            halt_type = halt.halt_type.value
            type_counts[halt_type] = type_counts.get(halt_type, 0) + 1
        
        # Calculate average duration
        completed_halts = [h for h in self.halt_history if h.actual_resume_time]
        if completed_halts:
            durations = [(h.actual_resume_time - h.start_time).total_seconds() / 60 
                        for h in completed_halts]
            avg_duration = np.mean(durations)
            max_duration = np.max(durations)
            min_duration = np.min(durations)
        else:
            avg_duration = max_duration = min_duration = 0
        
        return {
            'total_halts': len(all_halts),
            'active_halts': len(self.active_halts),
            'completed_halts': len(self.halt_history),
            'average_duration_minutes': avg_duration,
            'max_duration_minutes': max_duration,
            'min_duration_minutes': min_duration,
            'reason_breakdown': reason_counts,
            'type_breakdown': type_counts,
            'symbols_affected': len(set(h.symbol for h in all_halts))
        }
    
    def export_halt_events_to_dataframe(self) -> pd.DataFrame:
        """Export halt events to DataFrame."""
        
        if not self.halt_events:
            return pd.DataFrame()
        
        data = []
        for event in self.halt_events:
            row = {
                'timestamp': event.timestamp,
                'event_type': event.event_type,
                'halt_id': event.halt_id,
                'symbol': event.symbol
            }
            row.update(event.details)
            data.append(row)
        
        return pd.DataFrame(data)
    
    def export_halts_to_dataframe(self) -> pd.DataFrame:
        """Export all halts to DataFrame."""
        
        all_halts = self.halt_history + list(self.active_halts.values())
        
        if not all_halts:
            return pd.DataFrame()
        
        data = []
        for halt in all_halts:
            duration_minutes = None
            if halt.actual_resume_time:
                duration_minutes = (halt.actual_resume_time - halt.start_time).total_seconds() / 60
            
            data.append({
                'symbol': halt.symbol,
                'halt_reason': halt.halt_reason.value,
                'halt_type': halt.halt_type.value,
                'start_time': halt.start_time,
                'expected_resume_time': halt.expected_resume_time,
                'actual_resume_time': halt.actual_resume_time,
                'duration_minutes': duration_minutes,
                'status': halt.status.value,
                'halt_message': halt.halt_message,
                'affected_symbols_count': len(halt.affected_symbols)
            })
        
        return pd.DataFrame(data)


# Example usage and testing
if __name__ == "__main__":
    # Create halt manager
    halt_manager = TradingHaltManager()
    
    # Add sector mappings
    halt_manager.add_sector_mapping("RELIANCE", "Energy")
    halt_manager.add_sector_mapping("ONGC", "Energy")
    halt_manager.add_sector_mapping("TCS", "IT")
    halt_manager.add_sector_mapping("INFY", "IT")
    halt_manager.add_sector_mapping("WIPRO", "IT")
    
    print("=== Testing Trading Halts ===")
    
    # Test stock-specific halt
    test_time = datetime.now().replace(hour=11, minute=30)
    
    halt_id = halt_manager.trigger_halt(
        symbol="RELIANCE",
        halt_reason=HaltReason.NEWS_PENDING,
        halt_type=HaltType.STOCK_SPECIFIC,
        timestamp=test_time,
        duration_minutes=30,
        message="Pending quarterly results announcement"
    )
    
    print(f"Triggered halt: {halt_id}")
    print(f"Is RELIANCE halted: {halt_manager.is_trading_halted('RELIANCE', test_time)}")
    
    # Test sector-wide halt
    sector_halt_id = halt_manager.trigger_halt(
        symbol="TCS",
        halt_reason=HaltReason.REGULATORY_ACTION,
        halt_type=HaltType.SECTOR_WIDE,
        timestamp=test_time,
        message="IT sector regulatory review"
    )
    
    print(f"Triggered sector halt: {sector_halt_id}")
    print(f"Is TCS halted: {halt_manager.is_trading_halted('TCS', test_time)}")
    print(f"Is INFY halted: {halt_manager.is_trading_halted('INFY', test_time)}")
    print(f"Is WIPRO halted: {halt_manager.is_trading_halted('WIPRO', test_time)}")
    
    # Test volatility halt
    price_moves = [0.02, -0.01, 0.03, -0.04, 0.06, -0.02, 0.08, -0.05]
    vol_halt_id = halt_manager.trigger_volatility_halt(
        symbol="SMALLCAP",
        price_moves=price_moves,
        timestamp=test_time,
        volatility_threshold=0.03
    )
    
    if vol_halt_id:
        print(f"Volatility halt triggered: {vol_halt_id}")
    
    # Test halt extension
    extended = halt_manager.extend_halt(
        symbol="RELIANCE",
        additional_minutes=15,
        reason="Additional time needed for announcement",
        timestamp=test_time + timedelta(minutes=25)
    )
    
    if extended:
        print("Successfully extended RELIANCE halt")
    
    # Test auto-resume
    future_time = test_time + timedelta(minutes=50)
    halt_manager.auto_resume_expired_halts(future_time)
    
    print(f"Is RELIANCE halted after auto-resume: {halt_manager.is_trading_halted('RELIANCE', future_time)}")
    
    # Get active halts
    active_halts = halt_manager.get_active_halts(test_time + timedelta(minutes=20))
    print(f"\nActive halts: {len(active_halts)}")
    for halt in active_halts:
        print(f"  {halt.symbol}: {halt.halt_reason.value} ({halt.halt_type.value})")
    
    # Get statistics
    print(f"\n=== Halt Statistics ===")
    stats = halt_manager.get_halt_statistics()
    for key, value in stats.items():
        if isinstance(value, dict):
            print(f"{key}:")
            for k, v in value.items():
                print(f"  {k}: {v}")
        else:
            print(f"{key}: {value}")
    
    # Export to DataFrame
    halts_df = halt_manager.export_halts_to_dataframe()
    if not halts_df.empty:
        print(f"\n=== Halt Records ===")
        print(halts_df[['symbol', 'halt_reason', 'halt_type', 'start_time', 'status']].to_string())
    
    events_df = halt_manager.export_halt_events_to_dataframe()
    if not events_df.empty:
        print(f"\n=== Halt Events ===")
        print(events_df[['timestamp', 'event_type', 'symbol']].to_string())