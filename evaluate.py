#!/usr/bin/env python3
"""
Evaluate a single strategy with given parameters.
Designed as the objective function for optimization (e.g., Weco).

Usage:
    python evaluate.py --strategy fixed_threshold --params '{"sell_pct": 0.03, "rebuy_dip_pct": 0.03, "flat_days": 10}'
    python evaluate.py --strategy grid_trading --params '{"grid_pct": 0.05, "levels": 5}' --capital 1000

Output (stdout):
    A single JSON object with the evaluation result, including a "score" field
    that combines return and risk (higher = better).

The score is: annual_return - 0.5 * max_drawdown + 0.1 * sharpe_like
This balances raw return with risk management.
"""

import argparse
import json
import sys
from pathlib import Path

from strategies import STRATEGIES, DEFAULT_PARAMS

# Import backtest utilities
from backtest import load_prices, max_drawdown, annualized_return, COIN_FILES


def evaluate(strategy_name: str, params: dict, coins: list[str] | None = None,
             capital: float = 1000.0) -> dict:
    """
    Evaluate a strategy across coins and return a summary with a scalar score.
    
    Returns:
        dict with keys:
            score (float)             — composite score (higher = better)
            avg_annual_return (float) — average annualized return %
            avg_max_drawdown (float)  — average max drawdown %
            total_profit (float)      — total profit in $
            total_final (float)       — total final value in $
            per_coin (dict)           — per-coin breakdown
    """
    if coins is None:
        coins = list(COIN_FILES.keys())
    
    strategy_fn = STRATEGIES[strategy_name]
    merged_params = {**DEFAULT_PARAMS.get(strategy_name, {}), **params}
    
    per_coin = {}
    total_annual = 0.0
    total_mdd = 0.0
    total_final = 0.0
    per_coin_capital = capital / len(coins)
    
    for coin in coins:
        try:
            prices = load_prices(coin)
            result = strategy_fn(prices, merged_params)
            
            scale = per_coin_capital / 10_000.0
            final = result["final_value"] * scale
            equity = [v * scale for v in result["equity_curve"]]
            days = len(prices)
            annual = annualized_return(final, per_coin_capital, days) * 100
            mdd = max_drawdown(equity) * 100
            sharpe = annual / mdd if mdd > 1 else annual * 0.1
            
            per_coin[coin] = {
                "final_value": round(final, 2),
                "annual_return_pct": round(annual, 2),
                "max_drawdown_pct": round(mdd, 2),
                "sharpe_like": round(sharpe, 3),
                "trades": result["trades"],
            }
            total_annual += annual
            total_mdd += mdd
            total_final += final
        except Exception as e:
            per_coin[coin] = {"error": str(e)}
    
    n = len([c for c in per_coin if "error" not in per_coin[c]])
    if n == 0:
        return {"score": -999, "error": "No valid results"}
    
    avg_annual = total_annual / n
    avg_mdd = total_mdd / n
    avg_sharpe = avg_annual / avg_mdd if avg_mdd > 1 else avg_annual * 0.1
    total_profit = total_final - capital
    
    # Composite score: balance return, risk, and consistency
    score = avg_annual - 0.5 * avg_mdd + 10 * avg_sharpe
    
    return {
        "score": round(score, 4),
        "avg_annual_return_pct": round(avg_annual, 2),
        "avg_max_drawdown_pct": round(avg_mdd, 2),
        "avg_sharpe_like": round(avg_sharpe, 3),
        "total_final": round(total_final, 2),
        "total_profit": round(total_profit, 2),
        "capital": capital,
        "strategy": strategy_name,
        "params": merged_params,
        "per_coin": per_coin,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate a trading strategy")
    parser.add_argument("--strategy", type=str, required=True,
                        choices=list(STRATEGIES.keys()),
                        help="Strategy name")
    parser.add_argument("--params", type=str, default="{}",
                        help="JSON string of strategy parameters")
    parser.add_argument("--coins", nargs="+", default=None,
                        help="Coins to evaluate on (default: all)")
    parser.add_argument("--capital", type=float, default=1000.0,
                        help="Starting capital (default: 1000)")
    args = parser.parse_args()
    
    params = json.loads(args.params)
    result = evaluate(args.strategy, params, args.coins, args.capital)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
