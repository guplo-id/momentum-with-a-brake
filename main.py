"""Momentum-with-a-brake paper bot for the Dec 14 pump.fun sprint.

Fresh launches mostly die, so this bot waits for proof: at least 18
trades and a curve price above launch. Then one 0.07 SOL position,
sold into strength at +75% and cut without debate at -30%. The brake
matters more than the entry in a six-hour sprint. Paper money only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

STAKE = makefun_bot.LAMPORTS_PER_SOL * 7 // 100
MIN_TRADES = 18  # proof before position
TAKE_PROFIT = 1.75
STOP_LOSS = 0.70

first_price = {}
bought = set()
sold = set()


def price(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    for mint, holding in list(state.positions.items()):
        if mint in sold or holding.token_amount <= 0:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        value = price(curve) * holding.token_amount
        if holding.cost_lamports and (
            value >= holding.cost_lamports * TAKE_PROFIT
            or value <= holding.cost_lamports * STOP_LOSS
        ):
            if len(orders) < caps["max_orders_per_batch"]:
                orders.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": 3000,
                })
                sold.add(mint)

    for event in batch["events"]:
        mint = event["mint"]
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        p = price(curve)
        if p > 0:
            first_price.setdefault(mint, p)
        if mint in bought or mint in state.positions:
            continue
        if curve.trades < MIN_TRADES or p <= first_price.get(mint, p):
            continue
        cap = state.max_buy_lamports(mint)
        amount = min(cap, STAKE)
        if amount < makefun_bot.LAMPORTS_PER_SOL // 100:
            continue
        if len(orders) >= caps["max_orders_per_batch"] or slots <= 0:
            continue
        if free < amount + tx:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": 3000,
        })
        bought.add(mint)
        free -= amount + tx
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
