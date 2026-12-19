"""Read the Alpaca paper account (read-only, places no orders).

uv run python scripts/check_paper_broker.py
"""

from pprint import pprint

from algoninja.execution.paper_broker import (
    get_account_snapshot,
    get_open_orders,
    get_positions,
)


def main() -> None:
    print("========== PAPER ACCOUNT ==========")
    account = get_account_snapshot()
    pprint(account)

    assert account["paper"] is True
    print("PASS: Paper account retrieved")

    print("\n========== OPEN POSITIONS ==========")
    positions = get_positions()
    pprint(positions)
    print("Total positions:", len(positions))

    print("\n========== OPEN ORDERS ==========")
    orders = get_open_orders()
    pprint(orders)
    print("Total open orders:", len(orders))

    print("\nPASS: All broker read operations successful")


if __name__ == "__main__":
    main()
