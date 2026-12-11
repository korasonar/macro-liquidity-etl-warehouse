-- BigQuery Medallion Architecture: Macro Liquidity & Risk Regime Mart
-- Layer 1 (Raw): warehouse.raw_macro_series
-- Layer 2 (Mart): warehouse.mart_macro_liquidity_regime

CREATE OR REPLACE VIEW `warehouse.mart_macro_liquidity_regime` AS
WITH staged_metrics AS (
  SELECT
    PARSE_DATE('%Y-%m-%d', observation_date) AS obs_date,
    CAST(fed_funds_rate_pct AS FLOAT64) AS fed_rate_pct,
    CAST(usd_broad_index AS FLOAT64) AS dxy_proxy,
    CAST(fed_total_assets_musd AS FLOAT64) AS fed_assets_musd,
    LAG(CAST(usd_broad_index AS FLOAT64), 7) OVER (ORDER BY observation_date) AS dxy_7d_ago,
    AVG(CAST(usd_broad_index AS FLOAT64)) OVER (
      ORDER BY observation_date
      ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
    ) AS dxy_14d_sma
  FROM
    `warehouse.raw_macro_series`
  WHERE
    observation_date IS NOT NULL
)
SELECT
  obs_date,
  fed_rate_pct,
  dxy_proxy,
  ROUND(dxy_14d_sma, 3) AS dxy_14d_sma,
  ROUND(dxy_proxy - COALESCE(dxy_7d_ago, dxy_proxy), 3) AS dxy_7d_momentum,
  fed_assets_musd,
  CASE
    WHEN dxy_proxy < dxy_14d_sma AND fed_rate_pct <= 4.25 THEN 'FAVORABLE_RISK_LIQUIDITY'
    WHEN dxy_proxy > dxy_14d_sma THEN 'TIGHTENING_HEADWIND'
    ELSE 'NEUTRAL_TRANSITION'
  END AS macro_regime_signal
FROM
  staged_metrics
ORDER BY
  obs_date DESC;