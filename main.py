"""
Main application entry point for the cryptocurrency matching engine.
"""
import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from typing import Dict

import uvicorn
from fastapi import FastAPI

from src.api import TradingAPI
from src.logging_config import setup_logging, get_logger
from src.matching_engine import MatchingEngine
from src.websocket import WebSocketAPI

logger = get_logger(__name__)


class MatchingEngineApp:
    """
    Main application class for the cryptocurrency matching engine.
    """
    
    def __init__(self, config: Dict = None):
        self.config = config or {}
        self.trading_api = None
        self.websocket_api = None
        self.matching_engines: Dict[str, MatchingEngine] = {}
        self.app = None
        
        # Setup logging
        log_level = self.config.get("log_level", "INFO")
        log_file = self.config.get("log_file")
        setup_logging(
            level=log_level,
            log_file=log_file,
            enable_console=True,
            enable_colors=True
        )
        
        logger.info("Cryptocurrency Matching Engine starting up...")
    
    def _create_matching_engines(self):
        """Create matching engines for supported symbols."""
        supported_symbols = self.config.get("supported_symbols", ["BTCUSD", "ETHUSD", "ADAUSD"])
        
        for symbol in supported_symbols:
            self.matching_engines[symbol] = MatchingEngine(
                symbol=symbol,
                trade_callback=self._on_trade
            )
            logger.info(f"Created matching engine for {symbol}")
    
    def _on_trade(self, trade):
        """
        Callback for when a trade is executed.
        
        Args:
            trade: Trade object
        """
        logger.info(f"Trade executed: {trade.id} - {trade.quantity} {trade.symbol} "
                   f"at {trade.price} (Maker: {trade.maker_client_id}, "
                   f"Taker: {trade.taker_client_id})")
        
        # Broadcast trade via WebSocket
        if self.websocket_api:
            asyncio.create_task(self.websocket_api.get_ws_manager().broadcast_trade(trade))
    
    def _create_app(self) -> FastAPI:
        """Create and configure the FastAPI application."""
        
        @asynccontextmanager
        async def lifespan(app: FastAPI):
            """Application lifespan manager."""
            # Startup
            logger.info("Starting up matching engine application...")
            
            # Start WebSocket background tasks
            if self.websocket_api:
                await self.websocket_api.get_ws_manager().start_background_tasks(self.matching_engines)
                logger.info("WebSocket background tasks started")
            
            yield
            
            # Shutdown
            logger.info("Shutting down matching engine application...")
            
            # Stop WebSocket background tasks
            if self.websocket_api:
                await self.websocket_api.get_ws_manager().stop_background_tasks()
                logger.info("WebSocket background tasks stopped")
        
        # Create FastAPI app
        app = FastAPI(
            title="Cryptocurrency Matching Engine",
            description="High-performance cryptocurrency order matching engine with real-time market data",
            version="1.0.0",
            lifespan=lifespan
        )
        
        # Create trading API
        self.trading_api = TradingAPI()
        
        # Create WebSocket API
        self.websocket_api = WebSocketAPI(self.matching_engines)
        
        # Include routers
        app.include_router(self.trading_api.get_app().router)
        app.include_router(self.websocket_api.get_router())
        
        return app
    
    def run(self, host: str = "0.0.0.0", port: int = 8000, workers: int = 1):
        """
        Run the application.
        
        Args:
            host: Host to bind to
            port: Port to bind to
            workers: Number of worker processes
        """
        try:
            # Create matching engines
            self._create_matching_engines()
            
            # Create FastAPI app
            self.app = self._create_app()
            
            # Setup signal handlers for graceful shutdown
            def signal_handler(signum, frame):
                logger.info(f"Received signal {signum}, shutting down gracefully...")
                sys.exit(0)
            
            signal.signal(signal.SIGINT, signal_handler)
            signal.signal(signal.SIGTERM, signal_handler)
            
            logger.info(f"Starting server on {host}:{port}")
            logger.info(f"API documentation available at http://{host}:{port}/docs")
            logger.info(f"WebSocket endpoints:")
            logger.info(f"  - Market data: ws://{host}:{port}/marketdata")
            logger.info(f"  - Trade feed: ws://{host}:{port}/trades")
            
            # Run the server
            uvicorn.run(
                self.app,
                host=host,
                port=port,
                workers=workers,
                log_level="info",
                access_log=True
            )
            
        except Exception as e:
            logger.error(f"Failed to start application: {e}")
            sys.exit(1)


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Cryptocurrency Matching Engine")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--workers", type=int, default=1, help="Number of worker processes")
    parser.add_argument("--log-level", default="INFO", 
                       choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
                       help="Logging level")
    parser.add_argument("--log-file", help="Log file path")
    parser.add_argument("--symbols", nargs="+", default=["BTCUSD", "ETHUSD", "ADAUSD"],
                       help="Supported trading symbols")
    
    args = parser.parse_args()
    
    config = {
        "log_level": args.log_level,
        "log_file": args.log_file,
        "supported_symbols": args.symbols
    }
    
    app = MatchingEngineApp(config)
    app.run(host=args.host, port=args.port, workers=args.workers)


if __name__ == "__main__":
    main()
