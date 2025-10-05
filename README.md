# Cryptocurrency Matching Engine

A high-performance, in-memory cryptocurrency order matching engine built with FastAPI and asyncio. This engine supports multiple order types, prevents trade-throughs, and provides real-time market data via WebSocket APIs.

## Features

- **In-Memory Order Book**: Uses SortedDict for O(log n) price level operations and FIFO queues for time priority
- **Order Types**: Supports Market, Limit, IOC (Immediate or Cancel), and FOK (Fill or Kill) orders
- **Trade-Through Prevention**: Always matches at the best available price first
- **Real-Time APIs**: REST API for order management and WebSocket APIs for market data and trade feeds
- **Decimal Precision**: Uses Python's decimal module for accurate price and quantity handling
- **Comprehensive Logging**: Structured logging with performance metrics and audit trails
- **Unit Tests**: Full test coverage for all components

## Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   REST API      │    │  WebSocket API   │    │  Matching       │
│   (FastAPI)     │    │  (Real-time)     │    │  Engine         │
├─────────────────┤    ├──────────────────┤    ├─────────────────┤
│ POST /orders    │    │ /marketdata      │    │ Order Book      │
│ POST /cancel    │    │ /trades          │    │ Trade Logic     │
│ GET /orders/{id}│    │                  │    │ Price-Time      │
│ GET /marketdata │    │                  │    │ Priority        │
└─────────────────┘    └──────────────────┘    └─────────────────┘
```

## Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/kartika-k/crypto_matching_app.git
   cd cryptocurrency-matching-engine
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**:
   ```bash
   python main.py
   ```

## Usage

### Starting the Server

```bash
# Basic usage
python main.py

# With custom configuration
python main.py --host 0.0.0.0 --port 8000 --log-level INFO --symbols BTCUSD ETHUSD ADAUSD
```

### REST API Endpoints

#### Submit Order
```bash
curl -X POST "http://localhost:8000/orders" \
  -H "Content-Type: application/json" \
  -d '{
    "client_id": "client1",
    "symbol": "BTCUSD",
    "side": "buy",
    "order_type": "limit",
    "quantity": "1.0",
    "price": "50000.00"
  }'
```

#### Cancel Order
```bash
curl -X POST "http://localhost:8000/orders/{order_id}/cancel"
```

#### Get Order Details
```bash
curl -X GET "http://localhost:8000/orders/{order_id}"
```

#### Get Best Bid/Offer
```bash
curl -X GET "http://localhost:8000/marketdata/BTCUSD/bbo"
```

#### Get Order Book Depth
```bash
curl -X GET "http://localhost:8000/marketdata/BTCUSD/depth?levels=10"
```

### WebSocket APIs

#### Market Data Feed
```javascript
const ws = new WebSocket('ws://localhost:8000/marketdata');
ws.onopen = function() {
    ws.send(JSON.stringify({
        symbols: ['BTCUSD', 'ETHUSD']
    }));
};
ws.onmessage = function(event) {
    const data = JSON.parse(event.data);
    console.log('Market data:', data);
};
```

#### Trade Feed
```javascript
const ws = new WebSocket('ws://localhost:8000/trades');
ws.onopen = function() {
    ws.send(JSON.stringify({
        symbols: ['BTCUSD']
    }));
};
ws.onmessage = function(event) {
    const data = JSON.parse(event.data);
    console.log('Trade:', data);
};
```

## Order Types

### Market Orders
Execute immediately at the best available price.

```json
{
  "client_id": "client1",
  "symbol": "BTCUSD",
  "side": "buy",
  "order_type": "market",
  "quantity": "1.0"
}
```

### Limit Orders
Execute at a specific price or better.

```json
{
  "client_id": "client1",
  "symbol": "BTCUSD",
  "side": "buy",
  "order_type": "limit",
  "quantity": "1.0",
  "price": "50000.00"
}
```

### IOC (Immediate or Cancel)
Execute immediately at limit price or better, cancel any unfilled portion.

```json
{
  "client_id": "client1",
  "symbol": "BTCUSD",
  "side": "buy",
  "order_type": "ioc",
  "quantity": "1.0",
  "price": "50000.00"
}
```

### FOK (Fill or Kill)
Execute completely at limit price or better, or reject entirely.

```json
{
  "client_id": "client1",
  "symbol": "BTCUSD",
  "side": "buy",
  "order_type": "fok",
  "quantity": "1.0",
  "price": "50000.00"
}
```

## Testing

Run the test suite:

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src

# Run specific test file
pytest tests/test_matching_engine.py

# Run with verbose output
pytest -v
```

## Configuration

### Environment Variables
- `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- `LOG_FILE`: Path to log file
- `HOST`: Server host (default: 0.0.0.0)
- `PORT`: Server port (default: 8000)
- `WORKERS`: Number of worker processes (default: 1)

### Command Line Options
```bash
python main.py --help
```

## Performance Considerations

- **Memory Usage**: Order book is stored in memory for maximum performance
- **Concurrency**: Uses asyncio for non-blocking I/O operations
- **Data Structures**: SortedDict provides O(log n) operations for price levels
- **Decimal Precision**: Ensures accurate financial calculations
- **WebSocket Efficiency**: Real-time data streaming with minimal latency

## Monitoring and Logging

The engine provides comprehensive logging:

- **Performance Logs**: Order processing times, trade execution metrics
- **Audit Logs**: Complete order lifecycle tracking
- **Error Logs**: Detailed error reporting with context
- **Market Data Logs**: Real-time market data updates

Log files are automatically rotated to prevent disk space issues.

## API Documentation

Once the server is running, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## WebSocket Message Formats

### Market Data Messages
```json
{
  "type": "marketdata",
  "symbol": "BTCUSD",
  "data": {
    "best_bid": 50000.00,
    "best_bid_qty": 2.0,
    "best_offer": 50001.00,
    "best_offer_qty": 1.5,
    "timestamp": "2024-01-01T12:00:00Z"
  }
}
```

### Trade Messages
```json
{
  "type": "trade",
  "symbol": "BTCUSD",
  "data": {
    "trade_id": "123e4567-e89b-12d3-a456-426614174000",
    "price": 50000.00,
    "quantity": 1.0,
    "maker_order_id": "123e4567-e89b-12d3-a456-426614174001",
    "taker_order_id": "123e4567-e89b-12d3-a456-426614174002",
    "maker_client_id": "client1",
    "taker_client_id": "client2",
    "timestamp": "2024-01-01T12:00:00Z"
  }
}
```

## Error Handling

The engine provides comprehensive error handling:

- **Validation Errors**: Invalid order parameters
- **Business Logic Errors**: Insufficient liquidity, order conflicts
- **System Errors**: Network issues, resource constraints
- **Graceful Degradation**: Continues operation during non-critical failures

## Security Considerations

- **Input Validation**: All inputs are validated and sanitized
- **Rate Limiting**: Consider implementing rate limiting for production use
- **Authentication**: Add authentication/authorization for production deployment
- **HTTPS/WSS**: Use secure connections in production

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For questions or issues, please:
1. Check the documentation
2. Review existing issues
3. Create a new issue with detailed information

