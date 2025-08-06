"""Version information for Backtest Genie."""

__version__ = "1.0.0"
__version_info__ = (1, 0, 0)

# Build information
__build__ = "production-ready"
__release_date__ = "2024-01-01"

# Feature flags
FEATURES = {
    "derivatives_support": True,
    "options_chains": True,
    "futures_trading": True,
    "margin_calculations": True,
    "transaction_costs": True,
    "multi_leg_strategies": True,
    "greeks_calculation": True,
    "volatility_modeling": True,
    "physical_delivery": True,
    "assignment_simulation": True,
    "hft_support": True,
    "tick_processing": True,
    "market_microstructure": True,
    "execution_algorithms": True,
    "intraday_strategies": True,
    "session_management": True,
    "async_processing": True,
    "order_book_dynamics": True,
    "partial_fill_simulation": True,
    "circuit_breakers": True,
    "trading_halts": True,
    "liquidity_modeling": True,
    "market_impact_functions": True,
    "dark_pool_simulation": True,
    "block_deal_matching": True,
    "corporate_actions": True,
    "market_stress_testing": True,
    "bid_ask_spread_modeling": True,
    "order_book_reconstruction": True
}

def get_version():
    """Get version string."""
    return __version__

def get_version_info():
    """Get version info tuple."""
    return __version_info__

def get_features():
    """Get enabled features."""
    return FEATURES