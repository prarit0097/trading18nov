"""Recompute the six archived cross-venue observations. Uses only public market reads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from book_inputs import load_archive

CLOCKS = range(1796239800, 1796241600, 300)
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
ROUND_TRIP_BP = 17.8
BUFFER_BP = 10.0


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def retrieve(url, query):
    request = Request(url + "?" + urlencode(query), headers={"User-Agent": "Trade-research/1.0"})
    with urlopen(request, timeout=15) as response:
        data = json.load(response)
    # Hash normalized payloads since whitespace and HTTP compression can change.
    payload = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    return data, hashlib.sha256(payload).hexdigest()


def spot(symbol):
    url = "https://api.exchange.coinbase.com/products/" + symbol[:-3] + "-USD/candles"
    data, digest = retrieve(url, dict(granularity=60, start=utc(CLOCKS[0]-120), end=utc(CLOCKS[-1])))
    return {r[0]: float(r[4]) for r in data if r[5] > 0}, digest


def observe(index, t, symbol, spots):
    book = index.get_book(t)
    if not book:
        return {"missing": "fresh_delta_book"}
    params = dict(symbol=symbol[:-3]+"USDT", startTime=t*1000-1500, endTime=t*1000-1, limit=1000)
    tape, digest = retrieve("https://fapi.binance.com/fapi/v1/aggTrades", params)
    result = {"aggregate_trades_sha256": digest}
    if not tape or len(tape) >= params["limit"]:
        return {**result, "missing": "external_trades_empty_or_truncated"}
    if any(not params["startTime"] <= r["T"] <= params["endTime"] for r in tape):
        raise ValueError("External trade outside requested time bounds")
    if t-60 not in spots:
        return {**result, "missing": "prior_completed_usd_spot_candle"}
    trade = max(tape, key=lambda r: (r["T"], r["a"]))
    reference = float(trade["p"])
    long_bp = (reference-book["ask"])/book["ask"]*10000
    short_bp = (book["bid"]-reference)/book["bid"]*10000
    buy = long_bp >= short_bp
    depth = book["ask_size"] if buy else book["bid_size"]
    basis = abs(spots[t-60]/reference-1)*10000
    required = ROUND_TRIP_BP + BUFFER_BP + basis
    gross = max(long_bp, short_bp)
    result.update(side="buy" if buy else "sell", gross_bp=round(gross, 4),
                  depth_contracts=depth, reference_age_ms=t*1000-trade["T"],
                  spot_basis_bp=round(basis, 4), hurdle_bp=round(required, 4),
                  clears=bool(depth >= 3 and gross > required))
    if result["clears"]:
        exit_book = index.get_book(t+600)
        result["net_10m_bp"] = None
        if exit_book:
            entry = book["ask"] if buy else book["bid"]
            exit_price = exit_book["bid"] if buy else exit_book["ask"]
            exit_depth = exit_book["bid_size"] if buy else exit_book["ask_size"]
            if exit_depth >= 3:
                raw = (exit_price-entry)/entry*10000*(1 if buy else -1)
                result["gross_10m_bp"] = round(raw, 4)
                result["net_10m_bp"] = round(raw-ROUND_TRIP_BP, 4)
    return result


def evaluate(archive):
    indexes, hashes = load_archive(archive, "prospective")
    with ThreadPoolExecutor(4) as pool:
        spot_data = dict(zip(SYMBOLS, pool.map(spot, SYMBOLS)))
        clocks = {}
        for t in CLOCKS:
            def one(symbol):
                return observe(indexes[symbol], t, symbol, spot_data[symbol][0])
            clocks[utc(t)] = dict(zip(SYMBOLS, pool.map(one, SYMBOLS)))
    return {"archive": archive.name, "finalized_delta_chunks_sha256": hashes,
            "spot_responses_sha256": {s: spot_data[s][1] for s in SYMBOLS},
            "assumptions_bp": {"delta_round_trip": ROUND_TRIP_BP, "additional_buffer": BUFFER_BP},
            "matched_symbol_clocks": sum("gross_bp" in leg for event in clocks.values() for leg in event.values()),
            "four_matched_clocks": sum(all("gross_bp" in leg for leg in event.values()) for event in clocks.values()),
            "four_eligible_clocks": sum(all(leg.get("clears") is True for leg in event.values()) for event in clocks.values()),
            "clocks": clocks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = evaluate(args.archive)
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print("matched legs", data["matched_symbol_clocks"], "four matched", data["four_matched_clocks"],
          "four eligible", data["four_eligible_clocks"])
