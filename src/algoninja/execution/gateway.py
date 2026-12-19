"""Only this module submits paper orders. No LLM exposure."""
import hashlib
from datetime import UTC, datetime

from algoninja.execution.approval import check_approval
from algoninja.execution.trade_validator import normalize_proposal, validate_trade
from algoninja.storage import trade_journal as journal


def client_order_id(proposal):
    raw = f"{proposal['mode']}|{proposal['symbol']}|{proposal['last_session']}|{proposal['strategy']}"
    return "an-" + hashlib.sha256(raw.encode()).hexdigest()[:32]

def snapshot(client):
    from alpaca.trading.enums import QueryOrderStatus
    from alpaca.trading.requests import GetOrdersRequest
    a = client.get_account()
    account = {k: float(getattr(a,k)) for k in ("equity","last_equity","cash","buying_power")}
    account.update(paper=True, status=a.status.value, trading_blocked=a.trading_blocked,
                   account_blocked=a.account_blocked)
    positions = [{"symbol": p.symbol, "quantity": float(p.qty)} for p in client.get_all_positions()]
    orders = client.get_orders(filter=GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=500))
    if len(orders) >= 500:
        raise ValueError("Open order list may be truncated")
    return account, positions, [{"symbol": o.symbol, "side": o.side.value} for o in orders]

def build_order_request(proposal):
    from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
    from alpaca.trading.requests import LimitOrderRequest, StopLossRequest, TakeProfitRequest
    return LimitOrderRequest(symbol=proposal["symbol"], qty=proposal["quantity"],
        side=OrderSide.BUY, time_in_force=TimeInForce.DAY, order_class=OrderClass.BRACKET,
        limit_price=proposal["entry_price"], client_order_id=client_order_id(proposal),
        take_profit=TakeProfitRequest(limit_price=proposal["take_profit"]),
        stop_loss=StopLossRequest(stop_price=proposal["stop_loss"]))

def _paper_client():
    from alpaca.trading.client import TradingClient

    from algoninja.config import settings
    if settings.alpaca_paper is not True:
        raise ValueError("ALPACA_PAPER must be true")
    return TradingClient(settings.alpaca_api_key.get_secret_value(),
                         settings.alpaca_secret_key.get_secret_value(), paper=True)

def _verify_signal(proposal, account):
    from algoninja.mcp_servers.market_analytics import analyze_symbol
    from algoninja.strategies.ema_momentum import build_trade_proposal
    actual = analyze_symbol(proposal["symbol"])
    if (actual.get("signal") != "BUY" or actual.get("bullish_crossover") is not True
            or str(actual.get("last_session")) != proposal["last_session"]):
        raise ValueError("Fresh completed-session BUY no longer matches")
    expected = build_trade_proposal(proposal["symbol"], actual, account["equity"])
    if expected is None:
        raise ValueError("Fresh strategy produced no proposal")
    expected = normalize_proposal(expected, account)
    if any(proposal[k] != expected[k] for k in ("entry_price","stop_loss","take_profit","strategy","side")):
        raise ValueError("Fresh strategy prices differ from approval")
    if proposal["quantity"] > expected["quantity"]:
        raise ValueError("Fresh strategy requires lower quantity")

def _verify_market(client, proposal):
    from alpaca.data.enums import DataFeed
    from alpaca.data.requests import StockLatestQuoteRequest

    from algoninja.config import settings
    from algoninja.tools.market_data import make_data_client
    if not client.get_clock().is_open:
        raise ValueError("Regular market is closed; use demo replay")
    asset = client.get_asset(proposal["symbol"])
    if not asset.tradable or asset.status.value != "active":
        raise ValueError("Asset not tradable")
    quote = make_data_client(settings).get_stock_latest_quote(
        StockLatestQuoteRequest(symbol_or_symbols=proposal["symbol"], feed=DataFeed.IEX))[proposal["symbol"]]
    age = (datetime.now(UTC)-quote.timestamp).total_seconds()
    if not (0 <= age <= 120 and 0 < quote.bid_price <= quote.ask_price
            and proposal["stop_loss"] < quote.bid_price <= quote.ask_price < proposal["take_profit"]):
        raise ValueError("Quote stale, invalid or outside approved bracket")

def _order_details(order):
    return {"broker_order_id": str(order.id), "broker_status": order.status.value,
            "filled_qty": str(order.filled_qty), "client_order_id": order.client_order_id}

def reconcile(client_id, path=journal.DEFAULT_PATH):
    row = journal.get_record(client_id, path)
    if not row or row["mode"] != "live":
        raise ValueError("Only recorded live orders can be reconciled")
    try:
        details = _order_details(_paper_client().get_order_by_client_id(client_id))
    except Exception:
        return {"status": "unknown", "message": "Check Alpaca manually; do not retry submission"}
    journal.update(client_id, details["broker_status"], details, path)
    return details

def submit_paper_trade(proposal, approval, path=journal.DEFAULT_PATH):
    if proposal.get("mode") != "live" or not check_approval(proposal, approval):
        raise ValueError("Live paper proposal and matching unexpired approval required")
    cid = client_order_id(proposal)
    if journal.get_record(cid, path):
        return reconcile(cid, path)
    client = _paper_client()
    account, positions, orders = snapshot(client)
    checked = validate_trade(proposal, account, positions, orders)
    if not checked["valid"]:
        raise ValueError("; ".join(checked["errors"]))
    _verify_signal(proposal, account)
    _verify_market(client, proposal)
    request = build_order_request(proposal)
    # Recheck after all network reads. Claim is persistent even if the process crashes.
    if not check_approval(proposal, approval):
        raise ValueError("Approval expired during checks")
    if not journal.claim(cid, "live", proposal, path):
        return reconcile(cid, path)
    try:
        details = _order_details(client.submit_order(order_data=request))
    except Exception:
        journal.update(cid, "unknown", {"message": "Submission uncertain; reconcile, never auto-retry"}, path)
        return reconcile(cid, path)
    journal.update(cid, details["broker_status"], details, path)
    return details
