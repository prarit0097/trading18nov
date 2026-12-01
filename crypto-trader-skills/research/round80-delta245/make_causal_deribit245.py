"""Select causal Deribit market observations for three predeclared 2021 sessions."""
import csv
import gzip
import hashlib
import json
from datetime import datetime
from itertools import groupby
from pathlib import Path
from sys import argv

ROOT = Path(__file__).resolve().parent
S = 1_000_000
PERIOD = 8 * 3600 * S
DATES = ("2021-04-01", "2021-05-01", "2021-06-01")
OPTION = "BTC-25JUN21-12000-C"
PERP = "BTC-PERPETUAL"
LATENCIES = (100_000, 250_000)
BASE = "https://datasets.tardis.dev/v1/deribit"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def epoch(day, clock):
    return int(datetime.fromisoformat(f"{day}T{clock}+00:00").timestamp()) * S


def get_entries(name, stop):
    with gzip.open(ROOT / name, "rt", encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            row = {**r, "v": int(r["timestamp"]), "l": int(r["local_timestamp"])}
            if row["l"] > stop:
                break
            yield row


def sample(name, targets, keys):
    cur = None
    result = []
    targets_iter = iter(targets)
    ix = next(targets_iter, None)
    for row in get_entries(name, targets[-1]):
        while ix is not None and ix < row["l"]:
            assert cur and cur["l"] <= ix
            result.append([cur[x] for x in keys])
            ix = next(targets_iter, None)
        assert cur is None or cur["l"] <= row["l"]
        cur = row
    while ix is not None:
        assert cur and cur["l"] <= ix
        result.append([cur[x] for x in keys])
        ix = next(targets_iter, None)
    return result


def l2_option(name, times):
    bids, asks = {}, {}
    result = []
    it = iter(times)
    ix = next(it, None)

    def state():
        return [min(asks), asks[min(asks)], max(bids), bids[max(bids)]] if asks and bids else [
            min(asks) if asks else None, asks[min(asks)] if asks else None,
            max(bids) if bids else None, bids[max(bids)] if bids else None,
        ]

    for (_, group) in groupby(get_entries(name, times[-1]), lambda r: r["l"]):
        rows = list(group)
        t = rows[0]["l"]
        while ix is not None and ix < t:
            result.append(state())
            ix = next(it, None)
        if any(r["is_snapshot"] == "true" for r in rows):
            assert all(r["is_snapshot"] == "true" for r in rows)
            bids.clear()
            asks.clear()
        for r in rows:
            book = bids if r["side"] == "bid" else asks
            price, size = float(r["price"]), float(r["amount"])
            if size:
                book[price] = size
            else:
                book.pop(price, None)
    while ix is not None:
        result.append(state())
        ix = next(it, None)
    return result


def funding(name, targets):
    result = []
    previous = None
    cumulative_raw = 0.0
    cumulative_in_btc_per_usd = 0.0
    i = 0

    def integral(cur, prev_ts, now):
        weight = (now - prev_ts) / PERIOD
        rate = float(cur["funding_rate"])
        spot = float(cur["index_price"])
        assert spot > 0
        return rate * weight, rate * weight / spot

    for row in get_entries(name, targets[-1]):
        while i < len(targets) and targets[i] < row["l"]:
            if previous:
                raw, per_usd = integral(previous, previous["l"], targets[i])
                result.append([cumulative_raw + raw, cumulative_in_btc_per_usd + per_usd])
            else:
                result.append([0.0, 0.0])
            i += 1
        if previous:
            assert previous["l"] <= row["l"]
            a, b = integral(previous, previous["l"], row["l"])
            cumulative_raw += a
            cumulative_in_btc_per_usd += b
        previous = row
    while i < len(targets):
        a, b = integral(previous, previous["l"], targets[i])
        result.append([cumulative_raw+a, cumulative_in_btc_per_usd+b])
        i += 1
    return result


def market_fixture(day):
    m = day[5:7]
    suffix = "" if m == "04" else "-"+m
    paths = {
        "oq": (f"option-quotes{suffix}.csv.gz", "quotes", OPTION),
        "ob": (f"option-l2{suffix}.csv.gz", "incremental_book_L2", OPTION),
        "os": (f"options-chain-{m}.csv.gz", "options_chain", OPTION),
        "pq": (f"perp-quotes{suffix}.csv.gz", "quotes", PERP),
        "pt": (f"perp-ticker{suffix}.csv.gz", "derivative_ticker", PERP),
    }
    extended = "--full-day" in argv
    start = epoch(day, "00:00:10" if extended else "02:09:50")
    stop = epoch(day, "23:59:50" if extended else "07:29:50")
    polls = list(range(start, stop + 1, 10 * S))
    hours = [epoch(day, f"{hour:02}:00:00") for hour in range(1, 24 if extended else 8)]
    targets = sorted({*polls, *hours, *(p + l for p in polls for l in LATENCIES)})
    oq = sample(paths["oq"][0], targets, ["l","v","ask_price","ask_amount","bid_price","bid_amount"])
    l2 = l2_option(paths["ob"][0], targets)
    os = sample(paths["os"][0], targets, ["l","v","mark_price","delta","underlying_price","ask_price","ask_amount","bid_price","bid_amount"])
    pq = sample(paths["pq"][0], targets, ["l","v","ask_price","ask_amount","bid_price","bid_amount"])
    pt = sample(paths["pt"][0], targets, ["l","v","mark_price","index_price","funding_rate"])
    f = funding(paths["pt"][0], targets)
    official = json.loads((ROOT/f"official-funding-{m}.json").read_text())["result"]
    by_hour = {r["timestamp"] * 1000: r for r in official}
    fund_checks = []
    selected = {t: i for i,t in enumerate(targets)}
    for start_hour,end_hour in zip(hours, hours[1:]):
        raw = f[selected[end_hour]][0]-f[selected[start_hour]][0]
        venue = by_hour[end_hour]["interest_1h"]
        fund_checks.append([start_hour,end_hour,raw,venue,raw-venue])
    def pack(ts):
        i = selected[ts]
        return [ts, oq[i], os[i], pq[i], pt[i], f[i], l2[i]]
    file_info = {}
    for key,(path,kind,sym) in paths.items():
        file_info[key] = {
            "filename":path, "sha256":sha(ROOT/path),
            "url":f"{BASE}/{kind}/{day.replace('-','/')}/{sym}.csv.gz",
        }
    file_info["funding_public_api"] = {
        "filename":f"official-funding-{m}.json", "sha256":sha(ROOT/f"official-funding-{m}.json"),
        "url":f"https://www.deribit.com/api/v2/public/get_funding_rate_history?instrument_name=BTC-PERPETUAL&start_timestamp={epoch(day,'00:00:00')//1000}&end_timestamp={epoch(day,'00:00:00')//1000+86400000}"
    }
    result = {
        "date":day, "polls":polls,
        "samples":[pack(p) for p in polls],
        "fills_by_latency":{str(l): [pack(p+l) for p in polls] for l in LATENCIES},
        "selected_funding_hour_checks":fund_checks,
        "source_captures":file_info,
    }
    prefix = "causal-extended" if extended else "causal-fixture"
    output = ROOT/f"{prefix}-{day}.json"
    text = json.dumps(result,separators=(",",":")) + "\n"
    if "--verify" in argv:
        assert output.read_text(encoding="utf8") == text
    else:
        output.write_text(text,encoding="utf8",newline="\n")
    print(day, len(polls), len(targets),"maximum official hourly rate check difference",max(abs(c[-1]) for c in fund_checks),sha(output),flush=True)


if __name__ == "__main__":
    for on in DATES:
        market_fixture(on)
