"""Fair-value probabilities for Kalshi-style "price above X at time T" bets.

The Lentix screenshots show markets like *"BTC price today at 6am EDT —
$62,800 or above, Yes @ 42%."* This module answers the two questions that make
those bets tradeable:

1. Given where BTC is **now** and how volatile it has been, what's the
   probability it finishes **above the strike** at expiry?
2. How does that compare to the **market's quoted odds**, and is there an
   *edge* (positive expected value)?

Model: geometric Brownian motion with zero drift over the (short) horizon, so
``ln(S_T / S)`` is Normal with mean ``-0.5 * sigma^2 * T`` and variance
``sigma^2 * T``. Over an hour the drift term is negligible; it's kept for
correctness on longer horizons.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MINUTES_PER_YEAR = 60 * 24 * 365


def norm_cdf(x: float) -> float:
    """Standard-normal CDF via the error function."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def prob_above(
    spot: float, strike: float, minutes_to_expiry: float, annual_vol: float
) -> float:
    """P(price >= strike at expiry) under zero-drift GBM.

    ``annual_vol`` is annualized volatility (e.g. 0.6 == 60%). Degenerate
    inputs collapse sensibly: no time or no vol left means the answer is just
    whether spot already clears the strike.
    """
    if spot <= 0 or strike <= 0:
        raise ValueError("spot and strike must be positive")
    t = minutes_to_expiry / MINUTES_PER_YEAR
    if t <= 0 or annual_vol <= 0:
        return 1.0 if spot >= strike else 0.0
    vol_t = annual_vol * math.sqrt(t)
    # P(ln S_T >= ln K) for ln S_T ~ N(ln S - 0.5*sigma^2*t, sigma^2*t)
    d = (math.log(spot / strike) - 0.5 * annual_vol**2 * t) / vol_t
    return norm_cdf(d)


def prob_below(
    spot: float, strike: float, minutes_to_expiry: float, annual_vol: float
) -> float:
    return 1.0 - prob_above(spot, strike, minutes_to_expiry, annual_vol)


@dataclass
class Edge:
    model_prob: float          # our fair probability of YES (0..1)
    market_prob: float         # the market's implied probability of YES (0..1)
    edge: float                # model_prob - market_prob (per $1, YES side)
    recommend: str             # 'YES', 'NO', or 'PASS'
    ev_per_dollar: float       # expected profit per $1 staked on the recommended side

    @property
    def edge_pct(self) -> float:
        return self.edge * 100


def evaluate_edge(
    model_prob: float, market_prob: float, threshold: float = 0.05
) -> Edge:
    """Compare our probability to the market's and pick the +EV side.

    On a $1 binary contract that pays $1 if it resolves your way, betting YES
    at price ``p`` (== market prob) has expected value ``model_prob - p``;
    betting NO at price ``1 - p`` has EV ``(1 - model_prob) - (1 - p)`` ==
    ``p - model_prob``. We take the larger, and only fire if it clears
    ``threshold`` (a margin of safety for model/vol error and fees).
    """
    market_prob = min(max(market_prob, 0.0), 1.0)
    model_prob = min(max(model_prob, 0.0), 1.0)
    ev_yes = model_prob - market_prob
    ev_no = market_prob - model_prob

    if ev_yes >= ev_no:
        recommend, ev = "YES", ev_yes
    else:
        recommend, ev = "NO", ev_no

    if ev < threshold:
        recommend = "PASS"

    return Edge(
        model_prob=model_prob,
        market_prob=market_prob,
        edge=ev_yes,
        recommend=recommend,
        ev_per_dollar=ev,
    )
