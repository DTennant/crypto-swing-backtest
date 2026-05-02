# Crypto Swing Backtest

Backtest framework for crypto swing trading strategies. Pure data + strategy logic, no exchange connections.

## Quick Start

```bash
# 1. Download historical data (5 years, daily OHLCV)
python download_data.py

# 2. Run all strategies on all coins
python backtest.py

# 3. Run specific strategies/coins with custom capital
python backtest.py --coins BTC SOL --strategies fixed_threshold grid_trading --capital 1000

# 4. Evaluate a single strategy (returns JSON with score)
python evaluate.py --strategy fixed_threshold --params '{"sell_pct": 0.05, "rebuy_dip_pct": 0.03}'

# 5. Get JSON output for programmatic use
python backtest.py --json > results.json
```

## Structure

```
├── download_data.py     # Fetch OHLCV data from Yahoo Finance → data/*.csv
├── strategies.py        # All strategy implementations + indicator library
├── backtest.py          # Run backtests, pretty-print results
├── evaluate.py          # Single-strategy evaluation (objective function for optimization)
└── data/                # CSV price data (gitignored, regenerate with download_data.py)
    ├── btc_usd.csv
    ├── eth_usd.csv
    ├── sol_usd.csv
    ├── xrp_usd.csv
    └── doge_usd.csv
```

## Strategies

| Strategy | Description | Key Parameters |
|----------|-------------|----------------|
| `buy_and_hold` | Baseline — buy day 1, hold forever | — |
| `fixed_threshold` | Sell when up X%, rebuy when down Y% or flat N days | `sell_pct`, `rebuy_dip_pct`, `flat_days` |
| `trailing_stop` | Sell when price drops X% from peak since buy | `trail_pct`, `rebuy_dip_pct`, `flat_days` |
| `rsi_swing` | Sell when RSI overbought + profitable, buy when oversold | `rsi_sell`, `rsi_buy`, `min_gain` |
| `bollinger_mean_revert` | Sell near upper Bollinger Band, buy near lower | `period`, `num_std` |
| `adaptive_volatility` | Like fixed_threshold but scales with ATR | `base_sell_pct`, `base_rebuy_pct`, `atr_period` |
| `ma_crossover_swing` | Only hold when fast MA > slow MA | `fast_period`, `slow_period`, `sell_pct` |
| `dca_swing` | Periodic small buys + sell on threshold | `sell_pct`, `dca_interval`, `dca_pct` |
| `grid_trading` | Place buy/sell at fixed % intervals | `grid_pct`, `levels` |

## Optimization with Weco

`evaluate.py` is designed as an objective function. It outputs a JSON with a `score` field:

```
score = avg_annual_return - 0.5 * avg_max_drawdown + 10 * sharpe_like
```

Higher score = better risk-adjusted returns. You can optimize strategy parameters to maximize this score.

```bash
# Example: evaluate and get score
python evaluate.py --strategy adaptive_volatility \
  --params '{"base_sell_pct": 0.04, "base_rebuy_pct": 0.02, "atr_period": 20}'
```

## Adding New Strategies

1. Add your strategy function to `strategies.py`:
   ```python
   def my_strategy(prices: list[dict], params: dict | None = None) -> dict:
       # prices: list of {date, open, high, low, close, volume}
       # Must return: {final_value: float, trades: int, equity_curve: list[float]}
       ...
   ```

2. Register it in `STRATEGIES` and `DEFAULT_PARAMS` at the bottom of `strategies.py`.

3. Run: `python backtest.py --strategies my_strategy`

## Coins

Default: BTC, ETH, SOL, XRP, DOGE. To add more:
1. Add the Yahoo Finance symbol to `COINS` in `download_data.py`
2. Add the mapping to `COIN_FILES` in `backtest.py` and `evaluate.py`
3. Re-run `download_data.py`

## Dependencies

None — pure Python 3.10+ stdlib only. No pip install needed.
