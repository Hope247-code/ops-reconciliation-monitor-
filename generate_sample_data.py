"""
generate_sample_data.py
Generates realistic sample trade and cash data for testing the reconciliation monitor.
Run this once before using the pipeline.
"""

import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta
import random

random.seed(42)
np.random.seed(42)

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

INSTRUMENTS = [
    ("AAPL", "Equity"), ("MSFT", "Equity"), ("GOOGL", "Equity"),
    ("US10Y", "Fixed Income"), ("US2Y", "Fixed Income"), ("UK10Y", "Fixed Income"),
    ("IBM", "Equity"), ("GS", "Equity"), ("JPM", "Equity"),
    ("EUR5Y", "Fixed Income"), ("DE10Y", "Fixed Income"),
]
COUNTERPARTIES = ["Goldman Sachs", "JP Morgan", "Barclays", "Deutsche Bank", "HSBC", "Citi"]
CURRENCIES = ["USD", "GBP", "EUR"]
STATUSES = ["Settled", "Pending", "Failed", "Cancelled"]


def random_date(start_days_ago=30):
    base = datetime.today()
    return base - timedelta(days=random.randint(0, start_days_ago))


def generate_trades(n=500):
    rows = []
    for i in range(n):
        instrument, asset_class = random.choice(INSTRUMENTS)
        side = random.choice(["Buy", "Sell"])
        quantity = round(random.uniform(100, 50000), 0)
        price = round(random.uniform(10, 500), 4)
        notional = round(quantity * price, 2)
        ccy = random.choice(CURRENCIES)
        status = np.random.choice(
            STATUSES, p=[0.72, 0.15, 0.08, 0.05]
        )
        trade_date = random_date(30)
        settle_date = trade_date + timedelta(days=2)

        # Introduce deliberate discrepancies on ~12% of trades
        internal_notional = notional
        custodian_notional = notional
        if random.random() < 0.12:
            custodian_notional = round(notional * random.uniform(0.95, 1.05), 2)

        rows.append({
            "trade_id": f"TRD-{10000 + i}",
            "instrument": instrument,
            "asset_class": asset_class,
            "side": side,
            "quantity": quantity,
            "price": price,
            "currency": ccy,
            "counterparty": random.choice(COUNTERPARTIES),
            "trade_date": trade_date.strftime("%Y-%m-%d"),
            "settle_date": settle_date.strftime("%Y-%m-%d"),
            "status": status,
            "internal_notional": internal_notional,
            "custodian_notional": custodian_notional,
        })
    return pd.DataFrame(rows)


def generate_cash_movements(n=300):
    rows = []
    for i in range(n):
        amount = round(random.uniform(1000, 2_000_000), 2)
        ccy = random.choice(CURRENCIES)
        move_date = random_date(30)

        internal_amount = amount
        custodian_amount = amount
        if random.random() < 0.10:
            custodian_amount = round(amount * random.uniform(0.97, 1.03), 2)

        rows.append({
            "movement_id": f"CASH-{20000 + i}",
            "counterparty": random.choice(COUNTERPARTIES),
            "currency": ccy,
            "movement_date": move_date.strftime("%Y-%m-%d"),
            "move_type": random.choice(["Settlement", "Dividend", "Coupon", "Fee"]),
            "internal_amount": internal_amount,
            "custodian_amount": custodian_amount,
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    trades = generate_trades(500)
    cash = generate_cash_movements(300)

    trades.to_csv(os.path.join(OUTPUT_DIR, "trades.csv"), index=False)
    cash.to_csv(os.path.join(OUTPUT_DIR, "cash_movements.csv"), index=False)

    print(f"✅ Generated {len(trades)} trades → data/trades.csv")
    print(f"✅ Generated {len(cash)} cash movements → data/cash_movements.csv")
