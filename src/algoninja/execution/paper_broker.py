"""Alpaca paper trading gateway.

Only this package talks to the broker. The MCP analysis server and the LLM agents
never import it, so no agent can reach an order-submission function.
"""

from datetime import UTC, datetime

from alpaca.trading.client import TradingClient
from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest

from algoninja.config import settings
from algoninja.failures import with_request_timeout


def make_trading_client() -> TradingClient:
    """Create a paper-only Alpaca trading client."""
    if not settings.alpaca_paper:
        raise ValueError("Live trading is disabled.")

    return with_request_timeout(TradingClient(
        settings.alpaca_api_key.get_secret_value(),
        settings.alpaca_secret_key.get_secret_value(),
        paper=True,
    ))


def get_account_snapshot(client: TradingClient | None = None) -> dict:
    """Retrieve the current paper account information.

    Pass a client only in tests (a fake). Normally one is created here.
    """

    # 1. Initialize the trading client (use the one passed in, or make_trading_client()).
    if client is None:
        client = make_trading_client()
    # 2. Retrieve the account using client.get_account().
    account = client.get_account()

    # 3. Return a dictionary containing:
    #    equity:          float(account.equity)
    #    buying_power:    float(account.buying_power)
    #    cash:            float(account.cash)
    #    status:          account.status.value
    #    trading_blocked: account.trading_blocked
    #    account_blocked: account.account_blocked
    #    retrieved_at:    datetime.now(UTC).isoformat()  (for freshness checks)
    #    paper:           True (we only ever build a paper client)
    return {
        "equity": float(account.equity),
        "buying_power": float(account.buying_power),
        "cash": float(account.cash),
        "status": account.status.value,
        "trading_blocked": account.trading_blocked,
        "account_blocked": account.account_blocked,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "paper": True,
    }

def get_positions(client: TradingClient | None = None) -> list[dict]:
    """Retrieve all open paper trading positions."""

    # 1. Initialize the trading client.
    if client is None:
        client = make_trading_client()

    # 2. Retrieve positions using client.get_all_positions().
    positions = client.get_all_positions()

    # 3. Loop through the returned positions.
    position_dicts = []
    for position in positions:
        
    # 4. Create a dictionary for each position:
    #    symbol: position.symbol
    #    quantity: float(position.qty)
    #    entry_price: float(position.avg_entry_price)
    #    market_value: float(position.market_value)
    #    unrealized_pl: float(position.unrealized_pl)
        position_dict = {
            "symbol": position.symbol,
            "quantity": float(position.qty),
            "entry_price": float(position.avg_entry_price),
            "market_value": float(position.market_value),
            "unrealized_pl": float(position.unrealized_pl),
        }
        position_dicts.append(position_dict)

    # 5. Return the list of dictionaries.
    return position_dicts


def get_open_orders(client: TradingClient | None = None) -> list[dict]:
    """Retrieve outstanding paper trading orders."""

    # 1. Initialize the trading client.
    if client is None:
        client = make_trading_client()

    # 2. Create the order filter.
    request = GetOrdersRequest(
        status=QueryOrderStatus.OPEN
    )

    # 3. Retrieve orders using:
    #    client.get_orders(filter=request)
    orders = client.get_orders(filter=request)

    # 4. Loop through orders and create a dictionary:
    #    order_id: str(order.id)
    #    symbol: order.symbol
    #    quantity: float(order.qty) if order.qty is not None else None
    #    side: order.side.value
    #    status: order.status.value
    order_dicts = []
    for order in orders:
        order_dict = {
            "order_id": str(order.id),
            "symbol": order.symbol,
            "quantity": float(order.qty) if order.qty is not None else None,
            "side": order.side.value,
            "status": order.status.value,
        }
        order_dicts.append(order_dict)

    # 5. Return the list of dictionaries.
    return order_dicts