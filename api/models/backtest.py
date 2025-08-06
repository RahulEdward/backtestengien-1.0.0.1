# api/models/backtest.py

from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

class BacktestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class StrategyType(str, Enum):
    SMA_CROSSOVER = "sma_crossover"
    MEAN_REVERSION = "mean_reversion"
    MOMENTUM = "momentum"
    RSI_OVERSOLD = "rsi_oversold"
    BOLLINGER_BANDS = "bollinger_bands"
    MACD = "macd"
    CUSTOM = "custom"

class BacktestRequest(BaseModel):
    strategy_name: StrategyType
    symbols: List[str] = Field(..., min_items=1, max_items=50)
    start_date: datetime
    end_date: datetime
    initial_capital: float = Field(default=100000.0, gt=0, le=10000000)
    parameters: Optional[Dict[str, Any]] = None
    
    # Optional advanced settings
    commission: Optional[float] = Field(default=0.001, ge=0, le=0.1)
    slippage: Optional[float] = Field(default=0.0001, ge=0, le=0.01)
    enable_shorting: Optional[bool] = True
    position_sizing: Optional[str] = "fixed"  # fixed, kelly, risk_parity
    
    @validator('end_date')
    def end_date_after_start_date(cls, v, values):
        if 'start_date' in values and v <= values['start_date']:
            raise ValueError('end_date must be after start_date')
        return v
    
    @validator('symbols')
    def validate_symbols(cls, v):
        # Validate Indian market symbols
        indian_symbols = [s for s in v if s.endswith('.NS') or s.endswith('.BO')]
        if indian_symbols:
            # Additional validation for Indian symbols
            pass
        return v

class BacktestResponse(BaseModel):
    backtest_id: str
    status: BacktestStatus
    message: Optional[str] = ""
    progress: Optional[float] = Field(default=0, ge=0, le=100)
    estimated_time_remaining: Optional[int] = None  # seconds

class PerformanceMetrics(BaseModel):
    total_return: float
    annualized_return: float
    volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    calmar_ratio: float
    win_rate: float
    profit_factor: float
    num_trades: int
    avg_win: float
    avg_loss: float
    final_portfolio_value: float
    total_commission: float

class BacktestResult(BaseModel):
    backtest_id: str
    status: BacktestStatus
    execution_time: float  # seconds
    summary: PerformanceMetrics
    equity_curve: List[Dict[str, Any]]
    trades: List[Dict[str, Any]]
    monthly_returns: Optional[Dict[str, float]] = None
    yearly_returns: Optional[Dict[str, float]] = None
    drawdown_periods: List[Dict[str, Any]]
    
class BacktestListItem(BaseModel):
    backtest_id: str
    status: BacktestStatus
    created_at: datetime
    strategy_name: str
    symbols: List[str]
    
class BacktestListResponse(BaseModel):
    items: List[BacktestListItem]
    total: int
    skip: int
    limit: int

# ===========================
# api/models/strategy.py
# ===========================

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum

class IndicatorType(str, Enum):
    SMA = "sma"
    EMA = "ema"
    RSI = "rsi"
    MACD = "macd"
    BOLLINGER_BANDS = "bollinger_bands"
    ATR = "atr"
    STOCHASTIC = "stochastic"
    ADX = "adx"

class SignalType(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE = "close"

class StrategyParameter(BaseModel):
    name: str
    type: str  # int, float, bool, string
    default_value: Any
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: Optional[str] = None

class StrategyInfo(BaseModel):
    name: str
    display_name: str
    description: str
    category: str  # trend_following, mean_reversion, momentum, etc.
    parameters: List[StrategyParameter]
    required_indicators: List[IndicatorType]
    risk_level: str  # low, medium, high
    suitable_for: List[str]  # stocks, forex, crypto, commodities
    
class CustomStrategyRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=50)
    description: Optional[str] = None
    code: str  # Python code for strategy
    parameters: Dict[str, Any] = {}
    
class StrategySignal(BaseModel):
    timestamp: datetime
    symbol: str
    signal: SignalType
    strength: float = Field(ge=-1, le=1)  # -1 to 1
    confidence: float = Field(ge=0, le=1)  # 0 to 1
    metadata: Optional[Dict[str, Any]] = None

# ===========================
# api/services/backtest_service.py
# ===========================

import asyncio
from typing import Dict, Any, Optional
import pandas as pd
import numpy as np
from datetime import datetime
import logging
from uuid import uuid4

from backtest_genie.core.engine import BacktestEngine, BacktestConfig
from backtest_genie.strategies import get_strategy
from backtest_genie.data import YahooDataProvider, CSVDataProvider
from api.models.backtest import BacktestRequest, BacktestStatus, BacktestResult, PerformanceMetrics

logger = logging.getLogger(__name__)

class BacktestService:
    """Service for managing backtest operations"""
    
    def __init__(self):
        self.data_provider = YahooDataProvider()
        self.active_backtests = {}
        
    async def run_backtest_async(self, backtest_id: str, request: BacktestRequest, job_storage: Dict):
        """Run backtest asynchronously"""
        try:
            # Update status to running
            job_storage[backtest_id]["status"] = BacktestStatus.RUNNING
            job_storage[backtest_id]["message"] = "Loading data..."
            job_storage[backtest_id]["progress"] = 10
            
            # Load data
            data = await self._load_data(request.symbols, request.start_date, request.end_date)
            
            if data is None or data.empty:
                raise ValueError("No data available for the specified period")
            
            job_storage[backtest_id]["progress"] = 30
            job_storage[backtest_id]["message"] = "Initializing strategy..."
            
            # Initialize strategy
            strategy = get_strategy(request.strategy_name, request.parameters or {})
            
            # Configure backtest
            config = BacktestConfig(
                initial_capital=request.initial_capital,
                commission=request.commission or 0.001,
                slippage=request.slippage or 0.0001,
                enable_shorting=request.enable_shorting
            )
            
            # Create engine
            engine = BacktestEngine(config)
            
            job_storage[backtest_id]["progress"] = 50
            job_storage[backtest_id]["message"] = "Running backtest simulation..."
            
            # Run backtest
            start_time = datetime.utcnow()
            results = engine.run(
                strategy=strategy,
                data=data,
                start_date=str(request.start_date),
                end_date=str(request.end_date)
            )
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
            job_storage[backtest_id]["progress"] = 90
            job_storage[backtest_id]["message"] = "Processing results..."
            
            # Process results
            backtest_result = self._process_results(backtest_id, results, execution_time)
            
            # Update job storage
            job_storage[backtest_id]["status"] = BacktestStatus.COMPLETED
            job_storage[backtest_id]["message"] = "Backtest completed successfully"
            job_storage[backtest_id]["progress"] = 100
            job_storage[backtest_id]["results"] = backtest_result.dict()
            
            logger.info(f"Backtest {backtest_id} completed successfully")
            
        except Exception as e:
            logger.error(f"Backtest {backtest_id} failed: {str(e)}")
            job_storage[backtest_id]["status"] = BacktestStatus.FAILED
            job_storage[backtest_id]["message"] = f"Error: {str(e)}"
            job_storage[backtest_id]["progress"] = 0
    
    async def _load_data(self, symbols: list, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        """Load market data for backtesting"""
        try:
            # For single symbol backtesting
            if len(symbols) == 1:
                data = await asyncio.to_thread(
                    self.data_provider.get_data,
                    symbols[0],
                    start_date.strftime("%Y-%m-%d"),
                    end_date.strftime("%Y-%m-%d")
                )
                return data
            
            # For multiple symbols (portfolio backtesting)
            # This would require more complex data handling
            # For now, we'll focus on single symbol
            raise NotImplementedError("Multiple symbol backtesting coming soon")
            
        except Exception as e:
            logger.error(f"Error loading data: {str(e)}")
            raise
    
    def _process_results(self, backtest_id: str, results: Dict, execution_time: float) -> BacktestResult:
        """Process raw backtest results into response format"""
        summary = results["summary"]
        
        # Convert equity curve to list of dicts
        equity_curve = results["equity_curve"].reset_index()
        equity_curve["datetime"] = equity_curve["datetime"].astype(str)
        equity_curve_data = equity_curve.to_dict("records")
        
        # Convert trades DataFrame
        trades_data = []
        if not results["trades"].empty:
            trades_df = results["trades"].copy()
            trades_df["datetime"] = trades_df["datetime"].astype(str)
            trades_data = trades_df.to_dict("records")
        
        # Calculate monthly returns
        monthly_returns = self._calculate_period_returns(
            results["equity_curve"]["total_value"], "M"
        )
        
        # Calculate yearly returns
        yearly_returns = self._calculate_period_returns(
            results["equity_curve"]["total_value"], "Y"
        )
        
        # Create response
        return BacktestResult(
            backtest_id=backtest_id,
            status=BacktestStatus.COMPLETED,
            execution_time=execution_time,
            summary=PerformanceMetrics(**summary),
            equity_curve=equity_curve_data,
            trades=trades_data,
            monthly_returns=monthly_returns,
            yearly_returns=yearly_returns,
            drawdown_periods=results.get("drawdown_periods", [])
        )
    
    def _calculate_period_returns(self, equity_series: pd.Series, period: str) -> Dict[str, float]:
        """Calculate returns for specified period (M=monthly, Y=yearly)"""
        period_returns = {}
        
        # Resample to period
        resampled = equity_series.resample(period).last()
        returns = resampled.pct_change().dropna()
        
        for date, ret in returns.items():
            if period == "M":
                key = date.strftime("%Y-%m")
            else:
                key = str(date.year)
            period_returns[key] = float(ret)
        
        return period_returns

# ===========================
# api/dependencies.py
# ===========================

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional
import jwt
from datetime import datetime, timedelta

from api.services.backtest_service import BacktestService

# Security
security = HTTPBearer()

# Secret key for JWT (use environment variable in production)
SECRET_KEY = "your-secret-key-here"
ALGORITHM = "HS256"

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=24)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current user from JWT token"""
    token = credentials.credentials
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    
    # In production, fetch user from database
    return {"user_id": user_id, "email": payload.get("email")}

# Service dependencies
def get_backtest_service() -> BacktestService:
    """Get backtest service instance"""
    return BacktestService()

# ===========================
# backtest_genie/strategies/__init__.py
# ===========================

from typing import Dict, Any
from backtest_genie.strategies.base import Strategy
from backtest_genie.strategies.sma_crossover import SMACrossoverStrategy
from backtest_genie.strategies.mean_reversion import MeanReversionStrategy
from backtest_genie.strategies.momentum import MomentumStrategy

# Strategy registry
STRATEGY_REGISTRY = {
    "sma_crossover": SMACrossoverStrategy,
    "mean_reversion": MeanReversionStrategy,
    "momentum": MomentumStrategy,
}

def get_strategy(name: str, parameters: Dict[str, Any]) -> Strategy:
    """Get strategy instance by name"""
    if name not in STRATEGY_REGISTRY:
        raise ValueError(f"Unknown strategy: {name}")
    
    strategy_class = STRATEGY_REGISTRY[name]
    return strategy_class(parameters)

# ===========================
# backtest_genie/strategies/base.py
# ===========================

from abc import ABC, abstractmethod
import pandas as pd
from typing import Dict, Any, Optional

class Strategy(ABC):
    """Base class for all trading strategies"""
    
    def __init__(self, params: Dict[str, Any] = None):
        self.params = params or {}
        self.validate_parameters()
    
    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """
        Generate trading signals based on data
        
        Args:
            data: DataFrame with OHLCV data
            
        Returns:
            Series with trading signals (-1: sell, 0: hold, 1: buy)
        """
        pass
    
    @abstractmethod
    def calculate_position_size(self, signal: float, portfolio: Any, current_price: float) -> float:
        """
        Calculate position size based on signal and portfolio
        
        Args:
            signal: Trading signal strength
            portfolio: Current portfolio state
            current_price: Current asset price
            
        Returns:
            Position size (number of shares/units)
        """
        pass
    
    def validate_parameters(self):
        """Validate strategy parameters"""
        pass
    
    @property
    @abstractmethod
    def required_lookback(self) -> int:
        """Minimum number of bars required for strategy"""
        pass

# ===========================
# backtest_genie/strategies/sma_crossover.py
# ===========================

import pandas as pd
import numpy as np
from backtest_genie.strategies.base import Strategy

class SMACrossoverStrategy(Strategy):
    """Simple Moving Average Crossover Strategy"""
    
    def __init__(self, params: Dict[str, Any] = None):
        default_params = {
            "short_period": 20,
            "long_period": 50,
            "position_size_pct": 0.95  # Use 95% of available capital
        }
        if params:
            default_params.update(params)
        super().__init__(default_params)
    
    @property
    def required_lookback(self) -> int:
        return max(self.params["short_period"], self.params["long_period"]) + 1
    
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate buy/sell signals based on SMA crossover"""
        # Calculate moving averages
        short_sma = data["close"].rolling(window=self.params["short_period"]).mean()
        long_sma = data["close"].rolling(window=self.params["long_period"]).mean()
        
        # Initialize signals
        signals = pd.Series(0, index=data.index)
        
        # Generate signals
        # Buy when short SMA crosses above long SMA
        signals[(short_sma > long_sma) & (short_sma.shift(1) <= long_sma.shift(1))] = 1
        
        # Sell when short SMA crosses below long SMA
        signals[(short_sma < long_sma) & (short_sma.shift(1) >= long_sma.shift(1))] = -1
        
        # Forward fill to maintain positions
        signals = signals.replace(0, np.nan).fillna(method='ffill').fillna(0)
        
        return signals
    
    def calculate_position_size(self, signal: float, portfolio: Any, current_price: float) -> float:
        """Calculate position size based on available capital"""
        if signal == 0:
            return 0
        
        # Use percentage of available capital
        available_capital = portfolio.cash * self.params["position_size_pct"]
        
        if signal > 0:  # Buy signal
            # Calculate number of shares we can buy
            position_size = int(available_capital / current_price)
        else:  # Sell signal
            # If we have a position, sell it all
            symbol = list(portfolio.positions.keys())[0] if portfolio.positions else None
            if symbol and symbol in portfolio.positions:
                position_size = 0  # Target position is 0 (sell all)
            else:
                position_size = 0
        
        return position_size