"""
Data models for the cryptocurrency matching engine.
"""
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import uuid4, UUID
from datetime import datetime
from pydantic import BaseModel, Field


class OrderSide(str, Enum):
    """Order side enumeration."""
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """Order type enumeration."""
    MARKET = "market"
    LIMIT = "limit"
    IOC = "ioc"  # Immediate or Cancel
    FOK = "fok"  # Fill or Kill


class OrderStatus(str, Enum):
    """Order status enumeration."""
    PENDING = "pending"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class Order(BaseModel):
    """Order model."""
    id: UUID = Field(default_factory=uuid4)
    client_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: Decimal = Decimal('0')
    remaining_quantity: Optional[Decimal] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    def model_post_init(self, __context):
        """Initialize remaining quantity."""
        if self.remaining_quantity is None:
            self.remaining_quantity = self.quantity


class Trade(BaseModel):
    """Trade model."""
    id: UUID = Field(default_factory=uuid4)
    symbol: str
    price: Decimal
    quantity: Decimal
    maker_order_id: UUID
    taker_order_id: UUID
    maker_client_id: str
    taker_client_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class OrderBookEntry(BaseModel):
    """Order book entry for a specific price level."""
    price: Decimal
    total_quantity: Decimal
    order_count: int
    orders: list[Order] = Field(default_factory=list)


class BestBidOffer(BaseModel):
    """Best bid and offer."""
    symbol: str
    best_bid: Optional[Decimal] = None
    best_bid_qty: Optional[Decimal] = None
    best_offer: Optional[Decimal] = None
    best_offer_qty: Optional[Decimal] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class OrderBookDepth(BaseModel):
    """Order book depth (top N levels)."""
    symbol: str
    bids: list[OrderBookEntry]
    offers: list[OrderBookEntry]
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class OrderRequest(BaseModel):
    """Order submission request."""
    client_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None


class OrderResponse(BaseModel):
    """Order submission response."""
    order_id: UUID
    status: OrderStatus
    message: str


class CancelRequest(BaseModel):
    """Order cancellation request."""
    order_id: UUID
