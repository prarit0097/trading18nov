"""Test BTC round-price rejection on four-leg Delta candle portfolios."""
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from basket_replay import SYMBOLS
from r6_session_transport import model, pairing
from seasonal_room import decode, read, save
from seasonal_room_checks import grid
from shock_recovery import indexed
from vol_native_history import PERIODS

ROOT = Path(__file__).resolve().parent
PROTOCOL = "82eeba1b819ceb8616ff5f9cbeffacfaad640b04a9200db6216d80119868724f"
GRIDS = {"whole": 0, "shifted": 500}
POLICIES = ("candidate", "long", "reverse")


def valid(bar):
    if not bar:
        return False
    opening, high, low, close = (Decimal(str(bar[k])) for k in ("open", "high", "low", "close"))
    return 0 < low <= min(opening, close) <= max(opening, close) <= high


def crossed(bar, offset):
    opening, high, low, close = (Decimal(str(bar[k])) for k in ("open", "high", "low", "close"))
    first = (int(low) - offset) // 1000 * 1000 + offset
    signs = set()
    for level in range(first, int(high) + 1, 1000):
        if low < level < min(opening, close):
            signs.add((level, 1))
        if max(opening, close) < level < high:
            signs.add((level, -1))
    return signs


def decision(trade, mark, offset):
    if not valid(trade) or not valid(mark) or trade["volume"] < 3:
        return {"state": "insufficient_input"}
    common = crossed(trade, offset) & crossed(mark, offset)
    if len(common) != 1:
        return {"state": "ambiguous" if common else "no_rejection"}
    level, side = common.pop()
    return {"state": "selected", "side": side, "level": level}


def run():
    assert sha256((ROOT / "round_price_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == PROTOCOL
    meta = ROOT / "shock_recovery_inputs.json.gz"
    products = read(meta)
    result = {"protocol": PROTOCOL, "products_sha256": sha256(meta.read_bytes()).hexdigest(), "blocks": {}, "orders": 0}
    for name, (prefix, date) in PERIODS.items():
        files = {k: ROOT / f"seasonal_room_{prefix}{k}.json.gz" for k in ("features", "demo", "production")}
        block = {"sources": {k: sha256(p.read_bytes()).hexdigest() for k, p in files.items()}, "grids": {}}
        result["blocks"][name] = block
        bars = decode(read(files["features"]))
        history = {"demo": indexed(read(files["demo"])["series"]), "production": decode(read(files["production"]))}
        for label, offset in GRIDS.items():
            decisions = []
            events = []
            for t in grid(date):
                stamp = t - 600
                d = decision(bars["BTCUSD"].get(stamp), bars["MARK:BTCUSD"].get(stamp), offset)
                decisions.append(dict(t=t, **d))
                if d["state"] == "selected":
                    events.append(dict(t=t, sides=dict.fromkeys(SYMBOLS, d["side"])))
            data = {"decisions": decisions, "venues": {}}
            block["grids"][label] = data
            for venue, tape in history.items():
                policies = {k: model(events, tape, products[venue + "_products"], k) for k in POLICIES}
                matched = {scope: {k: pairing(policies["candidate"][scope], policies[k][scope]) for k in ("long", "reverse")}
                           for scope in ("standalone", "chronological")}
                data["venues"][venue] = {"policies": policies, "matched": matched}
    save(ROOT / "round_price_results.json.gz", result)


if __name__ == "__main__":
    run()
