# backtest_genie/data/yahoo_provider.py

import yfinance as yf
import pandas as pd
from typing import Optional, List
import logging
from datetime import datetime
from backtest_genie.data.base import DataProvider

logger = logging.getLogger(__name__)

class YahooDataProvider(DataProvider):
    """Yahoo Finance data provider for historical market data"""
    
    def get_data(self, symbol: str, start_date: str, end_date: str, 
                 interval: str = "1d") -> Optional[pd.DataFrame]:
        """
        Fetch historical data from Yahoo Finance
        
        Args:
            symbol: Stock symbol (e.g., 'RELIANCE.NS' for NSE)
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            interval: Data interval (1d, 1h, 5m, etc.)
            
        Returns:
            DataFrame with OHLCV data or None if error
        """
        try:
            # Download data
            ticker = yf.Ticker(symbol)
            data = ticker.history(
                start=start_date,
                end=end_date,
                interval=interval,
                auto_adjust=True  # Adjust for splits and dividends
            )
            
            if data.empty:
                logger.warning(f"No data returned for {symbol}")
                return None
            
            # Standardize column names
            data.columns = [col.lower() for col in data.columns]
            
            # Ensure we have required columns
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            if not all(col in data.columns for col in required_cols):
                logger.error(f"Missing required columns for {symbol}")
                return None
            
            # Add symbol column
            data['symbol'] = symbol
            
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data for {symbol}: {str(e)}")
            return None
    
    def get_multiple_symbols(self, symbols: List[str], start_date: str, 
                           end_date: str) -> pd.DataFrame:
        """Fetch data for multiple symbols"""
        all_data = []
        
        for symbol in symbols:
            data = self.get_data(symbol, start_date, end_date)
            if data is not None:
                all_data.append(data)
        
        if all_data:
            return pd.concat(all_data)
        return pd.DataFrame()
    
    def validate_data(self, data: pd.DataFrame) -> bool:
        """Validate data quality"""
        if data.empty:
            return False
        
        # Check for required columns
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        if not all(col in data.columns for col in required_cols):
            return False
        
        # Check for NaN values
        if data[required_cols].isnull().any().any():
            logger.warning("Data contains NaN values")
            return False
        
        # Check for zero or negative prices
        price_cols = ['open', 'high', 'low', 'close']
        if (data[price_cols] <= 0).any().any():
            logger.warning("Data contains zero or negative prices")
            return False
        
        # Check high >= low
        if (data['high'] < data['low']).any():
            logger.warning("Data contains high < low")
            return False
        
        return True

# ===========================
# api/routers/data.py
# ===========================

from fastapi import APIRouter, HTTPException, Depends, File, UploadFile, Query
from typing import List, Optional
from datetime import datetime, timedelta
import pandas as pd
import io

from api.models.data import (
    DataRequest, DataResponse, SymbolInfo, 
    MarketDataResponse, DataUploadResponse
)
from api.dependencies import get_current_user
from backtest_genie.data import YahooDataProvider

router = APIRouter()
data_provider = YahooDataProvider()

@router.post("/fetch", response_model=DataResponse)
async def fetch_market_data(
    request: DataRequest,
    current_user: dict = Depends(get_current_user)
):
    """Fetch historical market data for specified symbols"""
    try:
        # Validate date range
        if request.end_date <= request.start_date:
            raise ValueError("End date must be after start date")
        
        # Fetch data
        data = data_provider.get_data(
            symbol=request.symbol,
            start_date=request.start_date.strftime("%Y-%m-%d"),
            end_date=request.end_date.strftime("%Y-%m-%d"),
            interval=request.interval
        )
        
        if data is None or data.empty:
            raise HTTPException(status_code=404, detail="No data found for symbol")
        
        # Convert to response format
        data_records = data.reset_index().to_dict('records')
        
        # Format dates as strings
        for record in data_records:
            if 'Date' in record:
                record['date'] = record.pop('Date').strftime("%Y-%m-%d")
        
        return DataResponse(
            symbol=request.symbol,
            start_date=request.start_date,
            end_date=request.end_date,
            data=data_records,
            count=len(data_records)
        )
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/symbols", response_model=List[SymbolInfo])
async def get_available_symbols(
    exchange: Optional[str] = Query(None, description="Filter by exchange (NSE, BSE)"),
    search: Optional[str] = Query(None, description="Search symbol or name"),
    current_user: dict = Depends(get_current_user)
):
    """Get list of available symbols"""
    # In production, this would query a database
    # For demo, return common Indian stocks
    symbols = [
        SymbolInfo(
            symbol="RELIANCE.NS",
            name="Reliance Industries Limited",
            exchange="NSE",
            sector="Energy",
            market_cap="Large Cap"
        ),
        SymbolInfo(
            symbol="TCS.NS",
            name="Tata Consultancy Services",
            exchange="NSE",
            sector="IT",
            market_cap="Large Cap"
        ),
        SymbolInfo(
            symbol="HDFCBANK.NS",
            name="HDFC Bank Limited",
            exchange="NSE",
            sector="Banking",
            market_cap="Large Cap"
        ),
        SymbolInfo(
            symbol="INFY.NS",
            name="Infosys Limited",
            exchange="NSE",
            sector="IT",
            market_cap="Large Cap"
        ),
        SymbolInfo(
            symbol="ICICIBANK.NS",
            name="ICICI Bank Limited",
            exchange="NSE",
            sector="Banking",
            market_cap="Large Cap"
        ),
    ]
    
    # Filter by exchange
    if exchange:
        symbols = [s for s in symbols if s.exchange == exchange]
    
    # Search filter
    if search:
        search_lower = search.lower()
        symbols = [
            s for s in symbols 
            if search_lower in s.symbol.lower() or search_lower in s.name.lower()
        ]
    
    return symbols

@router.post("/upload", response_model=DataUploadResponse)
async def upload_csv_data(
    file: UploadFile = File(...),
    symbol: str = Query(..., description="Symbol name for the data"),
    current_user: dict = Depends(get_current_user)
):
    """Upload custom CSV data for backtesting"""
    try:
        # Validate file type
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are allowed")
        
        # Read CSV
        contents = await file.read()
        df = pd.read_csv(io.StringIO(contents.decode('utf-8')))
        
        # Validate columns
        required_columns = ['date', 'open', 'high', 'low', 'close', 'volume']
        missing_columns = [col for col in required_columns if col not in df.columns.str.lower()]
        
        if missing_columns:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {missing_columns}"
            )
        
        # Standardize column names
        df.columns = [col.lower() for col in df.columns]
        
        # Parse dates
        df['date'] = pd.to_datetime(df['date'])
        df.set_index('date', inplace=True)
        
        # Validate data
        if df.empty:
            raise HTTPException(status_code=400, detail="CSV file is empty")
        
        # Store data (in production, save to database)
        # For now, just return summary
        
        return DataUploadResponse(
            message="Data uploaded successfully",
            symbol=symbol,
            rows=len(df),
            start_date=df.index.min(),
            end_date=df.index.max(),
            columns=list(df.columns)
        )
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/download/{symbol}")
async def download_data(
    symbol: str,
    start_date: datetime = Query(...),
    end_date: datetime = Query(...),
    format: str = Query("csv", description="Download format (csv, json)"),
    current_user: dict = Depends(get_current_user)
):
    """Download historical data in specified format"""
    try:
        # Fetch data
        data = data_provider.get_data(
            symbol=symbol,
            start_date=start_date.strftime("%Y-%m-%d"),
            end_date=end_date.strftime("%Y-%m-%d")
        )
        
        if data is None or data.empty:
            raise HTTPException(status_code=404, detail="No data found")
        
        # Convert based on format
        if format == "csv":
            csv_buffer = io.StringIO()
            data.to_csv(csv_buffer)
            content = csv_buffer.getvalue()
            media_type = "text/csv"
            filename = f"{symbol}_{start_date.date()}_{end_date.date()}.csv"
        else:  # JSON
            content = data.to_json(orient='records', date_format='iso')
            media_type = "application/json"
            filename = f"{symbol}_{start_date.date()}_{end_date.date()}.json"
        
        return {
            "content": content,
            "media_type": media_type,
            "filename": filename
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ===========================
# api/routers/strategies.py
# ===========================

from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Any
from api.models.strategy import StrategyInfo, CustomStrategyRequest, StrategyParameter
from api.dependencies import get_current_user

router = APIRouter()

# Strategy catalog
STRATEGY_CATALOG = {
    "sma_crossover": StrategyInfo(
        name="sma_crossover",
        display_name="SMA Crossover",
        description="Buy when short-term moving average crosses above long-term moving average",
        category="trend_following",
        parameters=[
            StrategyParameter(
                name="short_period",
                type="int",
                default_value=20,
                min_value=5,
                max_value=50,
                description="Period for short-term moving average"
            ),
            StrategyParameter(
                name="long_period",
                type="int",
                default_value=50,
                min_value=20,
                max_value=200,
                description="Period for long-term moving average"
            ),
        ],
        required_indicators=["sma"],
        risk_level="medium",
        suitable_for=["stocks", "forex", "crypto"]
    ),
    "mean_reversion": StrategyInfo(
        name="mean_reversion",
        display_name="Mean Reversion",
        description="Trade based on price deviations from moving average",
        category="mean_reversion",
        parameters=[
            StrategyParameter(
                name="lookback_period",
                type="int",
                default_value=20,
                min_value=10,
                max_value=100,
                description="Lookback period for calculating mean"
            ),
            StrategyParameter(
                name="entry_threshold",
                type="float",
                default_value=2.0,
                min_value=1.0,
                max_value=4.0,
                description="Standard deviations for entry signal"
            ),
        ],
        required_indicators=["sma", "bollinger_bands"],
        risk_level="medium",
        suitable_for=["stocks", "forex"]
    ),
    "momentum": StrategyInfo(
        name="momentum",
        display_name="Momentum Trading",
        description="Trade in the direction of strong price momentum",
        category="momentum",
        parameters=[
            StrategyParameter(
                name="rsi_period",
                type="int",
                default_value=14,
                min_value=5,
                max_value=30,
                description="RSI calculation period"
            ),
            StrategyParameter(
                name="rsi_overbought",
                type="float",
                default_value=70,
                min_value=60,
                max_value=90,
                description="RSI overbought threshold"
            ),
            StrategyParameter(
                name="rsi_oversold",
                type="float",
                default_value=30,
                min_value=10,
                max_value=40,
                description="RSI oversold threshold"
            ),
        ],
        required_indicators=["rsi"],
        risk_level="high",
        suitable_for=["stocks", "crypto"]
    ),
}

@router.get("/", response_model=List[StrategyInfo])
async def list_strategies(
    category: Optional[str] = None,
    risk_level: Optional[str] = None,
    current_user: dict = Depends(get_current_user)
):
    """Get list of available trading strategies"""
    strategies = list(STRATEGY_CATALOG.values())
    
    # Filter by category
    if category:
        strategies = [s for s in strategies if s.category == category]
    
    # Filter by risk level
    if risk_level:
        strategies = [s for s in strategies if s.risk_level == risk_level]
    
    return strategies

@router.get("/{strategy_name}", response_model=StrategyInfo)
async def get_strategy_details(
    strategy_name: str,
    current_user: dict = Depends(get_current_user)
):
    """Get detailed information about a specific strategy"""
    if strategy_name not in STRATEGY_CATALOG:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    return STRATEGY_CATALOG[strategy_name]

@router.post("/validate")
async def validate_strategy_parameters(
    strategy_name: str,
    parameters: Dict[str, Any],
    current_user: dict = Depends(get_current_user)
):
    """Validate strategy parameters"""
    if strategy_name not in STRATEGY_CATALOG:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    strategy_info = STRATEGY_CATALOG[strategy_name]
    errors = []
    
    # Validate each parameter
    for param_info in strategy_info.parameters:
        param_name = param_info.name
        
        if param_name not in parameters:
            continue  # Use default value
        
        value = parameters[param_name]
        
        # Type validation
        if param_info.type == "int" and not isinstance(value, int):
            errors.append(f"{param_name} must be an integer")
        elif param_info.type == "float" and not isinstance(value, (int, float)):
            errors.append(f"{param_name} must be a number")
        
        # Range validation
        if param_info.min_value is not None and value < param_info.min_value:
            errors.append(f"{param_name} must be >= {param_info.min_value}")
        if param_info.max_value is not None and value > param_info.max_value:
            errors.append(f"{param_name} must be <= {param_info.max_value}")
    
    if errors:
        return {"valid": False, "errors": errors}
    
    return {"valid": True, "message": "Parameters are valid"}