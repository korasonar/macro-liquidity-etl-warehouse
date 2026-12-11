# Macro Liquidity ETL & BigQuery Data Warehouse

Automated end-to-end Data Engineering pipeline ingesting Federal Reserve macroeconomic liquidity indicators (Fed Funds Rate, US Dollar Index, and Fed Balance Sheet Assets) into a layered **Medallion Architecture** (`raw` -> `staging` -> `mart`) with automated Data Quality gates.

## Architecture Overview

```text
[FRED Public Economic Feeds]
       │  (DFF, DTWEXBGS, WALCL)
       ▼
[src/etl_pipeline.py] ──► [Data Quality Gates] (Nulls, Schema, Freshness)
       │
       ├──► [data/raw_macro_series.csv]      (Bronze / Raw Layer)
       └──► [data/mart_macro_liquidity.csv]  (Gold / Analytics Mart)
                                                   │
                                                   ▼
                                     [sql/warehouse_medallion.sql]
                                       (BigQuery Window Models)
```

## Tracked Macro Liquidity Signals

| Series ID | Indicator | Macro Impact on Risk Assets |
| :--- | :--- | :--- |
| `DFF` | Federal Funds Effective Rate (%) | Measures baseline cost of capital and monetary tightening. |
| `DTWEXBGS` | Nominal Broad U.S. Dollar Index | Tracks global USD strength (inverse liquidity pressure on BTC/equities). |
| `WALCL` | Fed Total Assets (Millions USD) | Measures systemic central bank balance sheet expansion/contraction. |

## Data Quality & Engineering Standards

1. **Zero External Dependencies:** Built strictly on Python 3.11+ standard library (`urllib`, `csv`, `statistics`).
2. **Automated Quality Assertions:** Pipeline halts and raises a `DataQualityError` if schema columns drift, record counts drop below threshold, or invalid non-numeric artifacts (`.` missing flags) leak into the staging layer.
3. **CI/CD Orchestration:** Scheduled via GitHub Actions to refresh macroeconomic telemetry automatically.

## Quickstart

```bash
git clone [https://github.com/korasonar/macro-liquidity-etl-warehouse.git](https://github.com/korasonar/macro-liquidity-etl-warehouse.git)
cd macro-liquidity-etl-warehouse
python src/etl_pipeline.py
```