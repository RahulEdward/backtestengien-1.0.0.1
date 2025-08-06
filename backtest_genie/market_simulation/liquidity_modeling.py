"""
Liquidity modeling based on historical volume profiles and market impact functions.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time
from enum import Enum
from abc import ABC, abstractmethod
import logging
from scipy import stats
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans

logger = logging.getLogger(__name__)


class LiquidityRegime(Enum):
    """Market liquidity regimes."""
    HIGH_LIQUIDITY = "high_liquidity"
    NORMAL_LIQUIDITY = "normal_liquidity"
    LOW_LIQUIDITY = "low_liquidity"
    STRESS_LIQUIDITY = "stress_liquidity"


class MarketImpactType(Enum):
    """Types of market impact."""
    TEMPORARY = "temporary"
    PERMANENT = "permanent"
    TOTAL = "total"


@dataclass
class LiquidityMetrics:
    """Container for liquidity metrics."""
    bid_ask_spread: float
    market_depth: float
    volume_rate: float
    price_impact: float
    liquidity_score: float
    regime: LiquidityRegime
    
    def to_dict(self) -> Dict[str, Union[float, str]]:
        return {
            'bid_ask_spread': self.bid_ask_spread,
            'market_depth': self.market_depth,
            'volume_rate': self.volume_rate,
            'price_impact': self.price_impact,
            'liquidity_score': self.liquidity_score,
            'regime': self.regime.value
        }


class LiquidityModel(ABC):
    """Abstract base class for liquidity models."""
    
    @abstractmethod
    def calculate_liquidity_metrics(self, symbol: str, timestamp: datetime,
                                  current_price: float, volume: int) -> LiquidityMetrics:
        """Calculate liquidity metrics for a symbol."""
        pass
    
    @abstractmethod
    def estimate_market_impact(self, symbol: str, order_size: int,
                             side: str, timestamp: datetime) -> float:
        """Estimate market impact of an order."""
        pass


class HistoricalLiquidityModel(LiquidityModel):
    """Liquidity model based on historical volume profiles and patterns."""
    
    def __init__(self):
        self.volume_profiles: Dict[str, pd.DataFrame] = {}
        self.spread_models: Dict[str, Dict] = {}
        self.impact_parameters: Dict[str, Dict] = {}
        self.liquidity_regimes: Dict[str, LiquidityRegime] = {}
        
        # Default parameters
        self.default_spread_params = {
            'base_spread_bps': 5.0,  # 5 basis points
            'volume_elasticity': -0.3,
            'volatility_sensitivity': 0.5,
            'time_of_day_factor': 1.0
        }
        
        self.default_impact_params = {
            'temporary_impact_coeff': 0.1,
            'permanent_impact_coeff': 0.05,
            'volume_participation_threshold': 0.1,
            'liquidity_adjustment': 1.0
        }
    
    def add_historical_data(self, symbol: str, historical_data: pd.DataFrame):
        """Add historical data for liquidity modeling."""
        
        # Calculate volume profile
        volume_profile = self._calculate_volume_profile(historical_data)
        self.volume_profiles[symbol] = volume_profile
        
        # Fit spread model
        spread_params = self._fit_spread_model(historical_data)
        self.spread_models[symbol] = spread_params
        
        # Calculate impact parameters
        impact_params = self._calculate_impact_parameters(historical_data)
        self.impact_parameters[symbol] = impact_params
        
        logger.info(f"Added historical liquidity data for {symbol}")
    
    def _calculate_volume_profile(self, data: pd.DataFrame) -> pd.DataFrame:
        """Calculate intraday volume profile."""
        
        if 'timestamp' not in data.columns:
            data = data.reset_index()
        
        # Extract time components
        data['hour'] = pd.to_datetime(data['timestamp']).dt.hour
        data['minute'] = pd.to_datetime(data['timestamp']).dt.minute
        data['time_bucket'] = data['hour'] * 60 + data['minute']
        
        # Calculate volume statistics by time bucket
        volume_profile = data.groupby('time_bucket').agg({
            'volume': ['mean', 'std', 'median', 'count'],
            'high': 'mean',
            'low': 'mean',
            'close': 'mean'
        }).round(2)
        
        volume_profile.columns = ['avg_volume', 'volume_std', 'median_volume', 
                                'sample_count', 'avg_high', 'avg_low', 'avg_price']
        
        # Calculate relative volume (normalized to daily average)
        daily_avg_volume = data['volume'].mean()
        volume_profile['relative_volume'] = volume_profile['avg_volume'] / daily_avg_volume
        
        # Calculate liquidity score
        volume_profile['liquidity_score'] = (
            volume_profile['relative_volume'] * 0.6 +
            (1 / (volume_profile['volume_std'] / volume_profile['avg_volume'] + 0.01)) * 0.4
        )
        
        return volume_profile
    
    def _fit_spread_model(self, data: pd.DataFrame) -> Dict:
        """Fit bid-ask spread model."""
        
        if 'bid' in data.columns and 'ask' in data.columns:
            # Calculate actual spreads
            data['spread'] = data['ask'] - data['bid']
            data['spread_bps'] = (data['spread'] / data['close']) * 10000
            
            # Calculate volatility
            data['returns'] = data['close'].pct_change()
            data['volatility'] = data['returns'].rolling(20).std() * np.sqrt(252)
            
            # Fit spread model
            valid_data = data.dropna()
            
            if len(valid_data) > 50:
                # Simple linear regression for spread prediction
                X = valid_data[['volume', 'volatility']].values
                y = valid_data['spread_bps'].values
                
                # Normalize features
                scaler = StandardScaler()
                X_scaled = scaler.fit_transform(X)
                
                # Fit linear model
                coeffs = np.linalg.lstsq(X_scaled, y, rcond=None)[0]
                
                return {
                    'base_spread_bps': np.mean(y),
                    'volume_coeff': coeffs[0],
                    'volatility_coeff': coeffs[1],
                    'scaler_mean': scaler.mean_,
                    'scaler_scale': scaler.scale_
                }
        
        # Return default parameters if fitting fails
        return self.default_spread_params.copy()
    
    def _calculate_impact_parameters(self, data: pd.DataFrame) -> Dict:
        """Calculate market impact parameters."""
        
        if len(data) < 100:
            return self.default_impact_params.copy()
        
        # Calculate price impact metrics
        data['returns'] = data['close'].pct_change()
        data['volume_normalized'] = data['volume'] / data['volume'].rolling(20).mean()
        
        # Estimate temporary impact (mean reversion component)
        data['price_change'] = data['close'].pct_change()
        data['next_price_change'] = data['price_change'].shift(-1)
        
        # Calculate correlation between volume and price impact
        valid_data = data.dropna()
        
        if len(valid_data) > 50:
            volume_impact_corr = np.corrcoef(
                valid_data['volume_normalized'], 
                np.abs(valid_data['price_change'])
            )[0, 1]
            
            # Estimate impact coefficients
            temp_impact_coeff = max(0.05, min(0.5, abs(volume_impact_corr) * 0.2))
            perm_impact_coeff = temp_impact_coeff * 0.3
            
            return {
                'temporary_impact_coeff': temp_impact_coeff,
                'permanent_impact_coeff': perm_impact_coeff,
                'volume_participation_threshold': 0.1,
                'liquidity_adjustment': 1.0,
                'volume_impact_correlation': volume_impact_corr
            }
        
        return self.default_impact_params.copy()
    
    def calculate_liquidity_metrics(self, symbol: str, timestamp: datetime,
                                  current_price: float, volume: int) -> LiquidityMetrics:
        """Calculate comprehensive liquidity metrics."""
        
        # Get time bucket
        time_bucket = timestamp.hour * 60 + timestamp.minute
        
        # Get volume profile
        volume_profile = self.volume_profiles.get(symbol)
        if volume_profile is not None and time_bucket in volume_profile.index:
            profile_row = volume_profile.loc[time_bucket]
            expected_volume = profile_row['avg_volume']
            relative_volume = volume / max(expected_volume, 1)
            base_liquidity_score = profile_row['liquidity_score']
        else:
            relative_volume = 1.0
            base_liquidity_score = 0.5
        
        # Calculate bid-ask spread
        spread_params = self.spread_models.get(symbol, self.default_spread_params)
        
        # Estimate current volatility (simplified)
        volatility_estimate = 0.02  # 2% daily volatility assumption
        
        # Calculate spread
        base_spread_bps = spread_params['base_spread_bps']
        volume_adjustment = spread_params.get('volume_elasticity', -0.3) * np.log(max(relative_volume, 0.1))
        volatility_adjustment = spread_params.get('volatility_sensitivity', 0.5) * volatility_estimate * 100
        
        bid_ask_spread_bps = max(1.0, base_spread_bps + volume_adjustment + volatility_adjustment)
        bid_ask_spread = (bid_ask_spread_bps / 10000) * current_price
        
        # Calculate market depth (simplified)
        market_depth = max(1000, expected_volume * 0.1) if volume_profile is not None else 5000
        
        # Calculate volume rate
        volume_rate = relative_volume
        
        # Calculate price impact
        impact_params = self.impact_parameters.get(symbol, self.default_impact_params)
        price_impact = impact_params['temporary_impact_coeff'] * np.sqrt(volume / max(market_depth, 1))
        
        # Calculate overall liquidity score
        liquidity_score = (
            (1 / (bid_ask_spread_bps / 10)) * 0.3 +
            (market_depth / 10000) * 0.3 +
            min(volume_rate, 2.0) * 0.2 +
            base_liquidity_score * 0.2
        )
        
        # Determine liquidity regime
        if liquidity_score > 0.8:
            regime = LiquidityRegime.HIGH_LIQUIDITY
        elif liquidity_score > 0.5:
            regime = LiquidityRegime.NORMAL_LIQUIDITY
        elif liquidity_score > 0.3:
            regime = LiquidityRegime.LOW_LIQUIDITY
        else:
            regime = LiquidityRegime.STRESS_LIQUIDITY
        
        return LiquidityMetrics(
            bid_ask_spread=bid_ask_spread,
            market_depth=market_depth,
            volume_rate=volume_rate,
            price_impact=price_impact,
            liquidity_score=liquidity_score,
            regime=regime
        )
    
    def estimate_market_impact(self, symbol: str, order_size: int,
                             side: str, timestamp: datetime) -> float:
        """Estimate market impact of an order."""
        
        impact_params = self.impact_parameters.get(symbol, self.default_impact_params)
        
        # Get current liquidity metrics
        current_price = 1000.0  # Placeholder - would get from market data
        volume = 10000  # Placeholder - would get from market data
        
        liquidity_metrics = self.calculate_liquidity_metrics(
            symbol, timestamp, current_price, volume
        )
        
        # Calculate participation rate
        participation_rate = order_size / max(liquidity_metrics.market_depth, 1)
        
        # Temporary impact
        temp_impact = (
            impact_params['temporary_impact_coeff'] * 
            np.sqrt(participation_rate) *
            (2.0 if liquidity_metrics.regime == LiquidityRegime.STRESS_LIQUIDITY else 1.0)
        )
        
        # Permanent impact
        perm_impact = (
            impact_params['permanent_impact_coeff'] * 
            participation_rate *
            (1.5 if liquidity_metrics.regime in [LiquidityRegime.LOW_LIQUIDITY, 
                                                LiquidityRegime.STRESS_LIQUIDITY] else 1.0)
        )
        
        # Total impact
        total_impact = temp_impact + perm_impact
        
        # Apply side multiplier (buying pushes price up, selling pushes down)
        side_multiplier = 1.0 if side.lower() in ['buy', 'long'] else -1.0
        
        return total_impact * side_multiplier


class MarketImpactFunction:
    """Advanced market impact function with multiple models."""
    
    def __init__(self):
        self.impact_models = {
            'linear': self._linear_impact,
            'square_root': self._square_root_impact,
            'almgren_chriss': self._almgren_chriss_impact,
            'adaptive': self._adaptive_impact
        }
        
        self.model_parameters = {
            'linear': {'alpha': 0.1},
            'square_root': {'alpha': 0.1, 'beta': 0.5},
            'almgren_chriss': {'sigma': 0.02, 'gamma': 1e-6, 'eta': 1e-5},
            'adaptive': {'base_alpha': 0.1, 'volatility_scaling': 0.5}
        }
    
    def _linear_impact(self, order_size: float, avg_volume: float, 
                      volatility: float, params: Dict) -> float:
        """Linear market impact model."""
        participation_rate = order_size / avg_volume
        return params['alpha'] * participation_rate * volatility
    
    def _square_root_impact(self, order_size: float, avg_volume: float,
                           volatility: float, params: Dict) -> float:
        """Square root market impact model."""
        participation_rate = order_size / avg_volume
        return params['alpha'] * np.sqrt(participation_rate) * volatility
    
    def _almgren_chriss_impact(self, order_size: float, avg_volume: float,
                              volatility: float, params: Dict) -> float:
        """Almgren-Chriss market impact model."""
        # Simplified version of Almgren-Chriss model
        sigma = params['sigma']  # Volatility
        gamma = params['gamma']  # Temporary impact parameter
        eta = params['eta']      # Permanent impact parameter
        
        # Temporary impact
        temp_impact = gamma * (order_size / avg_volume)
        
        # Permanent impact
        perm_impact = eta * (order_size / avg_volume) * sigma
        
        return temp_impact + perm_impact
    
    def _adaptive_impact(self, order_size: float, avg_volume: float,
                        volatility: float, params: Dict) -> float:
        """Adaptive impact model that adjusts based on market conditions."""
        base_alpha = params['base_alpha']
        vol_scaling = params['volatility_scaling']
        
        # Adjust alpha based on volatility
        adjusted_alpha = base_alpha * (1 + vol_scaling * volatility)
        
        participation_rate = order_size / avg_volume
        
        # Use square root for small orders, linear for large orders
        if participation_rate < 0.05:
            return adjusted_alpha * np.sqrt(participation_rate) * volatility
        else:
            return adjusted_alpha * participation_rate * volatility
    
    def calculate_impact(self, model_name: str, order_size: float,
                        avg_volume: float, volatility: float) -> float:
        """Calculate market impact using specified model."""
        
        if model_name not in self.impact_models:
            raise ValueError(f"Unknown impact model: {model_name}")
        
        impact_func = self.impact_models[model_name]
        params = self.model_parameters[model_name]
        
        return impact_func(order_size, avg_volume, volatility, params)


class BidAskSpreadModel:
    """Model for bid-ask spread dynamics."""
    
    def __init__(self):
        self.spread_components = {
            'order_processing': 0.0001,  # 1 bps
            'inventory_holding': 0.0002,  # 2 bps
            'adverse_selection': 0.0003,  # 3 bps
            'competition': -0.0001       # -1 bps (reduces spread)
        }
        
        self.time_of_day_factors = self._create_time_factors()
    
    def _create_time_factors(self) -> Dict[int, float]:
        """Create time-of-day factors for spread."""
        factors = {}
        
        # Higher spreads at market open and close
        for hour in range(24):
            if hour == 9:  # Market open
                factors[hour] = 1.5
            elif hour in [10, 11]:  # Morning session
                factors[hour] = 1.0
            elif hour in [12, 13]:  # Lunch time
                factors[hour] = 1.2
            elif hour in [14, 15]:  # Afternoon session
                factors[hour] = 1.0
            elif hour == 15:  # Market close
                factors[hour] = 1.3
            else:  # After hours
                factors[hour] = 2.0
        
        return factors
    
    def calculate_spread(self, symbol: str, current_price: float,
                        volume: float, volatility: float,
                        timestamp: datetime) -> float:
        """Calculate bid-ask spread."""
        
        # Base spread components
        base_spread = sum(self.spread_components.values())
        
        # Volatility adjustment
        vol_adjustment = volatility * 0.5
        
        # Volume adjustment (higher volume = lower spread)
        volume_adjustment = -0.0001 * np.log(max(volume / 1000, 1))
        
        # Time of day adjustment
        hour = timestamp.hour
        time_factor = self.time_of_day_factors.get(hour, 1.0)
        
        # Calculate total spread
        total_spread_pct = (base_spread + vol_adjustment + volume_adjustment) * time_factor
        
        # Convert to absolute spread
        spread = current_price * max(total_spread_pct, 0.0001)  # Minimum 1 bps
        
        return spread
    
    def get_bid_ask_prices(self, symbol: str, mid_price: float,
                          volume: float, volatility: float,
                          timestamp: datetime) -> Tuple[float, float]:
        """Get bid and ask prices."""
        
        spread = self.calculate_spread(symbol, mid_price, volume, volatility, timestamp)
        half_spread = spread / 2
        
        bid_price = mid_price - half_spread
        ask_price = mid_price + half_spread
        
        return bid_price, ask_price


class VolumeProfileModel:
    """Model for intraday volume patterns."""
    
    def __init__(self):
        self.volume_patterns = {}
        self.seasonal_adjustments = {}
    
    def fit_volume_pattern(self, symbol: str, historical_data: pd.DataFrame):
        """Fit volume pattern from historical data."""
        
        # Extract time features
        historical_data['hour'] = pd.to_datetime(historical_data.index).hour
        historical_data['minute'] = pd.to_datetime(historical_data.index).minute
        historical_data['time_bucket'] = historical_data['hour'] * 60 + historical_data['minute']
        historical_data['day_of_week'] = pd.to_datetime(historical_data.index).dayofweek
        
        # Calculate average volume by time bucket
        volume_by_time = historical_data.groupby('time_bucket')['volume'].agg([
            'mean', 'std', 'median', 'count'
        ])
        
        # Normalize to percentage of daily volume
        daily_volumes = historical_data.groupby(historical_data.index.date)['volume'].sum()
        avg_daily_volume = daily_volumes.mean()
        
        volume_by_time['pct_of_daily'] = volume_by_time['mean'] / avg_daily_volume * 100
        
        # Fit seasonal patterns
        seasonal_pattern = historical_data.groupby('day_of_week')['volume'].mean()
        seasonal_pattern = seasonal_pattern / seasonal_pattern.mean()
        
        self.volume_patterns[symbol] = volume_by_time
        self.seasonal_adjustments[symbol] = seasonal_pattern
        
        logger.info(f"Fitted volume pattern for {symbol}")
    
    def predict_volume(self, symbol: str, timestamp: datetime,
                      base_daily_volume: float = None) -> float:
        """Predict expected volume at given time."""
        
        if symbol not in self.volume_patterns:
            # Return default pattern if no historical data
            return self._default_volume_pattern(timestamp, base_daily_volume)
        
        time_bucket = timestamp.hour * 60 + timestamp.minute
        day_of_week = timestamp.weekday()
        
        volume_pattern = self.volume_patterns[symbol]
        seasonal_adj = self.seasonal_adjustments[symbol]
        
        # Get base volume for time bucket
        if time_bucket in volume_pattern.index:
            base_volume = volume_pattern.loc[time_bucket, 'mean']
        else:
            # Interpolate if exact time bucket not available
            nearby_buckets = volume_pattern.index[
                np.abs(volume_pattern.index - time_bucket) <= 30
            ]
            if len(nearby_buckets) > 0:
                base_volume = volume_pattern.loc[nearby_buckets, 'mean'].mean()
            else:
                base_volume = volume_pattern['mean'].mean()
        
        # Apply seasonal adjustment
        seasonal_factor = seasonal_adj.iloc[day_of_week] if day_of_week < len(seasonal_adj) else 1.0
        
        predicted_volume = base_volume * seasonal_factor
        
        return max(predicted_volume, 100)  # Minimum volume
    
    def _default_volume_pattern(self, timestamp: datetime,
                               base_daily_volume: float = None) -> float:
        """Default volume pattern when no historical data available."""
        
        if base_daily_volume is None:
            base_daily_volume = 100000  # Default daily volume
        
        hour = timestamp.hour
        
        # U-shaped intraday pattern
        if hour == 9:  # Market open
            factor = 0.15
        elif hour in [10, 11]:
            factor = 0.08
        elif hour in [12, 13]:
            factor = 0.06
        elif hour in [14]:
            factor = 0.08
        elif hour == 15:  # Market close
            factor = 0.12
        else:
            factor = 0.02
        
        return base_daily_volume * factor


# Example usage and testing
if __name__ == "__main__":
    # Create liquidity model
    liquidity_model = HistoricalLiquidityModel()
    
    # Generate sample historical data
    dates = pd.date_range('2023-01-01', '2023-12-31', freq='1min')
    dates = dates[(dates.hour >= 9) & (dates.hour <= 15)]  # Trading hours only
    
    np.random.seed(42)
    sample_data = pd.DataFrame({
        'timestamp': dates,
        'open': 2500 + np.random.normal(0, 10, len(dates)),
        'high': 2500 + np.random.normal(5, 10, len(dates)),
        'low': 2500 + np.random.normal(-5, 10, len(dates)),
        'close': 2500 + np.random.normal(0, 10, len(dates)),
        'volume': np.random.lognormal(8, 1, len(dates)).astype(int),
        'bid': 2500 + np.random.normal(-0.5, 10, len(dates)),
        'ask': 2500 + np.random.normal(0.5, 10, len(dates))
    })
    
    # Add historical data
    liquidity_model.add_historical_data("RELIANCE", sample_data)
    
    # Test liquidity metrics calculation
    test_time = datetime.now().replace(hour=11, minute=30)
    metrics = liquidity_model.calculate_liquidity_metrics(
        "RELIANCE", test_time, 2500.0, 5000
    )
    
    print("=== Liquidity Metrics ===")
    for key, value in metrics.to_dict().items():
        print(f"{key}: {value}")
    
    # Test market impact estimation
    impact = liquidity_model.estimate_market_impact(
        "RELIANCE", 10000, "buy", test_time
    )
    print(f"\nMarket Impact for 10,000 share buy order: {impact:.4f}")
    
    # Test market impact function
    print(f"\n=== Market Impact Models ===")
    impact_func = MarketImpactFunction()
    
    models = ['linear', 'square_root', 'almgren_chriss', 'adaptive']
    for model in models:
        impact = impact_func.calculate_impact(model, 10000, 50000, 0.02)
        print(f"{model}: {impact:.4f}")
    
    # Test bid-ask spread model
    print(f"\n=== Bid-Ask Spread Model ===")
    spread_model = BidAskSpreadModel()
    
    spread = spread_model.calculate_spread("RELIANCE", 2500.0, 5000, 0.02, test_time)
    bid, ask = spread_model.get_bid_ask_prices("RELIANCE", 2500.0, 5000, 0.02, test_time)
    
    print(f"Spread: {spread:.4f}")
    print(f"Bid: {bid:.2f}, Ask: {ask:.2f}")
    
    # Test volume profile model
    print(f"\n=== Volume Profile Model ===")
    volume_model = VolumeProfileModel()
    volume_model.fit_volume_pattern("RELIANCE", sample_data.set_index('timestamp'))
    
    predicted_volume = volume_model.predict_volume("RELIANCE", test_time, 1000000)
    print(f"Predicted volume at {test_time.strftime('%H:%M')}: {predicted_volume:.0f}")
    
    # Test different times
    test_times = [
        test_time.replace(hour=9, minute=30),   # Market open
        test_time.replace(hour=12, minute=0),   # Lunch time
        test_time.replace(hour=15, minute=0),   # Market close
    ]
    
    for t in test_times:
        vol = volume_model.predict_volume("RELIANCE", t, 1000000)
        print(f"Volume at {t.strftime('%H:%M')}: {vol:.0f}")