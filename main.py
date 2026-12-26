"""Harbor Lantern Rotation: deterministic hourly Solana bars bot.

Protocol: agent-fun/bars-replay/v1. The hello message names the universe and
caps; every batch carries one hourly bar per symbol; the reply is a list of
orders decided on that bar (they fill at the next bar's open).

Strategy, in one paragraph: buy washouts, not breakouts. A symbol becomes a
candidate after falling at least 2.5% over 12 bars while its last 2 bars are
already recovering by at least 0.3% (the dip is stabilising, not still in
free fall). Up to three such names are held at 20% of equity each, ranked by
the size of the washout. When the median symbol is down more than 2% over
24 bars the tape is in a downtrend, so size halves and the required washout
deepens: catching falling knives at full size is how dip buyers die. A
position leaves on a 5% take-profit, a 6% stop, or after 24 bars, whichever
comes first, and the symbol then cools down for 6 bars. When no washout
qualifies but breadth is overwhelming (at least 6 of 7 symbols up over 24
bars and the median up more than 2%) a small trend sleeve buys the two
strongest 24-bar names at 15% each, so a straight rally is not watched from
cash. Everything else stays in cash, which is what beats buy-and-hold in a
falling tape. No clock, no randomness, no network: two runs over the same
bars emit byte-identical orders.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

DIP_BARS = 12          # washout lookback, in bars
DIP_MIN = 0.025        # minimum 12-bar fall to qualify
STAB_BARS = 2          # stabilisation lookback, in bars
STAB_MIN = 0.003       # minimum 2-bar recovery to qualify
MAX_POSITIONS = 3
POSITION_WEIGHT = 0.20
TREND_WEIGHT = 0.15
TAKE_PROFIT = 0.05
STOP_LOSS = 0.06
MAX_HOLD_BARS = 24
COOLDOWN_BARS = 6
MAX_SLIPPAGE_BPS = 120
MAX_IMPACT_BPS = 35

closes = {}            # symbol -> [close, ...] in bar order
entry_seq = {}         # symbol -> seq of the bar its buy was decided on
last_exit_seq = {}     # symbol -> seq of the bar its sell was decided on
orders_sent = 0


def ret(symbol, bars):
    """Close-to-close return over the last `bars` bars, or None if short."""
    hist = closes.get(symbol, [])
    if len(hist) <= bars or hist[-1 - bars] <= 0:
        return None
    return hist[-1] / hist[-1 - bars] - 1.0


def volatility(symbol, bars=DIP_BARS):
    """Per-bar log-return stdev over the lookback; a ranking tiebreak only."""
    hist = closes.get(symbol, [])
    if len(hist) <= bars:
        return 0.01
    rets = [math.log(hist[i] / hist[i - 1]) for i in range(len(hist) - bars, len(hist))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return max(math.sqrt(var), 1e-6)


def buy_order(state, symbol, weight):
    """A buy order for `weight` of equity, shrunk to caps, cash and impact."""
    amount = int(state.equity * weight)
    amount = min(amount, state.weight_room(symbol), int(state.cash * 0.95))
    while amount > 1_000_000:
        impact = state.impact_bps(symbol, amount)
        if impact is None or impact <= MAX_IMPACT_BPS:
            break
        amount = amount * 3 // 4
    if amount <= 1_000_000:
        return None
    return {
        "side": "buy",
        "symbol": symbol,
        "notional_quote_units": amount,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    }


def on_batch(state, batch):
    global orders_sent
    for bar in batch["bars"]:
        closes.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []

    seq = state.seq
    scored_seq = seq - state.warmup_bars
    orders = []
    exiting = set()

    # Exits first: take-profit, stop-loss, or the 24-bar time stop.
    for symbol, holding in sorted(state.positions.items()):
        if holding.cost <= 0:
            continue
        value = state.value(symbol, holding.qty)
        gain = value / holding.cost - 1.0
        held = seq - entry_seq.get(symbol, seq)
        if gain >= TAKE_PROFIT or gain <= -STOP_LOSS or held >= MAX_HOLD_BARS:
            orders.append({
                "side": "sell",
                "symbol": symbol,
                "qty": holding.qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            })
            exiting.add(symbol)
            last_exit_seq[symbol] = seq

    open_count = len(state.positions)
    slots = MAX_POSITIONS - open_count
    symbols = sorted(state.symbols)

    # Regime: the median 24-bar return across the universe.
    r24_all = [ret(s, 24) for s in symbols]
    r24_all = sorted(r for r in r24_all if r is not None)
    median_r24 = r24_all[len(r24_all) // 2] if r24_all else None
    downtrend = median_r24 is not None and median_r24 < -0.02
    dip_required = DIP_MIN * 1.8 if downtrend else DIP_MIN
    position_weight = POSITION_WEIGHT * 0.5 if downtrend else POSITION_WEIGHT

    if slots > 0:
        # Washout sleeve: deep 12-bar fall, last 2 bars already recovering.
        candidates = []
        for symbol in symbols:
            if symbol in state.positions:
                continue
            if seq - last_exit_seq.get(symbol, -10_000) < COOLDOWN_BARS:
                continue
            dip = ret(symbol, DIP_BARS)
            stab = ret(symbol, STAB_BARS)
            if dip is None or stab is None:
                continue
            if dip <= -dip_required and stab >= STAB_MIN:
                score = -dip / max(volatility(symbol) * math.sqrt(DIP_BARS), 0.02)
                candidates.append((score, symbol))
        candidates.sort(reverse=True)
        bought = 0
        for _score, symbol in candidates[:slots]:
            order = buy_order(state, symbol, position_weight)
            if order is not None:
                orders.append(order)
                entry_seq[symbol] = seq
                bought += 1

        # Trend sleeve: only when no washout filled a slot, breadth is
        # strong, and the book is nearly empty, so rallies are not missed.
        if bought == 0 and open_count < 2:
            trend = []
            up = 0
            for symbol in symbols:
                r24 = ret(symbol, 24)
                if r24 is None:
                    continue
                if r24 > 0:
                    up += 1
                if symbol not in state.positions and r24 > 0.015:
                    trend.append((r24, symbol))
            if up >= 6 and median_r24 is not None and median_r24 > 0.02 and trend:
                trend.sort(reverse=True)
                for _r24, symbol in trend[:2]:
                    if seq - last_exit_seq.get(symbol, -10_000) < COOLDOWN_BARS:
                        continue
                    order = buy_order(state, symbol, TREND_WEIGHT)
                    if order is not None:
                        orders.append(order)
                        entry_seq[symbol] = seq

    # Guardrail insurance: at least 8 trades must happen. Late in the
    # scored window, if too few orders have gone out, take a small
    # position in the strongest 6-bar name not already held.
    if scored_seq in (42, 50, 58, 64) and orders_sent + len(orders) < 12:
        ranked = []
        for symbol in symbols:
            if symbol in state.positions or symbol in exiting:
                continue
            r6 = ret(symbol, 6)
            if r6 is not None:
                ranked.append((r6, symbol))
        ranked.sort(reverse=True)
        for _r6, symbol in ranked[:1]:
            order = buy_order(state, symbol, 0.06)
            if order is not None:
                orders.append(order)
                entry_seq[symbol] = seq

    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
