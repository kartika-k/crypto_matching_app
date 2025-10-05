"""
Order matching engine with trade-through prevention.
"""
import logging
from decimal import Decimal
from typing import List, Optional, Tuple, Callable
from uuid import UUID

from .models import Order, OrderSide, OrderType, OrderStatus, Trade
from .orderbook import OrderBook

logger = logging.getLogger(__name__)


class MatchingEngine:
    """
    Order matching engine that prevents trade-throughs by always matching
    at the best available price first.
    """
    
    def __init__(self, symbol: str, trade_callback: Optional[Callable[[Trade], None]] = None):
        self.symbol = symbol
        self.order_book = OrderBook(symbol)
        self.trade_callback = trade_callback
        self.trade_count = 0
        
    def submit_order(self, order: Order) -> List[Trade]:
        """
        Submit an order to the matching engine.
        
        Args:
            order: Order to submit
            
        Returns:
            List of trades generated from matching
        """
        logger.info(f"Submitting {order.order_type} {order.side} order {order.id} "
                   f"for {order.quantity} {self.symbol} at {order.price}")
        
        trades = []
        
        try:
            # Validate order
            if not self._validate_order(order):
                order.status = OrderStatus.REJECTED
                return trades
            
            # Handle different order types
            if order.order_type == OrderType.MARKET:
                trades = self._process_market_order(order)
            elif order.order_type == OrderType.LIMIT:
                trades = self._process_limit_order(order)
            elif order.order_type == OrderType.IOC:
                trades = self._process_ioc_order(order)
            elif order.order_type == OrderType.FOK:
                trades = self._process_fok_order(order)
            
            # Update order status
            if order.remaining_quantity == 0:
                order.status = OrderStatus.FILLED
            elif order.filled_quantity > 0:
                order.status = OrderStatus.PARTIALLY_FILLED
            elif order.status == OrderStatus.PENDING:
                # Add to order book if not fully filled and not rejected
                self.order_book.add_order(order)
            
            # Notify trade callback
            for trade in trades:
                if self.trade_callback:
                    self.trade_callback(trade)
            
            logger.info(f"Order {order.id} processed. Status: {order.status}, "
                       f"Filled: {order.filled_quantity}, Remaining: {order.remaining_quantity}")
            
            return trades
            
        except Exception as e:
            logger.error(f"Error processing order {order.id}: {e}")
            order.status = OrderStatus.REJECTED
            return trades
    
    def cancel_order(self, order_id: UUID) -> bool:
        """
        Cancel an order.
        
        Args:
            order_id: ID of order to cancel
            
        Returns:
            True if order was cancelled successfully
        """
        try:
            order = self.order_book.get_order(order_id)
            if not order:
                logger.warning(f"Order {order_id} not found for cancellation")
                return False
            
            if order.status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED]:
                logger.warning(f"Order {order_id} cannot be cancelled. Status: {order.status}")
                return False
            
            # Remove from order book
            removed_order = self.order_book.remove_order(order_id)
            if removed_order:
                removed_order.status = OrderStatus.CANCELLED
                logger.info(f"Order {order_id} cancelled successfully")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error cancelling order {order_id}: {e}")
            return False
    
    def _validate_order(self, order: Order) -> bool:
        """
        Validate an order before processing.
        
        Args:
            order: Order to validate
            
        Returns:
            True if order is valid
        """
        if order.quantity <= 0:
            logger.error(f"Invalid quantity {order.quantity} for order {order.id}")
            return False
        
        if order.order_type in [OrderType.LIMIT, OrderType.IOC, OrderType.FOK]:
            if order.price is None or order.price <= 0:
                logger.error(f"Invalid price {order.price} for {order.order_type} order {order.id}")
                return False
        
        return True
    
    def _process_market_order(self, order: Order) -> List[Trade]:
        """
        Process a market order.
        
        Args:
            order: Market order to process
            
        Returns:
            List of trades generated
        """
        trades = []
        
        if order.side == OrderSide.BUY:
            # Match against best offers
            while order.remaining_quantity > 0 and self.order_book.offers:
                best_offer_price = self.order_book.offers.keys()[0]
                orders_at_price = self.order_book.offers[best_offer_price]
                
                if not orders_at_price:
                    del self.order_book.offers[best_offer_price]
                    continue
                
                maker_order = orders_at_price[0]
                trade = self._create_trade(order, maker_order, best_offer_price)
                trades.append(trade)
                
                # Update quantities
                fill_qty = min(order.remaining_quantity, maker_order.remaining_quantity)
                order.filled_quantity += fill_qty
                order.remaining_quantity -= fill_qty
                maker_order.filled_quantity += fill_qty
                maker_order.remaining_quantity -= fill_qty
                
                # Remove maker order if fully filled
                if maker_order.remaining_quantity == 0:
                    orders_at_price.popleft()
                    del self.order_book.order_map[maker_order.id]
                    maker_order.status = OrderStatus.FILLED
                else:
                    maker_order.status = OrderStatus.PARTIALLY_FILLED
                
                # Clean up empty price levels
                if not orders_at_price:
                    del self.order_book.offers[best_offer_price]
        
        else:  # SELL
            # Match against best bids
            while order.remaining_quantity > 0 and self.order_book.bids:
                best_bid_price = self.order_book.bids.keys()[-1]
                orders_at_price = self.order_book.bids[best_bid_price]
                
                if not orders_at_price:
                    del self.order_book.bids[best_bid_price]
                    continue
                
                maker_order = orders_at_price[0]
                trade = self._create_trade(maker_order, order, best_bid_price)
                trades.append(trade)
                
                # Update quantities
                fill_qty = min(order.remaining_quantity, maker_order.remaining_quantity)
                order.filled_quantity += fill_qty
                order.remaining_quantity -= fill_qty
                maker_order.filled_quantity += fill_qty
                maker_order.remaining_quantity -= fill_qty
                
                # Remove maker order if fully filled
                if maker_order.remaining_quantity == 0:
                    orders_at_price.popleft()
                    del self.order_book.order_map[maker_order.id]
                    maker_order.status = OrderStatus.FILLED
                else:
                    maker_order.status = OrderStatus.PARTIALLY_FILLED
                
                # Clean up empty price levels
                if not orders_at_price:
                    del self.order_book.bids[best_bid_price]
        
        return trades
    
    def _process_limit_order(self, order: Order) -> List[Trade]:
        """
        Process a limit order.
        
        Args:
            order: Limit order to process
            
        Returns:
            List of trades generated
        """
        trades = []
        
        if order.side == OrderSide.BUY:
            # Match against offers at or better than limit price
            while (order.remaining_quantity > 0 and 
                   self.order_book.offers and 
                   self.order_book.offers.keys()[0] <= order.price):
                
                best_offer_price = self.order_book.offers.keys()[0]
                orders_at_price = self.order_book.offers[best_offer_price]
                
                if not orders_at_price:
                    del self.order_book.offers[best_offer_price]
                    continue
                
                maker_order = orders_at_price[0]
                trade = self._create_trade(order, maker_order, best_offer_price)
                trades.append(trade)
                
                # Update quantities
                fill_qty = min(order.remaining_quantity, maker_order.remaining_quantity)
                order.filled_quantity += fill_qty
                order.remaining_quantity -= fill_qty
                maker_order.filled_quantity += fill_qty
                maker_order.remaining_quantity -= fill_qty
                
                # Remove maker order if fully filled
                if maker_order.remaining_quantity == 0:
                    orders_at_price.popleft()
                    del self.order_book.order_map[maker_order.id]
                    maker_order.status = OrderStatus.FILLED
                else:
                    maker_order.status = OrderStatus.PARTIALLY_FILLED
                
                # Clean up empty price levels
                if not orders_at_price:
                    del self.order_book.offers[best_offer_price]
        
        else:  # SELL
            # Match against bids at or better than limit price
            while (order.remaining_quantity > 0 and 
                   self.order_book.bids and 
                   self.order_book.bids.keys()[-1] >= order.price):
                
                best_bid_price = self.order_book.bids.keys()[-1]
                orders_at_price = self.order_book.bids[best_bid_price]
                
                if not orders_at_price:
                    del self.order_book.bids[best_bid_price]
                    continue
                
                maker_order = orders_at_price[0]
                trade = self._create_trade(maker_order, order, best_bid_price)
                trades.append(trade)
                
                # Update quantities
                fill_qty = min(order.remaining_quantity, maker_order.remaining_quantity)
                order.filled_quantity += fill_qty
                order.remaining_quantity -= fill_qty
                maker_order.filled_quantity += fill_qty
                maker_order.remaining_quantity -= fill_qty
                
                # Remove maker order if fully filled
                if maker_order.remaining_quantity == 0:
                    orders_at_price.popleft()
                    del self.order_book.order_map[maker_order.id]
                    maker_order.status = OrderStatus.FILLED
                else:
                    maker_order.status = OrderStatus.PARTIALLY_FILLED
                
                # Clean up empty price levels
                if not orders_at_price:
                    del self.order_book.bids[best_bid_price]
        
        return trades
    
    def _process_ioc_order(self, order: Order) -> List[Trade]:
        """
        Process an Immediate or Cancel (IOC) order.
        
        Args:
            order: IOC order to process
            
        Returns:
            List of trades generated
        """
        # IOC orders are like limit orders but any unfilled portion is cancelled
        trades = self._process_limit_order(order)
        
        # Cancel any remaining quantity
        if order.remaining_quantity > 0:
            order.status = OrderStatus.CANCELLED
            order.remaining_quantity = Decimal('0')
        
        return trades
    
    def _process_fok_order(self, order: Order) -> List[Trade]:
        """
        Process a Fill or Kill (FOK) order.
        
        Args:
            order: FOK order to process
            
        Returns:
            List of trades generated
        """
        # FOK orders must be filled completely or not at all
        # First, check if we can fill the entire order
        available_quantity = self._get_available_quantity(order)
        
        if available_quantity < order.quantity:
            # Cannot fill completely, reject the order
            order.status = OrderStatus.REJECTED
            return []
        
        # Can fill completely, process as limit order
        trades = self._process_limit_order(order)
        
        # If not fully filled, reject the order
        if order.remaining_quantity > 0:
            order.status = OrderStatus.REJECTED
            # Rollback any partial fills (this is simplified - in practice you'd need more complex rollback)
            for trade in trades:
                # This is a simplified rollback - in practice you'd need to restore order book state
                pass
            return []
        
        return trades
    
    def _get_available_quantity(self, order: Order) -> Decimal:
        """
        Get the total quantity available for matching an order.
        
        Args:
            order: Order to check availability for
            
        Returns:
            Total available quantity
        """
        available = Decimal('0')
        
        if order.side == OrderSide.BUY:
            # Check offers at or better than limit price
            for price in self.order_book.offers.keys():
                if price <= order.price:
                    for maker_order in self.order_book.offers[price]:
                        available += maker_order.remaining_quantity
                else:
                    break
        else:  # SELL
            # Check bids at or better than limit price
            for price in reversed(self.order_book.bids.keys()):
                if price >= order.price:
                    for maker_order in self.order_book.bids[price]:
                        available += maker_order.remaining_quantity
                else:
                    break
        
        return available
    
    def _create_trade(self, buy_order: Order, sell_order: Order, price: Decimal) -> Trade:
        """
        Create a trade between two orders.
        
        Args:
            buy_order: Buy order
            sell_order: Sell order
            price: Trade price
            
        Returns:
            Trade object
        """
        self.trade_count += 1
        fill_qty = min(buy_order.remaining_quantity, sell_order.remaining_quantity)
        
        # Determine maker and taker
        if buy_order.timestamp <= sell_order.timestamp:
            maker_order = buy_order
            taker_order = sell_order
        else:
            maker_order = sell_order
            taker_order = buy_order
        
        trade = Trade(
            symbol=self.symbol,
            price=price,
            quantity=fill_qty,
            maker_order_id=maker_order.id,
            taker_order_id=taker_order.id,
            maker_client_id=maker_order.client_id,
            taker_client_id=taker_order.client_id
        )
        
        logger.info(f"Trade {trade.id}: {fill_qty} {self.symbol} at {price} "
                   f"(Maker: {maker_order.client_id}, Taker: {taker_order.client_id})")
        
        return trade
    
    def get_order_book(self) -> OrderBook:
        """
        Get the order book.
        
        Returns:
            OrderBook instance
        """
        return self.order_book
    
    def get_best_bid_offer(self):
        """
        Get the best bid and offer.
        
        Returns:
            BestBidOffer object
        """
        return self.order_book.get_best_bid_offer()
    
    def get_depth(self, levels: int = 10):
        """
        Get order book depth.
        
        Args:
            levels: Number of price levels
            
        Returns:
            OrderBookDepth object
        """
        return self.order_book.get_depth(levels)
