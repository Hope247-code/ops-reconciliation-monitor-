# 🔍 Ops Reconciliation Monitor

Automated trade and cash break detection pipeline with root-cause classification
and a structured Excel/CSV report ready for Power BI or ops dashboards.

Inspired by reconciliation work in financial operations — identifying, classifying,
and prioritising discrepancies between internal books and custodian records before
they become material risk events.

---

## What it does

```
Raw trade & cash data
        │
        ▼
┌─────────────────────┐
│  Break Detection    │  Flags notional/amount mismatches beyond tolerance
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  Root-Cause         │  Classifies each break: rounding, failed settlement,
│  Classification     │  duplicate, FX conversion, corporate action lag, etc.
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  Priority Scoring   │  Assigns High / Medium / Low based on exposure size
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  Excel + CSV Report │  KPI summary, break detail sheets, Power BI-ready CSVs
└─────────────────────┘
```

---

## Project structure

```
ops-reconciliation-monitor/
├── data/
│   ├── trades.csv               # Generated sample trade data (500 records)
│   └── cash_movements.csv       # Generated sample cash data (300 records)
├── notebooks/
│   └── analysis.ipynb           # Exploratory analysis & visualisations
├── reports/                     # Output reports (gitignored in production)
│   ├── recon_report_<ts>.xlsx
│   ├── trade_breaks_latest.csv
│   └── cash_breaks_latest.csv
├── src/
│   ├── generate_sample_data.py  # Sample data generator
│   └── reconciliation_engine.py # Core pipeline
├── requirements.txt
└── README.md
```

---

## Quickstart

```bash
# 1. Clone and install
git clone https://github.com/hopeessien/ops-reconciliation-monitor.git
cd ops-reconciliation-monitor
pip install -r requirements.txt

# 2. Generate sample data
python src/generate_sample_data.py

# 3. Run the reconciliation pipeline
python src/reconciliation_engine.py
```

Console output:
```
════════════════════════════════════════════════════════════
  OPS RECONCILIATION MONITOR — RUN SUMMARY
════════════════════════════════════════════════════════════
  Run timestamp      : 2026-04-27 09:14:32

  TRADE BREAKS
    Total trades     : 500
    Breaks detected  : 61  (12.2%)
    High priority    : 8
    Total exposure   : 1,482,341.50

  CASH BREAKS
    Total movements  : 300
    Breaks detected  : 30  (10.0%)
    High priority    : 4
    Total exposure   : 312,891.20

  TOP TRADE BREAK CAUSES:
    [High  ] Large Notional Mismatch — Potential Duplicate     n=  8  Σ=   941,234.00
    [Medium] Price / Quantity Discrepancy                       n= 22  Σ=   389,112.40
    [Low   ] Rounding / FX Conversion                          n= 18  Σ=    92,110.30
════════════════════════════════════════════════════════════
```

---

## Report outputs

The pipeline writes to `reports/`:

| File | Contents |
|---|---|
| `recon_report_<timestamp>.xlsx` | KPI Summary, Trade Breaks, Cash Breaks, Summaries |
| `trade_breaks_latest.csv` | Latest trade break detail (Power BI ready) |
| `cash_breaks_latest.csv` | Latest cash break detail (Power BI ready) |

---

## Break classification logic

| Category | Trigger |
|---|---|
| Failed Settlement | Trade status = Failed |
| Cancelled Trade — Custodian Not Updated | Trade status = Cancelled |
| Large Notional Mismatch — Potential Duplicate | Diff > £100k |
| Accrued Interest / Coupon Adjustment | Fixed Income + mid-range diff |
| Price / Quantity Discrepancy | Equity, diff > tolerance |
| Rounding / FX Conversion | Diff < 0.5% of notional |
| Corporate Action / Income Processing Lag | Dividend or Coupon cash moves |
| Fee Calculation Difference | Fee-type cash moves |

---

## Requirements

```
pandas>=1.5
numpy>=1.23
openpyxl>=3.0
matplotlib>=3.6
```

---

## Author

**Hope Essien** — Operations Data Analyst  
[nmaessien92@gmail.com](mailto:nmaessien92@gmail.com) · [LinkedIn](https://linkedin.com/in/hopeessien)
