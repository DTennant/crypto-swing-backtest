#!/usr/bin/env python3
"""
Run backtests and output results.

Usage:
    python backtest.py                          # Run all strategies on all coins
    python backtest.py --coins BTC ETH          # Specific coins
    python backtest.py --strategies fixed_threshold grid_trading
    python backtest.py --capital 1000           # Change starting capital
    python backtest.py --params '{"sell_pct": 0.05}'  # Override params
    python backtest.py --json                   # JSON output (for programmatic use)
"""

import argparse
import csv
import json
import os
import sys
from pathlib import Path

from strategies import STRATEGIES, DEFAULT_PARAMS

DATA_DIR = Path(__file__).parent / "data"

COIN_FILES = {
    "BTC": "btc_usd.csv",
    "ETH": "eth_usd.csv",
    "SOL": "sol_usd.csv",
    "XRP": "xrp_usd.csv",
    "DOGE": "doge_usd.csv",
}


def load_prices(coin: str) -> list[dict]:
    """Load price data from CSV."""
    path = DATA_DIR / COIN_FILES[coin]
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}. Run download_data.py first.")
    with open(path) as f:
        reader = csv.DictReader(f)
        prices = []
        for row in reader:
            prices.append({
                "date": row["date"],
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
            })
    return prices


def max_drawdown(equity_curve: list[float]) -> float:
    """Calculate maximum drawdown."""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for v in equity_curve:
        if v > peak:
            peak = v
        dd = (peak - v) / peak if peak > 0 else 0
        max_dd = max(max_dd, dd)
    return max_dd


def annualized_return(final: float, initial: float, days: int) -> float:
    """Calculate annualized return."""
    if initial <= 0 or days <= 0:
        return 0.0
    years = days / 365.0
    return (final / initial) ** (1.0 / years) - 1.0


def run_backtest(coin: str, strategy_name: str, params: dict | None = None,
                 capital: float = 10_000.0) -> dict:
    """Run a single backtest."""
    prices = load_prices(coin)
    strategy_fn = STRATEGIES[strategy_name]
    
    # Merge default params with overrides
    merged_params = {**DEFAULT_PARAMS.get(strategy_name, {}), **(params or {})}
    
    result = strategy_fn(prices, merged_params)
    
    # Scale to requested capital
    scale = capital / 10_000.0
    final_value = result["final_value"] * scale
    equity = [v * scale for v in result["equity_curve"]]
    
    days = len(prices)
    annual_ret = annualized_return(final_value, capital, days)
    mdd = max_drawdown(equity)
    sharpe_like = annual_ret / mdd if mdd > 0.01 else annual_ret * 10
    
    return {
        "coin": coin,
        "strategy": strategy_name,
        "params": merged_params,
        "capital": capital,
        "final_value": round(final_value, 2),
        "profit": round(final_value - capital, 2),
        "annual_return_pct": round(annual_ret * 100, 2),
        "max_drawdown_pct": round(mdd * 100, 2),
        "sharpe_like": round(sharpe_like, 3),
        "trades": result["trades"],
        "days": days,
        "start_date": prices[0]["date"],
        "end_date": prices[-1]["date"],
    }


def main():
    parser = argparse.ArgumentParser(description="Crypto Swing Backtest")
    parser.add_argument("--coins", nargs="+", default=list(COIN_FILES.keys()),
                        help="Coins to test (default: all)")
    parser.add_argument("--strategies", nargs="+", default=list(STRATEGIES.keys()),
                        help="Strategies to test (default: all)")
    parser.add_argument("--capital", type=float, default=1000.0,
                        help="Starting capital (default: 1000)")
    parser.add_argument("--params", type=str, default=None,
                        help="JSON string of param overrides (applied to all strategies)")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON")
    args = parser.parse_args()

    param_overrides = json.loads(args.params) if args.params else {}
    
    all_results = []
    for coin in args.coins:
        for strat in args.strategies:
            try:
                result = run_backtest(coin, strat, param_overrides, args.capital)
                all_results.append(result)
            except Exception as e:
                print(f"ERROR: {coin}/{strat}: {e}", file=sys.stderr)

    if args.json:
        print(json.dumps(all_results, indent=2))
        return

    # ── Pretty print ────────────────────────────────────────────
    
    # Per-coin tables
    for coin in args.coins:
        coin_results = [r for r in all_results if r["coin"] == coin]
        if not coin_results:
            continue
        
        print(f"\n{'━' * 90}")
        print(f"  {coin} | {coin_results[0]['start_date']} → {coin_results[0]['end_date']} ({coin_results[0]['days']} days)")
        print(f"{'━' * 90}")
        print(f"{'Strategy':<24} {'Annual':>8} {'Final':>10} {'Profit':>10} {'Trades':>7} {'MaxDD':>7} {'Sharpe':>7}")
        print(f"{'─' * 24} {'─' * 8} {'─' * 10} {'─' * 10} {'─' * 7} {'─' * 7} {'─' * 7}")
        
        for r in sorted(coin_results, key=lambda x: x["annual_return_pct"], reverse=True):
            print(f"{r['strategy']:<24} {r['annual_return_pct']:>7.1f}% "
                  f"${r['final_value']:>9.2f} "
                  f"${r['profit']:>+9.2f} "
                  f"{r['trades']:>6} "
                  f"{r['max_drawdown_pct']:>6.1f}% "
                  f"{r['sharpe_like']:>6.2f}")

    # ── Summary ─────────────────────────────────────────────────
    
    print(f"\n\n{'═' * 90}")
    print(f"  SUMMARY — £{args.capital:.0f} invested, equal-weight across {len(args.coins)} coins")
    print(f"{'═' * 90}")
    
    per_coin_capital = args.capital / len(args.coins)
    strat_totals = {}
    for r in all_results:
        strat = r["strategy"]
        if strat not in strat_totals:
            strat_totals[strat] = {"total_final": 0, "total_trades": 0, "count": 0,
                                    "annual_sum": 0, "mdd_sum": 0, "sharpe_sum": 0}
        s = strat_totals[strat]
        s["total_final"] += r["final_value"]
        s["total_trades"] += r["trades"]
        s["count"] += 1
        s["annual_sum"] += r["annual_return_pct"]
        s["mdd_sum"] += r["max_drawdown_pct"]
        s["sharpe_sum"] += r["sharpe_like"]

    print(f"{'Strategy':<24} {'Avg Annual':>10} {'Total Final':>12} {'Total Profit':>13} {'Trades':>7} {'Avg Sharpe':>11}")
    print(f"{'─' * 24} {'─' * 10} {'─' * 12} {'─' * 13} {'─' * 7} {'─' * 11}")
    
    rows = []
    for strat, s in strat_totals.items():
        n = s["count"]
        rows.append((strat, s["annual_sum"] / n, s["total_final"],
                      s["total_final"] - args.capital, s["total_trades"], s["sharpe_sum"] / n))
    
    for strat, avg_ann, total_final, total_profit, trades, avg_sharpe in sorted(rows, key=lambda x: x[1], reverse=True):
        print(f"{strat:<24} {avg_ann:>9.1f}% ${total_final:>11.2f} ${total_profit:>+12.2f} {trades:>6} {avg_sharpe:>10.2f}")

    # ── Best per coin ───────────────────────────────────────────
    
    print(f"\n{'─' * 90}")
    print("Best strategy per coin (excluding buy & hold):")
    for coin in args.coins:
        coin_results = [r for r in all_results if r["coin"] == coin and r["strategy"] != "buy_and_hold"]
        if coin_results:
            best = max(coin_results, key=lambda r: r["annual_return_pct"])
            bh = next((r for r in all_results if r["coin"] == coin and r["strategy"] == "buy_and_hold"), None)
            bh_ann = bh["annual_return_pct"] if bh else 0
            excess = best["annual_return_pct"] - bh_ann
            print(f"  {coin:<6} → {best['strategy']:<24} {best['annual_return_pct']:>7.1f}% "
                  f"(B&H: {bh_ann:>6.1f}%, excess: {excess:>+6.1f}%)")


if __name__ == "__main__":
    main()
