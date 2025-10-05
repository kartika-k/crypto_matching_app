"""
Logging configuration for the cryptocurrency matching engine.
"""
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional


class ColoredFormatter(logging.Formatter):
    """Colored formatter for console output."""
    
    COLORS = {
        'DEBUG': '\033[36m',    # Cyan
        'INFO': '\033[32m',     # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',    # Red
        'CRITICAL': '\033[35m', # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record):
        log_color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{log_color}{record.levelname}{self.RESET}"
        return super().format(record)


def setup_logging(
    level: str = "INFO",
    log_file: Optional[str] = None,
    max_file_size: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    enable_console: bool = True,
    enable_colors: bool = True
) -> None:
    """
    Setup logging configuration for the matching engine.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file (optional)
        max_file_size: Maximum size of log file before rotation
        backup_count: Number of backup files to keep
        enable_console: Whether to enable console logging
        enable_colors: Whether to use colored console output
    """
    # Create root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        fmt='%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    simple_formatter = logging.Formatter(
        fmt='%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # Console handler
    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, level.upper()))
        
        if enable_colors:
            console_handler.setFormatter(ColoredFormatter(
                fmt='%(asctime)s - %(levelname)s - %(name)s - %(message)s',
                datefmt='%H:%M:%S'
            ))
        else:
            console_handler.setFormatter(simple_formatter)
        
        root_logger.addHandler(console_handler)
    
    # File handler
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_file,
            maxBytes=max_file_size,
            backupCount=backup_count
        )
        file_handler.setLevel(logging.DEBUG)  # Always log everything to file
        file_handler.setFormatter(detailed_formatter)
        root_logger.addHandler(file_handler)
    
    # Set specific logger levels
    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("fastapi").setLevel(logging.INFO)
    logging.getLogger("websockets").setLevel(logging.WARNING)
    
    # Log startup message
    logger = logging.getLogger(__name__)
    logger.info("Logging system initialized")
    logger.info(f"Log level: {level}")
    if log_file:
        logger.info(f"Log file: {log_file}")
    if enable_console:
        logger.info("Console logging enabled")


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance with the specified name.
    
    Args:
        name: Logger name
        
    Returns:
        Logger instance
    """
    return logging.getLogger(name)


class PerformanceLogger:
    """Logger for performance metrics."""
    
    def __init__(self, name: str = "performance"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
    
    def log_order_processing_time(self, order_id: str, processing_time: float):
        """Log order processing time."""
        self.logger.info(f"Order {order_id} processed in {processing_time:.4f}s")
    
    def log_trade_execution_time(self, trade_id: str, execution_time: float):
        """Log trade execution time."""
        self.logger.info(f"Trade {trade_id} executed in {execution_time:.4f}s")
    
    def log_websocket_message_time(self, message_type: str, processing_time: float):
        """Log WebSocket message processing time."""
        self.logger.info(f"WebSocket {message_type} processed in {processing_time:.4f}s")
    
    def log_memory_usage(self, component: str, memory_mb: float):
        """Log memory usage for a component."""
        self.logger.info(f"{component} memory usage: {memory_mb:.2f} MB")


class AuditLogger:
    """Logger for audit trail."""
    
    def __init__(self, name: str = "audit"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
    
    def log_order_submission(self, order_id: str, client_id: str, symbol: str, 
                           side: str, order_type: str, quantity: str, price: str = None):
        """Log order submission."""
        price_str = f" at {price}" if price else ""
        self.logger.info(f"ORDER_SUBMIT: {order_id} | {client_id} | {symbol} | "
                        f"{side} | {order_type} | {quantity}{price_str}")
    
    def log_order_cancellation(self, order_id: str, client_id: str, success: bool):
        """Log order cancellation."""
        status = "SUCCESS" if success else "FAILED"
        self.logger.info(f"ORDER_CANCEL: {order_id} | {client_id} | {status}")
    
    def log_trade_execution(self, trade_id: str, symbol: str, price: str, 
                          quantity: str, maker_client: str, taker_client: str):
        """Log trade execution."""
        self.logger.info(f"TRADE_EXEC: {trade_id} | {symbol} | {price} | {quantity} | "
                        f"Maker: {maker_client} | Taker: {taker_client}")
    
    def log_websocket_connection(self, client_id: str, connection_type: str, symbols: list):
        """Log WebSocket connection."""
        symbols_str = ",".join(symbols)
        self.logger.info(f"WS_CONNECT: {client_id} | {connection_type} | {symbols_str}")
    
    def log_websocket_disconnection(self, client_id: str, connection_type: str):
        """Log WebSocket disconnection."""
        self.logger.info(f"WS_DISCONNECT: {client_id} | {connection_type}")


class ErrorLogger:
    """Logger for errors and exceptions."""
    
    def __init__(self, name: str = "error"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.ERROR)
    
    def log_order_error(self, order_id: str, error: Exception, context: str = ""):
        """Log order processing error."""
        context_str = f" | Context: {context}" if context else ""
        self.logger.error(f"ORDER_ERROR: {order_id} | {type(error).__name__}: {error}{context_str}")
    
    def log_matching_engine_error(self, error: Exception, context: str = ""):
        """Log matching engine error."""
        context_str = f" | Context: {context}" if context else ""
        self.logger.error(f"MATCHING_ENGINE_ERROR: {type(error).__name__}: {error}{context_str}")
    
    def log_websocket_error(self, client_id: str, error: Exception, context: str = ""):
        """Log WebSocket error."""
        context_str = f" | Context: {context}" if context else ""
        self.logger.error(f"WEBSOCKET_ERROR: {client_id} | {type(error).__name__}: {error}{context_str}")
    
    def log_api_error(self, endpoint: str, error: Exception, client_id: str = ""):
        """Log API error."""
        client_str = f" | Client: {client_id}" if client_id else ""
        self.logger.error(f"API_ERROR: {endpoint} | {type(error).__name__}: {error}{client_str}")


# Global logger instances
performance_logger = PerformanceLogger()
audit_logger = AuditLogger()
error_logger = ErrorLogger()
