# backtest_genie/brokers/zerodha.py

import asyncio
import aiohttp
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import logging
import hashlib
import hmac
import json
from urllib.parse import urlencode

from .base import (
    BaseBroker, BrokerConfig, OrderStatus, OrderType, OrderSide, 
    ProductType, ExchangeType, Instrument, Quote, OrderResponse, 
    Position, Portfolio
)

logger = logging.getLogger(__name__)


class ZerodhaBroker(BaseBroker):
    """Zerodha Kite Connect API implementation"""
    
    def __init__(self, config: BrokerConfig):
        super().__init__(config)
        self.base_url = "https://api.kite.trade"
        self.session = None
        self.request_token = None
        
        # Zerodha specific mappings
        self.order_type_map = {
            OrderType.MARKET: "MARKET",
            OrderType.LIMIT: "LIMIT",
            OrderType.STOP_LOSS: "SL",
            OrderType.STOP_LOSS_MARKET: "SL-M"
        }
        
        self.product_map = {
            ProductType.CNC: "CNC",
            ProductType.MIS: "MIS", 
            ProductType.NRML: "NRML",
            ProductType.CO: "CO",
            ProductType.BO: "BO"
        }
        
        self.exchange_map = {
            ExchangeType.NSE: "NSE",
            ExchangeType.BSE: "BSE",
            ExchangeType.NFO: "NFO",
            ExchangeType.BFO: "BFO",
            ExchangeType.CDS: "CDS",
            ExchangeType.MCX: "MCX"
        }
    
    async def connect(self) -> bool:
        """Connect to Zerodha Kite API"""
        try:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.config.timeout)
            )
            
            # If we have access token, validate it
            if self.config.access_token:
                profile = await self._make_request("GET", "/user/profile")
                if profile:
                    self.is_connected = True
                    logger.info(f"Connected to Zerodha as {profile.get('user_name', 'Unknown')}")
                    return True
            
            # Otherwise, need to authenticate
            return await self.authenticate()
            
        except Exception as e:
            logger.error(f"Failed to connect to Zerodha: {e}")
            return False
    
    async def disconnect(self) -> bool:
        """Disconnect from Zerodha API"""
        try:
            if self.session:
                await self.session.close()
                self.session = None
            
            self.is_connected = False
            logger.info("Disconnected from Zerodha")
            return True
            
        except Exception as e:
            logger.error(f"Error disconnecting from Zerodha: {e}")
            return False
    
    async def authenticate(self) -> bool:
        """Authenticate with Zerodha"""
        try:
            if not self.config.access_token:
                logger.error("Access token required for Zerodha authentication")
                return False
            
            # Validate access token
            profile = await self._make_request("GET", "/user/profile")
            if profile:
                self.is_connected = True
                logger.info("Successfully authenticated with Zerodha")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Zerodha authentication failed: {e}")
            return False
    
    async def _make_request(self, method: str, endpoint: str, 
                          params: Optional[Dict] = None,
                          data: Optional[Dict] = None) -> Optional[Dict]:
        """Make authenticated request to Zerodha API"""
        await self._rate_limit_check()
        
        if not self.session:
            raise Exception("Not connected to Zerodha")
        
        url = f"{self.base_url}{endpoint}"
        headers = {
            "Authorization": f"token {self.config.api_key}:{self.config.access_token}",
            "X-Kite-Version": "3"
        }
        
        try:
            for attempt in range(self.config.max_retries):
                async with self.session.request(
                    method, url, headers=headers, params=params, data=data
                ) as response:
                    
                    if response.status == 200:
                        result = await response.json()
                        if result.get("status") == "success":
                            return result.get("data")
                        else:
                            logger.error(f"Zerodha API error: {result.get('message', 'Unknown error')}")
                            return None
                    
                    elif response.status == 429:  # Rate limited
                        wait_time = 2 ** attempt
                        logger.warning(f"Rate limited, waiting {wait_time}s")
                        await asyncio.sleep(wait_time)
                        continue
                    
                    else:
                        error_text = await response.text()
                        logger.error(f"Zerodha API error {response.status}: {error_text}")
                        
                        if attempt < self.config.max_retries - 1:
                            await asyncio.sleep(self.config.retry_delay)
                            continue
                        
                        return None
            
        except Exception as e:
            logger.error(f"Request to Zerodha failed: {e}")
            return None
    
    async def get_instruments(self, exchange: Optional[ExchangeType] = None) -> List[Instrument]:
        """Get list of tradeable instruments"""
        try:
            if exchange:
                endpoint = f"/instruments/{self.exchange_map[exchange]}"
            else:
                endpoint = "/instruments"
            
            # Zerodha returns CSV data for instruments
            url = f"{self.base_url}{endpoint}"
            headers = {
                "Authorization": f"token {self.config.api_key}:{self.config.access_token}"
            }
            
            async with self.session.get(url, headers=headers) as response:
                if response.status == 200:
                    csv_data = await response.text()
                    
                    # Parse CSV data
                    lines = csv_data.strip().split('\n')
                    headers = lines[0].split(',')
                    
                    instruments = []
                    for line in lines[1:]:
                        values = line.split(',')
                        if len(values) >= len(headers):
                            instrument_data = dict(zip(headers, values))
                            
                            # Parse expiry date
                            expiry = None
                            if instrument_data.get('expiry'):
                                try:
                                    expiry = datetime.strptime(instrument_data['expiry'], '%Y-%m-%d')
                                except:
                                    pass
                            
                            instrument = Instrument(
                                symbol=instrument_data.get('name', ''),
                                exchange=ExchangeType(instrument_data.get('exchange', '').lower()),
                                instrument_token=instrument_data.get('instrument_token'),
                                tradingsymbol=instrument_data.get('tradingsymbol'),
                                name=instrument_data.get('name'),
                                expiry=expiry,
                                strike=float(instrument_data.get('strike', 0)) if instrument_data.get('strike') else None,
                                instrument_type=instrument_data.get('instrument_type'),
                                segment=instrument_data.get('segment'),
                                lot_size=int(instrument_data.get('lot_size', 1)),
                                tick_size=float(instrument_data.get('tick_size', 0.01))
                            )
                            instruments.append(instrument)
                    
                    logger.info(f"Retrieved {len(instruments)} instruments from Zerodha")
                    return instruments
            
            return []
            
        except Exception as e:
            logger.error(f"Failed to get instruments from Zerodha: {e}")
            return []
    
    async def get_quote(self, symbol: str, exchange: ExchangeType) -> Quote:
        """Get real-time quote for symbol"""
        try:
            instrument_key = f"{self.exchange_map[exchange]}:{symbol}"
            result = await self._make_request("GET", "/quote", params={"i": instrument_key})
            
            if result and instrument_key in result:
                quote_data = result[instrument_key]
                
                return Quote(
                    symbol=symbol,
                    timestamp=datetime.now(),
                    last_price=quote_data.get('last_price', 0),
                    bid_price=quote_data.get('depth', {}).get('buy', [{}])[0].get('price'),
                    ask_price=quote_data.get('depth', {}).get('sell', [{}])[0].get('price'),
                    bid_quantity=quote_data.get('depth', {}).get('buy', [{}])[0].get('quantity'),
                    ask_quantity=quote_data.get('depth', {}).get('sell', [{}])[0].get('quantity'),
                    volume=quote_data.get('volume', 0),
                    open_price=quote_data.get('ohlc', {}).get('open'),
                    high_price=quote_data.get('ohlc', {}).get('high'),
                    low_price=quote_data.get('ohlc', {}).get('low'),
                    close_price=quote_data.get('ohlc', {}).get('close'),
                    change=quote_data.get('net_change'),
                    change_percent=quote_data.get('net_change') / quote_data.get('ohlc', {}).get('close', 1) * 100 if quote_data.get('net_change') else None
                )
            
            raise Exception(f"No quote data for {symbol}")
            
        except Exception as e:
            logger.error(f"Failed to get quote for {symbol}: {e}")
            raise
    
    async def get_quotes(self, symbols: List[str], exchange: ExchangeType) -> Dict[str, Quote]:
        """Get real-time quotes for multiple symbols"""
        try:
            instrument_keys = [f"{self.exchange_map[exchange]}:{symbol}" for symbol in symbols]
            result = await self._make_request("GET", "/quote", params={"i": instrument_keys})
            
            quotes = {}
            if result:
                for symbol in symbols:
                    instrument_key = f"{self.exchange_map[exchange]}:{symbol}"
                    if instrument_key in result:
                        quote_data = result[instrument_key]
                        
                        quotes[symbol] = Quote(
                            symbol=symbol,
                            timestamp=datetime.now(),
                            last_price=quote_data.get('last_price', 0),
                            bid_price=quote_data.get('depth', {}).get('buy', [{}])[0].get('price'),
                            ask_price=quote_data.get('depth', {}).get('sell', [{}])[0].get('price'),
                            volume=quote_data.get('volume', 0),
                            open_price=quote_data.get('ohlc', {}).get('open'),
                            high_price=quote_data.get('ohlc', {}).get('high'),
                            low_price=quote_data.get('ohlc', {}).get('low'),
                            close_price=quote_data.get('ohlc', {}).get('close')
                        )
            
            return quotes
            
        except Exception as e:
            logger.error(f"Failed to get quotes: {e}")
            return {}
    
    async def place_order(self, symbol: str, exchange: ExchangeType,
                         side: OrderSide, quantity: int, order_type: OrderType,
                         price: Optional[float] = None,
                         trigger_price: Optional[float] = None,
                         product: ProductType = ProductType.MIS,
                         validity: str = "DAY",
                         disclosed_quantity: int = 0,
                         tag: Optional[str] = None) -> OrderResponse:
        """Place an order"""
        try:
            # Validate order first
            validation = await self.validate_order(symbol, exchange, side, quantity, order_type, price)
            if not validation['valid']:
                return OrderResponse(
                    order_id="",
                    status=OrderStatus.REJECTED,
                    message=f"Validation failed: {', '.join(validation['errors'])}"
                )
            
            # Prepare order data
            order_data = {
                "tradingsymbol": symbol,
                "exchange": self.exchange_map[exchange],
                "transaction_type": side.value.upper(),
                "quantity": str(quantity),
                "order_type": self.order_type_map[order_type],
                "product": self.product_map[product],
                "validity": validity
            }
            
            if price:
                order_data["price"] = str(price)
            
            if trigger_price:
                order_data["trigger_price"] = str(trigger_price)
            
            if disclosed_quantity > 0:
                order_data["disclosed_quantity"] = str(disclosed_quantity)
            
            if tag:
                order_data["tag"] = tag
            
            # Place order
            result = await self._make_request("POST", "/orders/regular", data=order_data)
            
            if result and "order_id" in result:
                order_id = result["order_id"]
                
                # Trigger callback
                await self._trigger_callback('order_update', {
                    'order_id': order_id,
                    'status': OrderStatus.PENDING,
                    'symbol': symbol,
                    'side': side,
                    'quantity': quantity,
                    'order_type': order_type
                })
                
                return OrderResponse(
                    order_id=order_id,
                    status=OrderStatus.PENDING,
                    message="Order placed successfully"
                )
            
            return OrderResponse(
                order_id="",
                status=OrderStatus.REJECTED,
                message="Failed to place order"
            )
            
        except Exception as e:
            logger.error(f"Failed to place order: {e}")
            return OrderResponse(
                order_id="",
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def modify_order(self, order_id: str, quantity: Optional[int] = None,
                          price: Optional[float] = None,
                          trigger_price: Optional[float] = None,
                          order_type: Optional[OrderType] = None) -> OrderResponse:
        """Modify an existing order"""
        try:
            modify_data = {}
            
            if quantity is not None:
                modify_data["quantity"] = str(quantity)
            
            if price is not None:
                modify_data["price"] = str(price)
            
            if trigger_price is not None:
                modify_data["trigger_price"] = str(trigger_price)
            
            if order_type is not None:
                modify_data["order_type"] = self.order_type_map[order_type]
            
            result = await self._make_request("PUT", f"/orders/regular/{order_id}", data=modify_data)
            
            if result and "order_id" in result:
                return OrderResponse(
                    order_id=result["order_id"],
                    status=OrderStatus.PENDING,
                    message="Order modified successfully"
                )
            
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Failed to modify order"
            )
            
        except Exception as e:
            logger.error(f"Failed to modify order {order_id}: {e}")
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def cancel_order(self, order_id: str) -> OrderResponse:
        """Cancel an order"""
        try:
            result = await self._make_request("DELETE", f"/orders/regular/{order_id}")
            
            if result and "order_id" in result:
                return OrderResponse(
                    order_id=result["order_id"],
                    status=OrderStatus.CANCELLED,
                    message="Order cancelled successfully"
                )
            
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message="Failed to cancel order"
            )
            
        except Exception as e:
            logger.error(f"Failed to cancel order {order_id}: {e}")
            return OrderResponse(
                order_id=order_id,
                status=OrderStatus.REJECTED,
                message=str(e)
            )
    
    async def get_orders(self) -> List[Dict[str, Any]]:
        """Get all orders"""
        try:
            result = await self._make_request("GET", "/orders")
            return result if result else []
            
        except Exception as e:
            logger.error(f"Failed to get orders: {e}")
            return []
    
    async def get_order_history(self, order_id: str) -> List[Dict[str, Any]]:
        """Get order history"""
        try:
            result = await self._make_request("GET", f"/orders/{order_id}")
            return result if result else []
            
        except Exception as e:
            logger.error(f"Failed to get order history for {order_id}: {e}")
            return []
    
    async def get_positions(self) -> List[Position]:
        """Get current positions"""
        try:
            result = await self._make_request("GET", "/portfolio/positions")
            
            positions = []
            if result and "day" in result:
                for pos_data in result["day"]:
                    if pos_data.get("quantity", 0) != 0:  # Only non-zero positions
                        position = Position(
                            symbol=pos_data.get("tradingsymbol", ""),
                            exchange=ExchangeType(pos_data.get("exchange", "").lower()),
                            product=ProductType(pos_data.get("product", "").lower()),
                            quantity=pos_data.get("quantity", 0),
                            average_price=pos_data.get("average_price", 0),
                            last_price=pos_data.get("last_price", 0),
                            pnl=pos_data.get("pnl", 0),
                            unrealized_pnl=pos_data.get("unrealised", 0),
                            realized_pnl=pos_data.get("realised", 0)
                        )
                        positions.append(position)
            
            return positions
            
        except Exception as e:
            logger.error(f"Failed to get positions: {e}")
            return []
    
    async def get_portfolio(self) -> Portfolio:
        """Get portfolio summary"""
        try:
            holdings_result = await self._make_request("GET", "/portfolio/holdings")
            margins_result = await self._make_request("GET", "/user/margins")
            
            total_value = 0
            available_cash = 0
            used_margin = 0
            
            if margins_result and "equity" in margins_result:
                equity_margin = margins_result["equity"]
                available_cash = equity_margin.get("available", {}).get("cash", 0)
                used_margin = equity_margin.get("utilised", {}).get("debits", 0)
            
            positions = await self.get_positions()
            unrealized_pnl = sum(pos.unrealized_pnl for pos in positions)
            realized_pnl = sum(pos.realized_pnl for pos in positions)
            
            if holdings_result:
                for holding in holdings_result:
                    total_value += holding.get("quantity", 0) * holding.get("last_price", 0)
            
            return Portfolio(
                total_value=total_value,
                available_cash=available_cash,
                used_margin=used_margin,
                unrealized_pnl=unrealized_pnl,
                realized_pnl=realized_pnl,
                positions=positions
            )
            
        except Exception as e:
            logger.error(f"Failed to get portfolio: {e}")
            return Portfolio(
                total_value=0,
                available_cash=0,
                used_margin=0,
                unrealized_pnl=0,
                realized_pnl=0
            )
    
    async def get_historical_data(self, symbol: str, exchange: ExchangeType,
                                 from_date: datetime, to_date: datetime,
                                 interval: str = "1minute") -> pd.DataFrame:
        """Get historical data"""
        try:
            instrument_key = f"{self.exchange_map[exchange]}:{symbol}"
            
            params = {
                "instrument_token": instrument_key,
                "from": from_date.strftime("%Y-%m-%d"),
                "to": to_date.strftime("%Y-%m-%d"),
                "interval": interval
            }
            
            result = await self._make_request("GET", "/instruments/historical", params=params)
            
            if result and "candles" in result:
                df = pd.DataFrame(result["candles"], columns=[
                    "timestamp", "open", "high", "low", "close", "volume"
                ])
                
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                df.set_index("timestamp", inplace=True)
                
                return df
            
            return pd.DataFrame()
            
        except Exception as e:
            logger.error(f"Failed to get historical data for {symbol}: {e}")
            return pd.DataFrame()
    
    def _calculate_transaction_costs(self, symbol: str, quantity: int,
                                   price: float, side: OrderSide) -> Dict[str, float]:
        """Calculate Zerodha-specific transaction costs"""
        order_value = quantity * price
        
        # Zerodha brokerage structure
        if order_value <= 500000:  # Up to 5 lakh
            brokerage = min(order_value * 0.0003, 20.0)  # 0.03% or Rs 20
        else:
            brokerage = 20.0  # Flat Rs 20 for orders above 5 lakh
        
        # STT (Securities Transaction Tax)
        stt = order_value * 0.001 if side == OrderSide.SELL else 0
        
        # Exchange charges
        if symbol.endswith("NSE"):
            exchange_charges = order_value * 0.0000345
        else:  # BSE
            exchange_charges = order_value * 0.00003
        
        # GST on brokerage and exchange charges
        gst = (brokerage + exchange_charges) * 0.18
        
        # SEBI charges
        sebi_charges = order_value * 0.000001
        
        # Stamp duty (only on buy orders)
        stamp_duty = order_value * 0.00003 if side == OrderSide.BUY else 0
        
        total_charges = brokerage + stt + exchange_charges + gst + sebi_charges + stamp_duty
        
        return {
            'brokerage': round(brokerage, 2),
            'stt': round(stt, 2),
            'exchange_charges': round(exchange_charges, 2),
            'gst': round(gst, 2),
            'sebi_charges': round(sebi_charges, 2),
            'stamp_duty': round(stamp_duty, 2),
            'total_charges': round(total_charges, 2)
        }