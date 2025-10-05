"""
WebSocket APIs for real-time market data and trade feeds.
"""
import asyncio
import json
import logging
from typing import Dict, Set, Any
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.routing import APIRouter

from .models import Trade, BestBidOffer, OrderBookDepth
from .matching_engine import MatchingEngine

logger = logging.getLogger(__name__)


class WebSocketManager:
    """
    Manages WebSocket connections for real-time data feeds.
    """
    
    def __init__(self):
        # Active connections by type
        self.marketdata_connections: Set[WebSocket] = set()
        self.trade_connections: Set[WebSocket] = set()
        
        # Symbol subscriptions
        self.marketdata_subscriptions: Dict[WebSocket, Set[str]] = {}
        self.trade_subscriptions: Dict[WebSocket, Set[str]] = {}
        
        # Background tasks
        self.marketdata_task: asyncio.Task = None
        self.trade_task: asyncio.Task = None
        
        # Data caches
        self.last_bbo: Dict[str, BestBidOffer] = {}
        self.last_depth: Dict[str, OrderBookDepth] = {}
        self.recent_trades: Dict[str, list] = {}
        
        # Update intervals (in seconds)
        self.marketdata_interval = 0.1  # 100ms
        self.trade_interval = 0.05  # 50ms
    
    async def connect_marketdata(self, websocket: WebSocket, symbols: Set[str]):
        """
        Connect a client to market data feed.
        
        Args:
            websocket: WebSocket connection
            symbols: Set of symbols to subscribe to
        """
        await websocket.accept()
        self.marketdata_connections.add(websocket)
        self.marketdata_subscriptions[websocket] = symbols
        
        logger.info(f"Market data client connected. Subscribed to: {symbols}")
        
        # Send initial data
        for symbol in symbols:
            if symbol in self.last_bbo:
                await self._send_marketdata(websocket, symbol, self.last_bbo[symbol])
            if symbol in self.last_depth:
                await self._send_depth(websocket, symbol, self.last_depth[symbol])
    
    async def connect_trades(self, websocket: WebSocket, symbols: Set[str]):
        """
        Connect a client to trade feed.
        
        Args:
            websocket: WebSocket connection
            symbols: Set of symbols to subscribe to
        """
        await websocket.accept()
        self.trade_connections.add(websocket)
        self.trade_subscriptions[websocket] = symbols
        
        logger.info(f"Trade feed client connected. Subscribed to: {symbols}")
        
        # Send recent trades
        for symbol in symbols:
            if symbol in self.recent_trades:
                for trade in self.recent_trades[symbol][-10:]:  # Last 10 trades
                    await self._send_trade(websocket, trade)
    
    async def disconnect(self, websocket: WebSocket):
        """
        Disconnect a WebSocket client.
        
        Args:
            websocket: WebSocket connection to disconnect
        """
        if websocket in self.marketdata_connections:
            self.marketdata_connections.remove(websocket)
            if websocket in self.marketdata_subscriptions:
                del self.marketdata_subscriptions[websocket]
            logger.info("Market data client disconnected")
        
        if websocket in self.trade_connections:
            self.trade_connections.remove(websocket)
            if websocket in self.trade_subscriptions:
                del self.trade_subscriptions[websocket]
            logger.info("Trade feed client disconnected")
    
    async def broadcast_marketdata(self, symbol: str, bbo: BestBidOffer, depth: OrderBookDepth):
        """
        Broadcast market data to subscribed clients.
        
        Args:
            symbol: Trading symbol
            bbo: Best bid and offer
            depth: Order book depth
        """
        # Update caches
        self.last_bbo[symbol] = bbo
        self.last_depth[symbol] = depth
        
        # Broadcast to subscribed clients
        disconnected = set()
        for websocket in self.marketdata_connections:
            if (websocket in self.marketdata_subscriptions and 
                symbol in self.marketdata_subscriptions[websocket]):
                try:
                    await self._send_marketdata(websocket, symbol, bbo)
                    await self._send_depth(websocket, symbol, depth)
                except Exception as e:
                    logger.error(f"Error sending market data to client: {e}")
                    disconnected.add(websocket)
        
        # Clean up disconnected clients
        for websocket in disconnected:
            await self.disconnect(websocket)
    
    async def broadcast_trade(self, trade: Trade):
        """
        Broadcast a trade to subscribed clients.
        
        Args:
            trade: Trade to broadcast
        """
        # Update trade cache
        if trade.symbol not in self.recent_trades:
            self.recent_trades[trade.symbol] = []
        
        self.recent_trades[trade.symbol].append(trade)
        
        # Keep only last 100 trades per symbol
        if len(self.recent_trades[trade.symbol]) > 100:
            self.recent_trades[trade.symbol] = self.recent_trades[trade.symbol][-100:]
        
        # Broadcast to subscribed clients
        disconnected = set()
        for websocket in self.trade_connections:
            if (websocket in self.trade_subscriptions and 
                trade.symbol in self.trade_subscriptions[websocket]):
                try:
                    await self._send_trade(websocket, trade)
                except Exception as e:
                    logger.error(f"Error sending trade to client: {e}")
                    disconnected.add(websocket)
        
        # Clean up disconnected clients
        for websocket in disconnected:
            await self.disconnect(websocket)
    
    async def _send_marketdata(self, websocket: WebSocket, symbol: str, bbo: BestBidOffer):
        """Send market data to a specific client."""
        message = {
            "type": "marketdata",
            "symbol": symbol,
            "data": {
                "best_bid": float(bbo.best_bid) if bbo.best_bid else None,
                "best_bid_qty": float(bbo.best_bid_qty) if bbo.best_bid_qty else None,
                "best_offer": float(bbo.best_offer) if bbo.best_offer else None,
                "best_offer_qty": float(bbo.best_offer_qty) if bbo.best_offer_qty else None,
                "timestamp": bbo.timestamp.isoformat()
            }
        }
        await websocket.send_text(json.dumps(message))
    
    async def _send_depth(self, websocket: WebSocket, symbol: str, depth: OrderBookDepth):
        """Send order book depth to a specific client."""
        message = {
            "type": "depth",
            "symbol": symbol,
            "data": {
                "bids": [
                    {
                        "price": float(entry.price),
                        "quantity": float(entry.total_quantity),
                        "orders": entry.order_count
                    }
                    for entry in depth.bids
                ],
                "offers": [
                    {
                        "price": float(entry.price),
                        "quantity": float(entry.total_quantity),
                        "orders": entry.order_count
                    }
                    for entry in depth.offers
                ],
                "timestamp": depth.timestamp.isoformat()
            }
        }
        await websocket.send_text(json.dumps(message))
    
    async def _send_trade(self, websocket: WebSocket, trade: Trade):
        """Send trade data to a specific client."""
        message = {
            "type": "trade",
            "symbol": trade.symbol,
            "data": {
                "trade_id": str(trade.id),
                "price": float(trade.price),
                "quantity": float(trade.quantity),
                "maker_order_id": str(trade.maker_order_id),
                "taker_order_id": str(trade.taker_order_id),
                "maker_client_id": trade.maker_client_id,
                "taker_client_id": trade.taker_client_id,
                "timestamp": trade.timestamp.isoformat()
            }
        }
        await websocket.send_text(json.dumps(message))
    
    async def start_background_tasks(self, matching_engines: Dict[str, MatchingEngine]):
        """
        Start background tasks for periodic data updates.
        
        Args:
            matching_engines: Dictionary of matching engines by symbol
        """
        self.marketdata_task = asyncio.create_task(
            self._marketdata_update_loop(matching_engines)
        )
        self.trade_task = asyncio.create_task(
            self._trade_update_loop()
        )
    
    async def stop_background_tasks(self):
        """Stop background tasks."""
        if self.marketdata_task:
            self.marketdata_task.cancel()
        if self.trade_task:
            self.trade_task.cancel()
    
    async def _marketdata_update_loop(self, matching_engines: Dict[str, MatchingEngine]):
        """Background task for market data updates."""
        while True:
            try:
                for symbol, engine in matching_engines.items():
                    bbo = engine.get_best_bid_offer()
                    depth = engine.get_depth(10)
                    await self.broadcast_marketdata(symbol, bbo, depth)
                
                await asyncio.sleep(self.marketdata_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in market data update loop: {e}")
                await asyncio.sleep(1)
    
    async def _trade_update_loop(self):
        """Background task for trade updates."""
        while True:
            try:
                # This loop is mainly for cleanup and could be extended
                # for additional trade-related processing
                await asyncio.sleep(self.trade_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in trade update loop: {e}")
                await asyncio.sleep(1)


class WebSocketAPI:
    """
    WebSocket API endpoints for real-time data feeds.
    """
    
    def __init__(self, matching_engines: Dict[str, MatchingEngine]):
        self.matching_engines = matching_engines
        self.ws_manager = WebSocketManager()
        self.router = APIRouter()
        self._setup_routes()
    
    def _setup_routes(self):
        """Setup WebSocket routes."""
        
        @self.router.websocket("/marketdata")
        async def marketdata_websocket(websocket: WebSocket):
            """WebSocket endpoint for market data feed."""
            try:
                # Parse subscription request
                data = await websocket.receive_text()
                request = json.loads(data)
                
                symbols = set(request.get("symbols", []))
                if not symbols:
                    symbols = set(self.matching_engines.keys())
                
                # Validate symbols
                valid_symbols = symbols.intersection(set(self.matching_engines.keys()))
                if not valid_symbols:
                    await websocket.close(code=4000, reason="No valid symbols provided")
                    return
                
                # Connect to market data feed
                await self.ws_manager.connect_marketdata(websocket, valid_symbols)
                
                # Keep connection alive and handle messages
                while True:
                    try:
                        data = await websocket.receive_text()
                        message = json.loads(data)
                        
                        # Handle subscription updates
                        if message.get("type") == "subscribe":
                            new_symbols = set(message.get("symbols", []))
                            valid_new_symbols = new_symbols.intersection(set(self.matching_engines.keys()))
                            if valid_new_symbols:
                                self.ws_manager.marketdata_subscriptions[websocket].update(valid_new_symbols)
                        
                        elif message.get("type") == "unsubscribe":
                            symbols_to_remove = set(message.get("symbols", []))
                            self.ws_manager.marketdata_subscriptions[websocket] -= symbols_to_remove
                        
                    except WebSocketDisconnect:
                        break
                    except Exception as e:
                        logger.error(f"Error handling market data WebSocket message: {e}")
                        break
                
            except Exception as e:
                logger.error(f"Error in market data WebSocket: {e}")
            finally:
                await self.ws_manager.disconnect(websocket)
        
        @self.router.websocket("/trades")
        async def trades_websocket(websocket: WebSocket):
            """WebSocket endpoint for trade feed."""
            try:
                # Parse subscription request
                data = await websocket.receive_text()
                request = json.loads(data)
                
                symbols = set(request.get("symbols", []))
                if not symbols:
                    symbols = set(self.matching_engines.keys())
                
                # Validate symbols
                valid_symbols = symbols.intersection(set(self.matching_engines.keys()))
                if not valid_symbols:
                    await websocket.close(code=4000, reason="No valid symbols provided")
                    return
                
                # Connect to trade feed
                await self.ws_manager.connect_trades(websocket, valid_symbols)
                
                # Keep connection alive and handle messages
                while True:
                    try:
                        data = await websocket.receive_text()
                        message = json.loads(data)
                        
                        # Handle subscription updates
                        if message.get("type") == "subscribe":
                            new_symbols = set(message.get("symbols", []))
                            valid_new_symbols = new_symbols.intersection(set(self.matching_engines.keys()))
                            if valid_new_symbols:
                                self.ws_manager.trade_subscriptions[websocket].update(valid_new_symbols)
                        
                        elif message.get("type") == "unsubscribe":
                            symbols_to_remove = set(message.get("symbols", []))
                            self.ws_manager.trade_subscriptions[websocket] -= symbols_to_remove
                        
                    except WebSocketDisconnect:
                        break
                    except Exception as e:
                        logger.error(f"Error handling trade WebSocket message: {e}")
                        break
                
            except Exception as e:
                logger.error(f"Error in trade WebSocket: {e}")
            finally:
                await self.ws_manager.disconnect(websocket)
    
    def get_router(self) -> APIRouter:
        """Get the WebSocket router."""
        return self.router
    
    def get_ws_manager(self) -> WebSocketManager:
        """Get the WebSocket manager."""
        return self.ws_manager
