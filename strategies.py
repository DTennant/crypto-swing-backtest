"""
Trading strategies for crypto swing backtest.

Each strategy function takes:
    prices: list[dict]  — daily OHLCV dicts with keys: date, open, high, low, close, volume
    params: dict        — strategy-specific parameters

Each returns:
    dict with:
        final_value: float   — ending portfolio value (starting from $10,000)
        trades: int           — number of round-trip trades
        equity_curve: list    — daily portfolio value
"""

from __future__ import annotations


# ═══════════════════════════════════════════════════════════════════
#  Indicators
# ═══════════════════════════════════════════════════════════════════

def sma(prices: list[dict], period: int) -> float | None:
    if len(prices) < period:
        return None
    return sum(p["close"] for p in prices[-period:]) / period


def ema(prices: list[dict], period: int) -> float | None:
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    val = sum(p["close"] for p in prices[:period]) / period
    for p in prices[period:]:
        val = p["close"] * k + val * (1 - k)
    return val


def rsi(prices: list[dict], period: int = 14) -> float:
    if len(prices) < period + 1:
        return 50.0
    changes = [prices[i]["close"] - prices[i - 1]["close"] for i in range(1, len(prices))]
    recent = changes[-period:]
    gains = [c for c in recent if c > 0]
    losses = [-c for c in recent if c < 0]
    avg_gain = sum(gains) / period if gains else 1e-9
    avg_loss = sum(losses) / period if losses else 1e-9
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def atr(prices: list[dict], period: int = 14) -> float:
    if len(prices) < period + 1:
        return 0.0
    trs = []
    for i in range(1, len(prices)):
        p = prices[i]
        prev_c = prices[i - 1]["close"]
        tr = max(p["high"] - p["low"], abs(p["high"] - prev_c), abs(p["low"] - prev_c))
        trs.append(tr)
    return sum(trs[-period:]) / period


def bollinger_bands(prices: list[dict], period: int = 20, num_std: float = 2.0):
    if len(prices) < period:
        return None, None, None
    closes = [p["close"] for p in prices[-period:]]
    mid = sum(closes) / period
    std = (sum((c - mid) ** 2 for c in closes) / period) ** 0.5
    return mid - num_std * std, mid, mid + num_std * std


# ═══════════════════════════════════════════════════════════════════
#  Strategies
# ═══════════════════════════════════════════════════════════════════

def buy_and_hold(prices: list[dict], params: dict | None = None) -> dict:
    """Baseline: buy on day 1, hold forever."""
    start = 10_000.0
    shares = start / prices[0]["close"]
    equity = [shares * p["close"] for p in prices]
    return {"final_value": equity[-1], "trades": 0, "equity_curve": equity}


def fixed_threshold(prices: list[dict], params: dict | None = None) -> dict:
    """
    Original strategy: sell when up sell_pct, rebuy when down rebuy_dip_pct
    or after flat_days of sideways.

    params:
        sell_pct        (float) — sell threshold, e.g. 0.03
        rebuy_dip_pct   (float) — rebuy dip threshold, e.g. 0.03
        flat_days        (int)  — rebuy after N flat days, e.g. 10
    """
    p = {**{"sell_pct": 0.03, "rebuy_dip_pct": 0.03, "flat_days": 10}, **(params or {})}
    capital = 10_000.0
    shares = capital / prices[0]["close"]
    buy_price = prices[0]["close"]
    holding = True
    cash = 0.0
    sell_price = 0.0
    sell_day = 0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        if holding:
            equity.append(shares * price)
            if (price - buy_price) / buy_price >= p["sell_pct"]:
                cash = shares * price
                sell_price = price
                sell_day = i
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash)
            drop = (price - sell_price) / sell_price
            days = i - sell_day
            if drop <= -p["rebuy_dip_pct"]:
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0
            elif days >= p["flat_days"] and price <= sell_price * (1 + p["sell_pct"] * 0.5):
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0

    final = shares * prices[-1]["close"] if holding else cash
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def trailing_stop(prices: list[dict], params: dict | None = None) -> dict:
    """
    Trailing stop: sell when price drops trail_pct from peak since buy.

    params:
        trail_pct       (float) — trailing stop %, e.g. 0.05
        rebuy_dip_pct   (float) — rebuy dip %, e.g. 0.03
        flat_days        (int)  — rebuy after N flat days
    """
    p = {**{"trail_pct": 0.05, "rebuy_dip_pct": 0.03, "flat_days": 10}, **(params or {})}
    capital = 10_000.0
    shares = capital / prices[0]["close"]
    buy_price = prices[0]["close"]
    peak = buy_price
    holding = True
    cash = 0.0
    sell_price = 0.0
    sell_day = 0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        if holding:
            equity.append(shares * price)
            if price > peak:
                peak = price
            gain = (price - buy_price) / buy_price
            drop_from_peak = (peak - price) / peak
            if gain > 0.01 and drop_from_peak >= p["trail_pct"]:
                cash = shares * price
                sell_price = price
                sell_day = i
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash)
            drop = (price - sell_price) / sell_price
            days = i - sell_day
            if drop <= -p["rebuy_dip_pct"]:
                shares = cash / price
                buy_price = price
                peak = price
                holding = True
                cash = 0
            elif days >= p["flat_days"] and price <= sell_price * 1.01:
                shares = cash / price
                buy_price = price
                peak = price
                holding = True
                cash = 0

    final = shares * prices[-1]["close"] if holding else cash
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def rsi_swing(prices: list[dict], params: dict | None = None) -> dict:
    """
    RSI-based swing: sell when RSI overbought + profitable, buy when oversold.

    params:
        rsi_sell   (float) — sell RSI threshold, e.g. 70
        rsi_buy    (float) — buy RSI threshold, e.g. 35
        min_gain   (float) — minimum gain to sell, e.g. 0.02
    """
    p = {**{"rsi_sell": 70, "rsi_buy": 35, "min_gain": 0.02}, **(params or {})}
    capital = 10_000.0
    shares = capital / prices[0]["close"]
    buy_price = prices[0]["close"]
    holding = True
    cash = 0.0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        lookback = prices[max(0, i - 20) : i + 1]
        cur_rsi = rsi(lookback, 14)

        if holding:
            equity.append(shares * price)
            gain = (price - buy_price) / buy_price
            if cur_rsi >= p["rsi_sell"] and gain >= p["min_gain"]:
                cash = shares * price
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash)
            if cur_rsi <= p["rsi_buy"]:
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0

    final = shares * prices[-1]["close"] if holding else cash
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def bollinger_mean_revert(prices: list[dict], params: dict | None = None) -> dict:
    """
    Bollinger Bands mean reversion: sell near upper band, buy near lower band.

    params:
        period   (int)   — BB period, e.g. 20
        num_std  (float) — number of std devs, e.g. 2.0
    """
    p = {**{"period": 20, "num_std": 2.0}, **(params or {})}
    capital = 10_000.0
    shares = capital / prices[0]["close"]
    buy_price = prices[0]["close"]
    holding = True
    cash = 0.0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        lookback = prices[max(0, i - p["period"] * 2) : i + 1]
        lower, mid, upper = bollinger_bands(lookback, p["period"], p["num_std"])

        if lower is None:
            equity.append(shares * price if holding else cash)
            continue

        if holding:
            equity.append(shares * price)
            gain = (price - buy_price) / buy_price
            if price >= upper and gain > 0.01:
                cash = shares * price
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash)
            if price <= lower:
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0

    final = shares * prices[-1]["close"] if holding else cash
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def adaptive_volatility(prices: list[dict], params: dict | None = None) -> dict:
    """
    Adaptive strategy: adjust sell/rebuy thresholds based on recent volatility (ATR).

    params:
        base_sell_pct    (float) — base sell threshold, e.g. 0.03
        base_rebuy_pct   (float) — base rebuy threshold, e.g. 0.03
        atr_period        (int)  — ATR lookback, e.g. 14
        flat_days          (int) — rebuy after N flat days
    """
    p = {**{"base_sell_pct": 0.03, "base_rebuy_pct": 0.03, "atr_period": 14, "flat_days": 10}, **(params or {})}
    capital = 10_000.0
    shares = capital / prices[0]["close"]
    buy_price = prices[0]["close"]
    holding = True
    cash = 0.0
    sell_price = 0.0
    sell_day = 0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        lookback = prices[max(0, i - p["atr_period"] * 2) : i + 1]
        cur_atr = atr(lookback, p["atr_period"])

        if price > 0 and cur_atr > 0:
            vol_ratio = (cur_atr / price) / 0.03
            vol_ratio = max(0.5, min(3.0, vol_ratio))
        else:
            vol_ratio = 1.0

        sell_thresh = p["base_sell_pct"] * vol_ratio
        rebuy_thresh = p["base_rebuy_pct"] * vol_ratio

        if holding:
            equity.append(shares * price)
            if (price - buy_price) / buy_price >= sell_thresh:
                cash = shares * price
                sell_price = price
                sell_day = i
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash)
            drop = (price - sell_price) / sell_price
            days = i - sell_day
            if drop <= -rebuy_thresh:
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0
            elif days >= p["flat_days"] and price <= sell_price * (1 + sell_thresh * 0.3):
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0

    final = shares * prices[-1]["close"] if holding else cash
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def ma_crossover_swing(prices: list[dict], params: dict | None = None) -> dict:
    """
    MA crossover filter + swing: only hold when fast MA > slow MA.

    params:
        fast_period  (int)   — fast MA period, e.g. 10
        slow_period  (int)   — slow MA period, e.g. 30
        sell_pct     (float) — sell threshold, e.g. 0.03
    """
    p = {**{"fast_period": 10, "slow_period": 30, "sell_pct": 0.03}, **(params or {})}
    capital = 10_000.0
    shares = 0
    buy_price = 0.0
    holding = False
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        lookback = prices[max(0, i - p["slow_period"] * 2) : i + 1]
        fast_ma = sma(lookback, p["fast_period"])
        slow_ma = sma(lookback, p["slow_period"])

        if fast_ma is None or slow_ma is None:
            equity.append(capital if not holding else shares * price)
            continue

        trend_up = fast_ma > slow_ma

        if not holding:
            equity.append(capital)
            if trend_up:
                shares = capital / price
                buy_price = price
                holding = True
                capital = 0
        else:
            equity.append(shares * price)
            gain = (price - buy_price) / buy_price
            if gain >= p["sell_pct"] or (not trend_up and gain > -0.01):
                capital = shares * price
                holding = False
                trades += 1
                shares = 0

    final = shares * prices[-1]["close"] if holding else capital
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def dca_swing(prices: list[dict], params: dict | None = None) -> dict:
    """
    DCA + Swing hybrid: periodic small buys + sell on threshold.

    params:
        sell_pct        (float) — sell threshold, e.g. 0.05
        rebuy_dip_pct   (float) — rebuy dip %, e.g. 0.03
        dca_interval     (int)  — DCA every N days
        dca_pct         (float) — DCA amount as fraction of initial capital
    """
    p = {**{"sell_pct": 0.05, "rebuy_dip_pct": 0.03, "dca_interval": 30, "dca_pct": 0.02}, **(params or {})}
    capital = 10_000.0
    reserve = capital * 0.3
    invest = capital * 0.7
    shares = invest / prices[0]["close"]
    buy_price = prices[0]["close"]
    holding = True
    cash = 0.0
    last_dca = 0
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]

        if holding and i - last_dca >= p["dca_interval"] and reserve > 0:
            dca_amount = min(capital * p["dca_pct"], reserve)
            if dca_amount > 0:
                new_shares = dca_amount / price
                total_cost = shares * buy_price + dca_amount
                shares += new_shares
                buy_price = total_cost / shares
                reserve -= dca_amount
                last_dca = i

        if holding:
            equity.append(shares * price + reserve)
            if (price - buy_price) / buy_price >= p["sell_pct"]:
                cash = shares * price
                holding = False
                trades += 1
                shares = 0
        else:
            equity.append(cash + reserve)
            sell_ref = price  # simplification
            if (price - buy_price) / buy_price <= -p["rebuy_dip_pct"] or (i - last_dca > 60):
                shares = cash / price
                buy_price = price
                holding = True
                cash = 0

    final = (shares * prices[-1]["close"] if holding else cash) + reserve
    return {"final_value": final, "trades": trades, "equity_curve": equity}


def grid_trading(prices: list[dict], params: dict | None = None) -> dict:
    """
    Grid trading: place buy/sell orders at fixed % intervals.

    params:
        grid_pct   (float) — grid spacing %, e.g. 0.03
        levels      (int)  — number of grid levels, e.g. 5
    """
    p = {**{"grid_pct": 0.03, "levels": 5}, **(params or {})}
    capital = 10_000.0
    levels = p["levels"]
    per_level = capital / levels
    price0 = prices[0]["close"]

    grid = []
    for lvl in range(levels):
        target = price0 * (1 - p["grid_pct"] * lvl)
        grid.append({"buy_price": target, "shares": 0, "filled": False,
                      "sell_price": target * (1 + p["grid_pct"])})

    grid[0]["shares"] = per_level / price0
    grid[0]["filled"] = True
    remaining = capital - per_level
    trades = 0
    equity = []

    for i, bar in enumerate(prices):
        price = bar["close"]
        for g in grid:
            if g["filled"] and price >= g["sell_price"]:
                remaining += g["shares"] * price
                g["shares"] = 0
                g["filled"] = False
                g["buy_price"] = price * (1 - p["grid_pct"])
                g["sell_price"] = price
                trades += 1
        for g in grid:
            if not g["filled"] and price <= g["buy_price"] and remaining >= per_level * 0.5:
                buy_amt = min(per_level, remaining)
                g["shares"] = buy_amt / price
                g["filled"] = True
                g["sell_price"] = price * (1 + p["grid_pct"])
                remaining -= buy_amt
        equity.append(remaining + sum(g["shares"] * price for g in grid))

    final = remaining + sum(g["shares"] * prices[-1]["close"] for g in grid)
    return {"final_value": final, "trades": trades, "equity_curve": equity}


# ═══════════════════════════════════════════════════════════════════
#  Registry — easy access by name
# ═══════════════════════════════════════════════════════════════════

STRATEGIES: dict[str, callable] = {
    "buy_and_hold": buy_and_hold,
    "fixed_threshold": fixed_threshold,
    "trailing_stop": trailing_stop,
    "rsi_swing": rsi_swing,
    "bollinger_mean_revert": bollinger_mean_revert,
    "adaptive_volatility": adaptive_volatility,
    "ma_crossover_swing": ma_crossover_swing,
    "dca_swing": dca_swing,
    "grid_trading": grid_trading,
}

# Default parameter sets for each strategy (can be overridden)
DEFAULT_PARAMS: dict[str, dict] = {
    "buy_and_hold": {},
    "fixed_threshold": {"sell_pct": 0.03, "rebuy_dip_pct": 0.03, "flat_days": 10},
    "trailing_stop": {"trail_pct": 0.05, "rebuy_dip_pct": 0.03, "flat_days": 10},
    "rsi_swing": {"rsi_sell": 70, "rsi_buy": 35, "min_gain": 0.02},
    "bollinger_mean_revert": {"period": 20, "num_std": 2.0},
    "adaptive_volatility": {"base_sell_pct": 0.03, "base_rebuy_pct": 0.03, "atr_period": 14, "flat_days": 10},
    "ma_crossover_swing": {"fast_period": 10, "slow_period": 30, "sell_pct": 0.03},
    "dca_swing": {"sell_pct": 0.05, "rebuy_dip_pct": 0.03, "dca_interval": 30, "dca_pct": 0.02},
    "grid_trading": {"grid_pct": 0.03, "levels": 5},
}
