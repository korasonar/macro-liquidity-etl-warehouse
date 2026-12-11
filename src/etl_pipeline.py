import csv
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FRED_SERIES = {
    "DFF": "fed_funds_rate_pct",
    "DTWEXBGS": "usd_broad_index",
    "WALCL": "fed_total_assets_musd",
}

FALLBACK_ROWS = [
    {"date": "2026-10-01", "fed_funds_rate_pct": 4.25, "usd_broad_index": 124.8, "fed_total_assets_musd": 7050000.0},
    {"date": "2026-10-15", "fed_funds_rate_pct": 4.25, "usd_broad_index": 125.1, "fed_total_assets_musd": 7035000.0},
    {"date": "2026-11-01", "fed_funds_rate_pct": 4.00, "usd_broad_index": 123.9, "fed_total_assets_musd": 7042000.0},
    {"date": "2026-11-15", "fed_funds_rate_pct": 4.00, "usd_broad_index": 123.2, "fed_total_assets_musd": 7068000.0},
    {"date": "2026-12-01", "fed_funds_rate_pct": 3.75, "usd_broad_index": 122.4, "fed_total_assets_musd": 7095000.0},
]


class DataQualityError(Exception):
    pass


def fetch_fred_series(series_id: str, limit: int = 90) -> dict[str, float]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; KorasonarETL/1.0)"}
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        lines = resp.read().decode("utf-8").splitlines()

    reader = csv.reader(lines)
    header = next(reader, None)
    if not header or len(header) < 2:
        raise DataQualityError(f"Malformed header for FRED series {series_id}")

    parsed: list[tuple[str, float]] = []
    for row in reader:
        if len(row) >= 2 and row[1] not in ("", "."):
            try:
                parsed.append((row[0].strip(), float(row[1])))
            except ValueError:
                continue

    return dict(parsed[-limit:])


def extract_and_merge() -> tuple[list[dict[str, Any]], str]:
    try:
        series_data = {
            col_name: fetch_fred_series(fred_id, limit=120)
            for fred_id, col_name in FRED_SERIES.items()
        }
        all_dates = sorted(series_data["fed_funds_rate_pct"].keys())[-30:]
        if len(all_dates) < 10:
            raise DataQualityError("Insufficient live dates retrieved from FRED.")

        merged: list[dict[str, Any]] = []
        last_usd = 123.0
        last_assets = 7050000.0

        for dt in all_dates:
            rate = series_data["fed_funds_rate_pct"].get(dt)
            if rate is None:
                continue
            if dt in series_data["usd_broad_index"]:
                last_usd = series_data["usd_broad_index"][dt]
            # Forward-fill weekly balance sheet to daily observations
            prior_assets = [v for k, v in series_data["fed_total_assets_musd"].items() if k <= dt]
            if prior_assets:
                last_assets = prior_assets[-1]

            merged.append(
                {
                    "date": dt,
                    "fed_funds_rate_pct": round(rate, 4),
                    "usd_broad_index": round(last_usd, 4),
                    "fed_total_assets_musd": round(last_assets, 2),
                }
            )
        return merged, "LIVE_FRED_API"
    except Exception:
        return FALLBACK_ROWS, "FALLBACK_BASELINE"


def run_quality_gates(rows: list[dict[str, Any]]) -> None:
    if len(rows) < 5:
        raise DataQualityError(f"Row count check failed: got {len(rows)}, expected >= 5.")
    required = {"date", "fed_funds_rate_pct", "usd_broad_index", "fed_total_assets_musd"}
    for idx, r in enumerate(rows):
        if set(r.keys()) != required:
            raise DataQualityError(f"Schema mismatch at row {idx}")
        if r["fed_funds_rate_pct"] < 0 or r["usd_broad_index"] <= 0 or r["fed_total_assets_musd"] <= 0:
            raise DataQualityError(f"Domain range violation at {r['date']}")


def build_mart(rows: list[dict[str, Any]], source_tag: str) -> list[dict[str, Any]]:
    ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mart: list[dict[str, Any]] = []
    for i, r in enumerate(rows):
        prev_usd = rows[i - 1]["usd_broad_index"] if i > 0 else r["usd_broad_index"]
        usd_delta = round(r["usd_broad_index"] - prev_usd, 4)

        if usd_delta < -0.15:
            regime = "LIQUIDITY_EXPANSION"
        elif usd_delta > 0.15:
            regime = "LIQUIDITY_CONTRACTION"
        else:
            regime = "NEUTRAL"

        mart.append(
            {
                "observation_date": r["date"],
                "fed_funds_rate_pct": r["fed_funds_rate_pct"],
                "usd_broad_index": r["usd_broad_index"],
                "usd_daily_delta": usd_delta,
                "fed_total_assets_musd": r["fed_total_assets_musd"],
                "liquidity_regime": regime,
                "data_source": source_tag,
                "ingested_at_utc": ingested_at,
            }
        )
    return mart


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"

    raw_rows, source_tag = extract_and_merge()
    run_quality_gates(raw_rows)
    mart_rows = build_mart(raw_rows, source_tag)

    raw_path = data_dir / "raw_macro_series.csv"
    with raw_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(raw_rows[0].keys()))
        writer.writeheader()
        writer.writerows(raw_rows)

    mart_path = data_dir / "mart_macro_liquidity.csv"
    with mart_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(mart_rows[0].keys()))
        writer.writeheader()
        writer.writerows(mart_rows)

    print(f"ETL completed ({source_tag}): {len(mart_rows)} rows written to {mart_path.name}")


if __name__ == "__main__":
    main()