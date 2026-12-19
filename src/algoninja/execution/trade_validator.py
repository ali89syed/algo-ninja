"""Deterministic, long-only paper-trading policy. No API or LLM calls."""
import math
from decimal import ROUND_DOWN, ROUND_UP, Decimal, InvalidOperation

WATCHLIST = ("SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "XLF")
STRATEGY = "EMA 20/50 Momentum"

def number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a number")  # noqa: TRY004 callers catch ValueError
    try:
        n = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Invalid numeric value") from None
    if not n.is_finite() or not math.isfinite(float(n)):
        raise ValueError("Non-finite numeric value")
    return n

def normalize_proposal(proposal, account):
    """Round before approval and cap quantity; never increase original quantity."""
    p = dict(proposal)
    e = number(p["entry_price"]).quantize(Decimal(".01"), rounding=ROUND_DOWN)
    s = number(p["stop_loss"]).quantize(Decimal(".01"), rounding=ROUND_DOWN)
    t = number(p["take_profit"]).quantize(Decimal(".01"), rounding=ROUND_UP)
    q = number(p["quantity"])
    equity, cash, bp = (number(account[k]) for k in ("equity", "cash", "buying_power"))
    if not (0 < s < e < t and q > 0 and q == int(q) and equity > 0):
        raise ValueError("Invalid proposal or equity")
    risk = e - s
    q = max(0, min(int(q), int(equity * Decimal(".01") / risk),
                   int(min(equity * Decimal(".10"), cash, bp) / e)))
    p.update(entry_price=float(e), stop_loss=float(s), take_profit=float(t),
             quantity=q, risk_reward=float((t-e)/risk))
    return p

def validate_trade(proposal, account, positions, open_orders, max_risk_pct=0.01):
    errors = []
    symbol = proposal.get("symbol")
    result = {"valid": False, "symbol": symbol, "trade_value": None,
              "planned_risk": None, "max_allowed_risk": None, "errors": errors}
    if account.get("paper") is not True:
        errors.append("Paper account required")
    if (account.get("status") != "ACTIVE" or account.get("trading_blocked") is not False
            or account.get("account_blocked") is not False):
        errors.append("Account not active or blocked")
    if symbol not in WATCHLIST or proposal.get("strategy") != STRATEGY:
        errors.append("Unknown symbol or strategy")
    if proposal.get("side") != "long":
        errors.append("Long entries only")
    try:
        e, s, t, q = (number(proposal[k]) for k in ("entry_price", "stop_loss", "take_profit", "quantity"))
        equity, cash, bp, prior = (number(account[k]) for k in ("equity", "cash", "buying_power", "last_equity"))
        pct = number(max_risk_pct)
        if not (0 < pct <= Decimal(".01") and equity > 0 and prior > 0 and cash >= 0 and bp >= 0):
            raise ValueError("Invalid account or risk ceiling")
        if not (Decimal(1) <= e and 0 < s < e < t and q > 0 and q == int(q)):
            raise ValueError("Invalid prices or whole-share quantity")
        if any(x != x.quantize(Decimal(".01")) for x in (e,s,t)):
            raise ValueError("Prices must be rounded before approval")
        value, risk, cap = q*e, q*(e-s), equity*pct
        result.update(trade_value=float(value), planned_risk=float(risk), max_allowed_risk=float(cap))
        if value > min(cash, bp, equity*Decimal(".10")):
            errors.append("Cash, buying power or 10% position cap exceeded")
        if risk > cap:
            errors.append("Trade risk cap exceeded")
        if equity <= prior * Decimal(".97"):
            errors.append("3% daily drawdown stop reached")
    except (KeyError, ValueError, InvalidOperation, OverflowError) as exc:
        errors.append(f"Invalid numeric inputs: {type(exc).__name__}")
    if not isinstance(positions, list) or not isinstance(open_orders, list):
        errors.append("Missing broker positions or orders")
    else:
        for row in positions:
            if not isinstance(row, dict) or not row.get("symbol"):
                errors.append("Invalid position data")
            elif row["symbol"] == symbol:
                errors.append("Existing position in symbol")
        for row in open_orders:
            if not isinstance(row, dict) or not row.get("symbol") or row.get("side") not in ("buy", "sell"):
                errors.append("Invalid order data")
            elif row["symbol"] == symbol or row["side"] == "buy":
                errors.append("Existing order in symbol or pending buy order")
    result["valid"] = not errors
    return result
