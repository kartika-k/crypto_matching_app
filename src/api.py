"""
REST API endpoints for the cryptocurrency matching engine.
"""
import logging
from typing import Dict, List
from uuid import UUID

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .models import (
    Order, OrderRequest, OrderResponse, CancelRequest, 
    OrderStatus, OrderType, OrderSide, BestBidOffer, OrderBookDepth
)
from .matching_engine import MatchingEngine

logger = logging.getLogger(__name__)


class TradingAPI:
    """
    Trading API with REST endpoints for order management.
    """
    
    def __init__(self):
        self.app = FastAPI(
            title="Cryptocurrency Matching Engine",
            description="High-performance cryptocurrency order matching engine",
            version="1.0.0"
        )
        
        # Add CORS middleware
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        # Initialize matching engines for different symbols
        self.matching_engines: Dict[str, MatchingEngine] = {}
        self.supported_symbols = ["BTCUSD", "ETHUSD", "ADAUSD"]
        
        # Initialize matching engines
        for symbol in self.supported_symbols:
            self.matching_engines[symbol] = MatchingEngine(
                symbol=symbol,
                trade_callback=self._on_trade
            )
        
        # Setup routes
        self._setup_routes()
    
    def _setup_routes(self):
        """Setup API routes."""
        
        @self.app.post("/orders", response_model=OrderResponse)
        async def submit_order(order_request: OrderRequest):
            """Submit a new order."""
            try:
                # Validate symbol
                if order_request.symbol not in self.supported_symbols:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unsupported symbol: {order_request.symbol}"
                    )
                
                # Validate order type and price
                if order_request.order_type in [OrderType.LIMIT, OrderType.IOC, OrderType.FOK]:
                    if order_request.price is None or order_request.price <= 0:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Price is required for limit, IOC, and FOK orders"
                        )
                
                # Create order
                order = Order(
                    client_id=order_request.client_id,
                    symbol=order_request.symbol,
                    side=order_request.side,
                    order_type=order_request.order_type,
                    quantity=order_request.quantity,
                    price=order_request.price,
                    remaining_quantity=order_request.quantity
                )
                
                # Submit to matching engine
                matching_engine = self.matching_engines[order_request.symbol]
                trades = matching_engine.submit_order(order)
                
                logger.info(f"Order {order.id} submitted successfully. "
                           f"Status: {order.status}, Trades: {len(trades)}")
                
                return OrderResponse(
                    order_id=order.id,
                    status=order.status,
                    message=f"Order submitted successfully. Generated {len(trades)} trades."
                )
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error submitting order: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Internal server error: {str(e)}"
                )
        
        @self.app.post("/orders/{order_id}/cancel")
        async def cancel_order(order_id: UUID):
            """Cancel an existing order."""
            try:
                # Find the order in any matching engine
                order_found = False
                for symbol, engine in self.matching_engines.items():
                    order = engine.get_order_book().get_order(order_id)
                    if order:
                        success = engine.cancel_order(order_id)
                        if success:
                            logger.info(f"Order {order_id} cancelled successfully")
                            return {"message": "Order cancelled successfully"}
                        else:
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Order could not be cancelled"
                            )
                        order_found = True
                        break
                
                if not order_found:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Order not found"
                    )
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error cancelling order {order_id}: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Internal server error: {str(e)}"
                )
        
        @self.app.get("/orders/{order_id}")
        async def get_order(order_id: UUID):
            """Get order details."""
            try:
                # Find the order in any matching engine
                for symbol, engine in self.matching_engines.items():
                    order = engine.get_order_book().get_order(order_id)
                    if order:
                        return {
                            "order_id": order.id,
                            "client_id": order.client_id,
                            "symbol": order.symbol,
                            "side": order.side,
                            "order_type": order.order_type,
                            "quantity": order.quantity,
                            "price": order.price,
                            "status": order.status,
                            "filled_quantity": order.filled_quantity,
                            "remaining_quantity": order.remaining_quantity,
                            "timestamp": order.timestamp
                        }
                
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Order not found"
                )
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error getting order {order_id}: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Internal server error: {str(e)}"
                )
        
        @self.app.get("/marketdata/{symbol}/bbo", response_model=BestBidOffer)
        async def get_best_bid_offer(symbol: str):
            """Get best bid and offer for a symbol."""
            try:
                if symbol not in self.supported_symbols:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unsupported symbol: {symbol}"
                    )
                
                matching_engine = self.matching_engines[symbol]
                return matching_engine.get_best_bid_offer()
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error getting BBO for {symbol}: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Internal server error: {str(e)}"
                )
        
        @self.app.get("/marketdata/{symbol}/depth", response_model=OrderBookDepth)
        async def get_order_book_depth(symbol: str, levels: int = 10):
            """Get order book depth for a symbol."""
            try:
                if symbol not in self.supported_symbols:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unsupported symbol: {symbol}"
                    )
                
                if levels <= 0 or levels > 50:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Levels must be between 1 and 50"
                    )
                
                matching_engine = self.matching_engines[symbol]
                return matching_engine.get_depth(levels)
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error getting depth for {symbol}: {e}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Internal server error: {str(e)}"
                )
        
        @self.app.get("/symbols")
        async def get_supported_symbols():
            """Get list of supported trading symbols."""
            return {"symbols": self.supported_symbols}
        
        @self.app.get("/health")
        async def health_check():
            """Health check endpoint."""
            return {"status": "healthy", "service": "cryptocurrency-matching-engine"}
    
    def _on_trade(self, trade):
        """
        Callback for when a trade is executed.
        
        Args:
            trade: Trade object
        """
        logger.info(f"Trade executed: {trade.id} - {trade.quantity} {trade.symbol} "
                   f"at {trade.price} (Maker: {trade.maker_client_id}, "
                   f"Taker: {trade.taker_client_id})")
        
        # Here you could broadcast the trade to WebSocket clients
        # or store it in a database, etc.
    
    def get_app(self) -> FastAPI:
        """Get the FastAPI application instance."""
        return self.app
