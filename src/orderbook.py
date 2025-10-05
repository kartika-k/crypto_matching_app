"""
In-memory order book implementation with price-time priority.
"""
import logging
from collections import deque
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from sortedcontainers import SortedDict

from .models import Order, OrderSide, OrderStatus, OrderBookEntry, BestBidOffer, OrderBookDepth

logger = logging.getLogger(__name__)


class OrderBook:
    """
    In-memory order book with price-time priority.
    
    Uses SortedDict for O(log n) price level operations and deque for FIFO
    order management within each price level.
    """
    
    def __init__(self, symbol: str):
        self.symbol = symbol
        # SortedDict for bids (descending price order for best bid first)
        self.bids: SortedDict[Decimal, deque] = SortedDict()
        # SortedDict for offers (ascending price order for best offer first)
        self.offers: SortedDict[Decimal, deque] = SortedDict()
        # Map order_id -> (side, price) for O(1) order lookup
        self.order_map: Dict[UUID, Tuple[OrderSide, Decimal]] = {}
        
    def add_order(self, order: Order) -> bool:
        """
        Add an order to the order book.
        
        Args:
            order: Order to add
            
        Returns:
            bool: True if order was added successfully
        """
        try:
            if order.side == OrderSide.BUY:
                price_level = self.bids
            else:
                price_level = self.offers
                
            # Add order to price level
            if order.price not in price_level:
                price_level[order.price] = deque()
            
            price_level[order.price].append(order)
            self.order_map[order.id] = (order.side, order.price)
            
            logger.info(f"Added {order.side} order {order.id} at price {order.price} "
                       f"for {order.remaining_quantity} {self.symbol}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add order {order.id}: {e}")
            return False
    
    def remove_order(self, order_id: UUID) -> Optional[Order]:
        """
        Remove an order from the order book.
        
        Args:
            order_id: ID of order to remove
            
        Returns:
            Order if found and removed, None otherwise
        """
        try:
            if order_id not in self.order_map:
                return None
                
            side, price = self.order_map[order_id]
            price_level = self.bids if side == OrderSide.BUY else self.offers
            
            if price not in price_level:
                return None
                
            # Find and remove the order
            orders_at_price = price_level[price]
            for i, order in enumerate(orders_at_price):
                if order.id == order_id:
                    removed_order = orders_at_price.pop(i)
                    del self.order_map[order_id]
                    
                    # Clean up empty price levels
                    if not orders_at_price:
                        del price_level[price]
                    
                    logger.info(f"Removed {side} order {order_id} at price {price}")
                    return removed_order
                    
            return None
            
        except Exception as e:
            logger.error(f"Failed to remove order {order_id}: {e}")
            return None
    
    def get_best_bid(self) -> Optional[Tuple[Decimal, Decimal]]:
        """
        Get the best bid price and quantity.
        
        Returns:
            Tuple of (price, total_quantity) or None if no bids
        """
        if not self.bids:
            return None
            
        best_price = self.bids.keys()[-1]  # Last key (highest price)
        total_qty = sum(order.remaining_quantity for order in self.bids[best_price])
        return best_price, total_qty
    
    def get_best_offer(self) -> Optional[Tuple[Decimal, Decimal]]:
        """
        Get the best offer price and quantity.
        
        Returns:
            Tuple of (price, total_quantity) or None if no offers
        """
        if not self.offers:
            return None
            
        best_price = self.offers.keys()[0]  # First key (lowest price)
        total_qty = sum(order.remaining_quantity for order in self.offers[best_price])
        return best_price, total_qty
    
    def get_best_bid_offer(self) -> BestBidOffer:
        """
        Get the best bid and offer (BBO).
        
        Returns:
            BestBidOffer object
        """
        best_bid = self.get_best_bid()
        best_offer = self.get_best_offer()
        
        return BestBidOffer(
            symbol=self.symbol,
            best_bid=best_bid[0] if best_bid else None,
            best_bid_qty=best_bid[1] if best_bid else None,
            best_offer=best_offer[0] if best_offer else None,
            best_offer_qty=best_offer[1] if best_offer else None
        )
    
    def get_depth(self, levels: int = 10) -> OrderBookDepth:
        """
        Get order book depth for top N levels.
        
        Args:
            levels: Number of price levels to return
            
        Returns:
            OrderBookDepth object
        """
        # Get top N bid levels (highest prices first)
        bid_entries = []
        for price in reversed(self.bids.keys()[-levels:]):
            orders = self.bids[price]
            total_qty = sum(order.remaining_quantity for order in orders)
            bid_entries.append(OrderBookEntry(
                price=price,
                total_quantity=total_qty,
                order_count=len(orders),
                orders=list(orders)
            ))
        
        # Get top N offer levels (lowest prices first)
        offer_entries = []
        for price in self.offers.keys()[:levels]:
            orders = self.offers[price]
            total_qty = sum(order.remaining_quantity for order in orders)
            offer_entries.append(OrderBookEntry(
                price=price,
                total_quantity=total_qty,
                order_count=len(orders),
                orders=list(orders)
            ))
        
        return OrderBookDepth(
            symbol=self.symbol,
            bids=bid_entries,
            offers=offer_entries
        )
    
    def get_orders_at_price(self, side: OrderSide, price: Decimal) -> List[Order]:
        """
        Get all orders at a specific price level.
        
        Args:
            side: Order side (BUY or SELL)
            price: Price level
            
        Returns:
            List of orders at the price level
        """
        price_level = self.bids if side == OrderSide.BUY else self.offers
        return list(price_level.get(price, []))
    
    def get_order(self, order_id: UUID) -> Optional[Order]:
        """
        Get an order by ID.
        
        Args:
            order_id: Order ID
            
        Returns:
            Order if found, None otherwise
        """
        if order_id not in self.order_map:
            return None
            
        side, price = self.order_map[order_id]
        price_level = self.bids if side == OrderSide.BUY else self.offers
        
        if price not in price_level:
            return None
            
        for order in price_level[price]:
            if order.id == order_id:
                return order
                
        return None
    
    def get_total_volume(self) -> Tuple[Decimal, Decimal]:
        """
        Get total bid and offer volume.
        
        Returns:
            Tuple of (total_bid_volume, total_offer_volume)
        """
        total_bid_volume = sum(
            sum(order.remaining_quantity for order in orders)
            for orders in self.bids.values()
        )
        
        total_offer_volume = sum(
            sum(order.remaining_quantity for order in orders)
            for orders in self.offers.values()
        )
        
        return total_bid_volume, total_offer_volume
    
    def is_empty(self) -> bool:
        """
        Check if the order book is empty.
        
        Returns:
            True if no orders in the book
        """
        return len(self.bids) == 0 and len(self.offers) == 0
