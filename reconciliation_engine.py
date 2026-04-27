"""
reconciliation_engine.py

Automated trade and cash break detection pipeline.
Identifies discrepancies between internal books and custodian records,
classifies breaks by root-cause category, and produces a structured
summary ready for Power BI or Excel reporting.

Usage:
    python src/reconciliation_engine.py
"""

import pandas as pd
import numpy as np
import os
import logging
from datetime import datetime

# ── Logging setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR   = os.path.join(BASE_DIR, "data")
REPORT_DIR = os.path.join(BASE_DIR, "reports")
os.makedirs(REPORT_DIR, exist_ok=True)

# ── Thresholds ────────────────────────────────────────────────────────────────
TOLERANCE_PCT   = 0.001   # 0.1% — notional differences within this are ignored
TOLERANCE_ABS   = 0.01    # £/$/€ 0.01 minimum absolute tolerance


# ─────────────────────────────────────────────────────────────────────────────
# 1. DATA LOADING
# ─────────────────────────────────────────────────────────────────────────────

def load_data():
    log.info("Loading trade and cash data …")
    trades_path = os.path.join(DATA_DIR, "trades.csv")
    cash_path   = os.path.join(DATA_DIR, "cash_movements.csv")

    if not os.path.exists(trades_path) or not os.path.exists(cash_path):
        raise FileNotFoundError(
            "Sample data not found. Run: python src/generate_sample_data.py"
        )

    trades = pd.read_csv(trades_path, parse_dates=["trade_date", "settle_date"])
    cash   = pd.read_csv(cash_path,   parse_dates=["movement_date"])

    log.info(f"  Trades loaded:          {len(trades):,}")
    log.info(f"  Cash movements loaded:  {len(cash):,}")
    return trades, cash


# ─────────────────────────────────────────────────────────────────────────────
# 2. BREAK DETECTION
# ─────────────────────────────────────────────────────────────────────────────

def detect_trade_breaks(trades: pd.DataFrame) -> pd.DataFrame:
    """Flag trades where internal and custodian notionals diverge."""
    df = trades.copy()
    df["notional_diff"]     = df["custodian_notional"] - df["internal_notional"]
    df["notional_diff_pct"] = (
        df["notional_diff"].abs() / df["internal_notional"].replace(0, np.nan)
    )

    df["is_break"] = (
        (df["notional_diff"].abs() > TOLERANCE_ABS) &
        (df["notional_diff_pct"] > TOLERANCE_PCT)
    )

    breaks = df[df["is_break"]].copy()
    log.info(f"  Trade breaks detected:  {len(breaks):,}  ({len(breaks)/len(df)*100:.1f}% of trades)")
    return breaks


def detect_cash_breaks(cash: pd.DataFrame) -> pd.DataFrame:
    """Flag cash movements where internal and custodian amounts diverge."""
    df = cash.copy()
    df["amount_diff"]     = df["custodian_amount"] - df["internal_amount"]
    df["amount_diff_pct"] = (
        df["amount_diff"].abs() / df["internal_amount"].replace(0, np.nan)
    )

    df["is_break"] = (
        (df["amount_diff"].abs() > TOLERANCE_ABS) &
        (df["amount_diff_pct"] > TOLERANCE_PCT)
    )

    breaks = df[df["is_break"]].copy()
    log.info(f"  Cash breaks detected:   {len(breaks):,}  ({len(breaks)/len(df)*100:.1f}% of cash movements)")
    return breaks


# ─────────────────────────────────────────────────────────────────────────────
# 3. ROOT-CAUSE CLASSIFICATION
# ─────────────────────────────────────────────────────────────────────────────

def classify_trade_break(row) -> str:
    """
    Heuristic root-cause classification for trade breaks.
    In production this would be enriched with system-of-record metadata.
    """
    diff_pct = row["notional_diff_pct"]
    diff_abs = abs(row["notional_diff"])

    if row["status"] == "Failed":
        return "Failed Settlement"
    if row["status"] == "Cancelled":
        return "Cancelled Trade — Custodian Not Updated"
    if diff_pct < 0.005:
        return "Rounding / FX Conversion"
    if diff_abs > 100_000:
        return "Large Notional Mismatch — Potential Duplicate"
    if row["asset_class"] == "Fixed Income":
        return "Accrued Interest / Coupon Adjustment"
    return "Price / Quantity Discrepancy"


def classify_cash_break(row) -> str:
    diff_pct = row["amount_diff_pct"]

    if row["move_type"] == "Fee":
        return "Fee Calculation Difference"
    if row["move_type"] in ("Dividend", "Coupon"):
        return "Corporate Action / Income Processing Lag"
    if diff_pct < 0.005:
        return "Rounding / FX Conversion"
    return "Settlement Amount Mismatch"


def apply_classifications(trade_breaks, cash_breaks):
    trade_breaks["root_cause"] = trade_breaks.apply(classify_trade_break, axis=1)
    cash_breaks["root_cause"]  = cash_breaks.apply(classify_cash_break,  axis=1)
    return trade_breaks, cash_breaks


# ─────────────────────────────────────────────────────────────────────────────
# 4. RISK SCORING
# ─────────────────────────────────────────────────────────────────────────────

def score_trade_breaks(breaks: pd.DataFrame) -> pd.DataFrame:
    """
    Assign a priority score (1–3) to each break.
    3 = High priority (investigate today)
    2 = Medium
    1 = Low / likely auto-resolves
    """
    def _score(row):
        if abs(row["notional_diff"]) > 50_000 or row["status"] == "Failed":
            return 3
        if abs(row["notional_diff"]) > 5_000:
            return 2
        return 1

    breaks["priority"] = breaks.apply(_score, axis=1)
    priority_labels = {3: "High", 2: "Medium", 1: "Low"}
    breaks["priority_label"] = breaks["priority"].map(priority_labels)
    return breaks


def score_cash_breaks(breaks: pd.DataFrame) -> pd.DataFrame:
    def _score(row):
        if abs(row["amount_diff"]) > 100_000:
            return 3
        if abs(row["amount_diff"]) > 10_000:
            return 2
        return 1

    breaks["priority"] = breaks.apply(_score, axis=1)
    priority_labels = {3: "High", 2: "Medium", 1: "Low"}
    breaks["priority_label"] = breaks["priority"].map(priority_labels)
    return breaks


# ─────────────────────────────────────────────────────────────────────────────
# 5. SUMMARY STATISTICS
# ─────────────────────────────────────────────────────────────────────────────

def build_summary(trade_breaks, cash_breaks, all_trades, all_cash):
    trade_summary = (
        trade_breaks.groupby(["root_cause", "priority_label"])
        .agg(
            count=("trade_id", "count"),
            total_diff=("notional_diff", lambda x: x.abs().sum()),
            avg_diff=("notional_diff", lambda x: x.abs().mean()),
        )
        .reset_index()
        .sort_values("total_diff", ascending=False)
    )

    cash_summary = (
        cash_breaks.groupby(["root_cause", "priority_label"])
        .agg(
            count=("movement_id", "count"),
            total_diff=("amount_diff", lambda x: x.abs().sum()),
            avg_diff=("amount_diff", lambda x: x.abs().mean()),
        )
        .reset_index()
        .sort_values("total_diff", ascending=False)
    )

    kpis = {
        "run_timestamp":          datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_trades":           len(all_trades),
        "trade_breaks":           len(trade_breaks),
        "trade_break_rate_pct":   round(len(trade_breaks) / len(all_trades) * 100, 2),
        "high_priority_trades":   len(trade_breaks[trade_breaks["priority"] == 3]),
        "total_cash":             len(all_cash),
        "cash_breaks":            len(cash_breaks),
        "cash_break_rate_pct":    round(len(cash_breaks) / len(all_cash) * 100, 2),
        "high_priority_cash":     len(cash_breaks[cash_breaks["priority"] == 3]),
        "total_trade_exposure":   round(trade_breaks["notional_diff"].abs().sum(), 2),
        "total_cash_exposure":    round(cash_breaks["amount_diff"].abs().sum(), 2),
    }

    return trade_summary, cash_summary, kpis


# ─────────────────────────────────────────────────────────────────────────────
# 6. REPORTING
# ─────────────────────────────────────────────────────────────────────────────

def export_reports(trade_breaks, cash_breaks, trade_summary, cash_summary, kpis):
    timestamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_path = os.path.join(REPORT_DIR, f"recon_report_{timestamp}.xlsx")

    kpi_df = pd.DataFrame([kpis]).T.reset_index()
    kpi_df.columns = ["Metric", "Value"]

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        kpi_df.to_excel(writer, sheet_name="KPI Summary", index=False)
        trade_breaks.to_excel(writer, sheet_name="Trade Breaks", index=False)
        cash_breaks.to_excel(writer, sheet_name="Cash Breaks", index=False)
        trade_summary.to_excel(writer, sheet_name="Trade Break Summary", index=False)
        cash_summary.to_excel(writer, sheet_name="Cash Break Summary", index=False)

    log.info(f"  Report saved → {excel_path}")

    # Also write CSVs for Power BI DirectQuery or further processing
    trade_breaks.to_csv(os.path.join(REPORT_DIR, "trade_breaks_latest.csv"), index=False)
    cash_breaks.to_csv(os.path.join(REPORT_DIR, "cash_breaks_latest.csv"),   index=False)

    return excel_path


def print_console_summary(kpis, trade_summary, cash_summary):
    print("\n" + "═" * 60)
    print("  OPS RECONCILIATION MONITOR — RUN SUMMARY")
    print("═" * 60)
    print(f"  Run timestamp      : {kpis['run_timestamp']}")
    print(f"\n  TRADE BREAKS")
    print(f"    Total trades     : {kpis['total_trades']:,}")
    print(f"    Breaks detected  : {kpis['trade_breaks']:,}  ({kpis['trade_break_rate_pct']}%)")
    print(f"    High priority    : {kpis['high_priority_trades']:,}")
    print(f"    Total exposure   : {kpis['total_trade_exposure']:,.2f}")
    print(f"\n  CASH BREAKS")
    print(f"    Total movements  : {kpis['total_cash']:,}")
    print(f"    Breaks detected  : {kpis['cash_breaks']:,}  ({kpis['cash_break_rate_pct']}%)")
    print(f"    High priority    : {kpis['high_priority_cash']:,}")
    print(f"    Total exposure   : {kpis['total_cash_exposure']:,.2f}")
    print(f"\n  TOP TRADE BREAK CAUSES:")
    for _, row in trade_summary.head(3).iterrows():
        print(f"    [{row['priority_label']:6}] {row['root_cause']:<45}  n={row['count']:>3}  Σ={row['total_diff']:>12,.2f}")
    print(f"\n  TOP CASH BREAK CAUSES:")
    for _, row in cash_summary.head(3).iterrows():
        print(f"    [{row['priority_label']:6}] {row['root_cause']:<45}  n={row['count']:>3}  Σ={row['total_diff']:>12,.2f}")
    print("═" * 60 + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def run():
    log.info("═" * 50)
    log.info("  Starting reconciliation pipeline …")
    log.info("═" * 50)

    trades, cash = load_data()

    log.info("Detecting breaks …")
    trade_breaks = detect_trade_breaks(trades)
    cash_breaks  = detect_cash_breaks(cash)

    log.info("Classifying root causes …")
    trade_breaks, cash_breaks = apply_classifications(trade_breaks, cash_breaks)

    log.info("Scoring by priority …")
    trade_breaks = score_trade_breaks(trade_breaks)
    cash_breaks  = score_cash_breaks(cash_breaks)

    log.info("Building summary …")
    trade_summary, cash_summary, kpis = build_summary(trade_breaks, cash_breaks, trades, cash)

    log.info("Exporting reports …")
    export_reports(trade_breaks, cash_breaks, trade_summary, cash_summary, kpis)

    print_console_summary(kpis, trade_summary, cash_summary)
    log.info("Pipeline complete.")


if __name__ == "__main__":
    run()
