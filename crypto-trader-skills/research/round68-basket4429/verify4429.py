"""Reconcile the basket's source proposals, quote capacity and linear P&L."""
import csv
import json
import gzip
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
D = Decimal


def hexsum(p):
    return sha256(p.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def close(x, y):
    return abs(x - D(str(y))) < D("1e-8")


def truncate(n, k):
    return math.trunc(n * 10**k) / 10**k


def maximum_drawdown(deltas, start):
    value = peak = D(start)
    cash = frac = D(0)
    for n in deltas:
        value += n
        peak = max(peak, value)
        cash = max(cash, peak - value)
        frac = max(frac, (peak - value) / peak)
    return float(cash), float(frac)


def eligible_order(order, quotes):
    bid, bq, ask, aq = quotes[3:]
    buy = order["side"] == "buy"
    return (ask, aq) if buy and ask <= order["limit"] else (
        (bid, bq) if not buy and bid >= order["limit"] else None
    )


def at(coin, time):
    market = data["markets"][coin]
    j = bisect_right(quote_times[coin], time) - 1
    assert j >= 0
    return market["quotes"][j]


def verify_funding(coin):
    symbol = coin + "USDT"
    raw = ROOT / f"{symbol}-2020-06-01-funding.csv.gz"
    with gzip.open(raw, "rt", newline="") as stream:
        rows = [
            (int(item["timestamp"]), int(item["funding_timestamp"]))
            for item in csv.DictReader(stream)
            if item["symbol"] == symbol and item["funding_timestamp"]
            and data["start"] <= int(item["timestamp"]) <= data["end"]
        ]
    assert rows
    checkpoints = sorted({f for _, f in rows})
    assert checkpoints == [1590998400000000], (coin, checkpoints)
    assert data["end"] < checkpoints[0]
    return {
        "url": "https://datasets.tardis.dev/v1/binance-futures/derivative_ticker/2020/06/01/" + symbol + ".csv.gz",
        "sha256": hexsum(raw), "covered_rows": len(rows), "next_funding_times_us": checkpoints,
    }


def reconcile_fills(run):
    by_order = defaultdict(list)
    for fill in run["fills"]:
        by_order[fill["order"]].append(fill)
    accounts = {coin: [0, D(0), D(0)] for coin in coins}
    cash = D(native["initial_cash"])
    expected = []
    total_fees = defaultdict(lambda: D(0))
    for order in run["orders"]:
        coin = order["coin"]
        qty = order["qty"]
        sign = 1 if order["side"] == "buy" else -1
        assert order["arrives"] - order["seen"] == run["placeDelay"]
        assert order["cancels"] - order["arrives"] == run["cancelDelay"]
        market = data["markets"][coin]
        step = market["size_grid"]
        assert qty % step == 0 and qty > step
        book = at(coin, order["arrives"])
        assert all(order["arrives"] - book[i] <= native["model"]["strict_age_us"] for i in (1,2))
        taker = eligible_order(order, book)
        fills = by_order[order["id"]]
        remainder = qty
        modeled = []
        if taker:
            price, capacity = taker
            amount = min(capacity, remainder)
            modeled.append((amount, price, "taker", book, order["arrives"]))
            remainder -= amount
        tail = bisect_right(trade_times[coin], order["arrives"])
        end = bisect_right(trade_times[coin], order["cancels"] - 1)
        for trade in market["trades"][tail:end]:
            if remainder and trade[2] == int(sign > 0) and sign * (trade[3] - order["limit"]) < 0:
                amount = min(remainder, trade[4])
                modeled.append((amount, order["limit"], "maker", trade, trade[0]))
                remainder -= amount
        assert order["remainder_canceled"] == remainder
        for f, m in zip(fills, modeled, strict=True):
            step_fill, raw, kind, witness, when = m
            assert (f["qty"], f["rawPrice"], f["style"], f["witness"], f["at"]) == m
            p = D(raw) / S
            rate = D(str(native["model"][kind]))
            billed = p * step_fill / S * rate
            assert close(billed, f["fee"])
            cash -= billed
            total_fees[coin] += billed
            position, avg, entry = accounts[coin]
            if position * sign < 0:
                reduction = min(abs(position), step_fill)
                open_fee = entry * reduction / abs(position)
                gross = D(1 if position > 0 else -1) * (p - avg) * reduction / S
                fees = open_fee + rate * p * reduction / S
                expected.append(dict(order=order["id"],coin=coin, qty=reduction,
                                     gross=gross, fees=fees, net=gross-fees, at=when))
                cash += gross
                entry -= open_fee
                position += sign * reduction
                step_fill -= reduction
            if step_fill:
                avg = (abs(position) * avg + step_fill * p) / (abs(position) + step_fill)
                position += sign * step_fill
                entry += p * step_fill / S * rate
            accounts[coin] = [position, avg if position else D(0), entry if position else D(0)]
    for expected_row, actual in zip(expected,run["closed"],strict=True):
        for key in ("order","coin","qty","at"):
            assert expected_row[key] == actual[key]
        for key in ("gross","fees","net"):
            assert close(expected_row[key],actual[key])
    assert close(cash,run["cash"])
    marked = cash
    for coin,(qty,avg,fee) in accounts.items():
        assert qty == run["states"][coin]["position"]
        assert close(avg,run["states"][coin]["average"])
        assert close(fee,run["states"][coin]["openingFee"])
        q=at(coin,run["now"])
        marked += D(qty) / S * (D(q[3] + q[5]) / 2 / S - avg)
    assert close(marked,run["marked"])
    return expected,total_fees


def match_source_quotes(run):
    # The next poll follows the last cancellation acknowledgement of the prior poll.
    t0 = data["start"]
    times = [t0] + [row[0] + 5_000_000 for row in run["captures"]]
    first_q = {k:at(k,t0) for k in coins}
    first_total = first_q["BTC"][3] + first_q["BTC"][5]
    base = {coin:(q[3] + q[5]) / first_total for coin,q in first_q.items()}
    idx = 0
    for seq,(t,reported) in enumerate(run["captures"]):
        quote = {k:at(k,times[seq]) for k in coins}
        for k, q in quote.items():
            t = times[seq]
            age = max(t - q[1], t - q[2])
            assert age <= run["ageLimit"]
            if age > native["model"]["strict_age_us"]:
                trade = data["markets"][k]["trades"]
                low = bisect_left(trade_times[k], q[1])
                high = bisect_right(trade_times[k], t)
                seen = trade[low:high]
                assert all(q[3] <= x[3] <= q[5] for x in seen)
                assert sum(x[4] for x in seen if x[2] and x[3] == q[3]) < q[4]
                assert sum(x[4] for x in seen if not x[2] and x[3] == q[5]) < q[6]
        denom = quote["BTC"][3] + quote["BTC"][5]
        changes = [truncate((q[3] + q[5]) / denom / base[k], 4) for k,q in quote.items()]
        high = changes.index(max(changes))
        low = changes.index(min(changes))
        expected = 1 if seq == 0 else truncate(sum(v for i,v in enumerate(changes) if i not in (high,low)) / (len(coins)-2),4)
        assert abs(expected - reported)<.00011
        while idx < len(run["orders"]) and run["orders"][idx]["seen"] <= t:
            o=run["orders"][idx]
            coin=o["coin"]
            assert o["seen"] >= times[seq] and o["signal_quote"] == quote[coin]
            assert coins.index(coin) not in (high,low)
            limit=o["signal_quote"][5 if o["side"]=="buy" else 3]
            assert limit==o["limit"]
            idx+=1
    assert idx==len(run["orders"])


def row(run, coin, exits, costs):
    events=[x for x in exits if x["coin"]==coin]
    gross=sum(x["gross"] for x in events)
    fees=sum(x["fees"] for x in events)
    net=gross-fees
    equity_seed = native["initial_cash"]
    gdd, _ = maximum_drawdown([x["gross"] for x in events],equity_seed)
    ndd, ratio = maximum_drawdown([x["net"] for x in events],equity_seed)
    return {
        "id":4429,"group":f"FMZ five-asset basket / {run['placeDelay']//1000} ms",
        "period":"2020-06-01 00:10–07:50 UTC","market":f"Binance USD-M {coin}USDT",
        "quote_currency":"USDT","exit":"Original target reduces net futures exposure",
        "interval":"5 s poll with source order and immediate cancel","archive_interval":"Recorded BBO and signed prints",
        "trades":len(events),"unsettled":int(bool(run["states"][coin]["position"])),
        "gross_wins":sum(x["gross"]>0 for x in events),
        "fee_wins":sum(x["net"]>0 for x in events),"net_wins":sum(x["net"]>0 for x in events),
        "gross":float(gross),"fees":float(fees),"after_fees":float(net),"net":float(net),
        "execution":0,"funding":0,"gross_dd":gdd,"fee_dd":ndd,"net_dd":ndd,"net_dd_pct":ratio,
        "realized_gross":float(gross),"realized_after_fees":float(gross-costs[coin]),
        "realized_net":float(gross-costs[coin]),
    }


source = ROOT / "basket-input.json.gz"
first, again = ROOT/"first-basket.json", ROOT/"repeat-basket.json"
assert hexsum(first)==hexsum(again)
with gzip.open(source, "rt", encoding="utf-8") as stream:
    data=json.load(stream)
native=read(first)
assert native["input_sha256"]==hexsum(source)
S=data["scale"]
coins=list(data["markets"])
quote_times={k:[r[0] for r in m["quotes"]] for k,m in data["markets"].items()}
trade_times={k:[r[0] for r in m["trades"]] for k,m in data["markets"].items()}
report=[]
for run in native["runs"]:
    if run["stopped"]!="complete":
        continue
    match_source_quotes(run)
    exits,costs=reconcile_fills(run)
    for coin in ("BTC","ETH"):
        report.append(row(run,coin,exits,costs))
    print(run["placeDelay"],len(run["orders"]),len(exits),run["markedDrawdown"],flush=True)
assert any(r["trades"] for r in report)
out={
    "coverage":[[4429,"Tested · source-authorized five-market BTC/ETH futures basket",
        "The unchanged published strategy supports configuring the coin list. A declared five-market basket retained three defaults and added BTC and ETH. Both entered source decisions. The archived replay measured a closed ETH exposure reduction with dated Binance depth and verified costs. The original default basket neither trades BTC nor contains ETH."]],
    "results":report,
    "source":data["source_evidence"],
    "published_defaults":data["params"],
    "earlier_default_scope":"fmz-round60-4429-universe-evidence.json",
    "modeled_settings":{
        "basket":coins,"only_authored_parameter_override":"Trade_symbols",
        "scope":"2020-06-01 00:10–07:50 UTC. No funding timestamp within the scored window.",
        "account":"5,000 USDT seed, flat one-way positions at restart and full 1× collateral. Venue filters inferred from archival price/size grids and minimum observed signed print. Exact private portfolio and launch configuration unavailable.",
        "execution":"Use last causal top depth at modeled server arrival, maximum five seconds old. A later opposite signed print beyond a resting limit can affect the residual only before modeled cancel arrival. Untouched or unverified residual quantity is canceled.",
        "quote_carry":"The strict five-second input scope stops before any submission. A post-hoc sensitivity carries a price up to 60 seconds only when no intervening signed trade violates the spread or consumes visible eligible size. The longest observed carry was about 9.704 seconds. Actual modeled fills require fresh displayed capacity under the strict cap.",
        "fees":"0.04% taker and 0.02% maker for the dated published regular account schedule.",
        "drawdown":"Workbook per-asset closed contribution to the same seed wallet, net of allocated fees. The journal contains portfolio drawdown sampled at simulated points. No terminal liquidation is assumed.",
    },
    "public_market_provenance":{k:m["evidence"]|{x:m[x] for x in ("price_grid","size_grid","minimum_observed_print")} for k,m in data["markets"].items()},
    "dated_funding_clock":{k: verify_funding(k) for k in coins},
    "references":[
        "https://www.binance.com/en/support/announcement/detail/360037673592",
        "https://www.binance.com/en/support/announcement/detail/76719bbaeeb847bbac4daa2906fcdcc0",
        "https://docs.tardis.dev/historical-data-details/binance-futures",
    ],
    "verification":{"native_receipt_sha256":hexsum(first),"identical_repeat":True,"input_sha256":hexsum(source)},
    "runs":[{k:v for k,v in r.items() if k!="captures"} for r in native["runs"]],
}
target=ROOT/"fmz-native-round68-4429-five-market-basket.json"
target.write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
print(target.name,hexsum(target),flush=True)
