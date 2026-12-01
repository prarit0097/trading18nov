"""Validate the author's exact intents and compare recorded two-venue depth/caps."""
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
import csv
import gzip
import json
import math
from stage4406 import ROOT, STEP, digest

PUBLIC_PIN = "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%B8%81%E5%AE%89OKX%E6%B0%B8%E7%BB%AD%E8%87%AA%E5%8A%A8%E5%AF%B9%E5%86%B2.md"


def load(name):
    return json.loads((ROOT / name).read_bytes())


def time_repr(value):
    return datetime.fromtimestamp(value / 1e6, UTC).isoformat()


def amount_available(visible, is_buy, limit):
    between = (lambda p: p <= limit) if is_buy else (lambda p: p >= limit)
    return sum((Decimal(q) for p,q in visible if between(Decimal(p))), Decimal(0))


def branch_for(ok, bn):
    if Decimal(ok[1]) - Decimal(bn[2]) > 10:
        return "opening"
    if Decimal(ok[2]) - Decimal(bn[1]) < 2:
        return "else"
    return ""


def cross_row(wire, book, band, mark, cut):
    slot, direction, q = wire["id"], wire["command"], wire["quantity"]
    is_buy = direction == "buy"
    side = 2 if is_buy else 1
    at = Decimal(str(wire["limit"]))
    available = amount_available(book[side], is_buy, at)
    out = {"venue": ("OKX", "Binance")[slot], "command": direction,
           "qty": q, "qty_unit": ("contracts","base coin")[slot], "author_limit_quote":str(at),
           "visible_top5_qty_within_limit": str(available), "visible_full_size": available >= q,
           "book_capture_us":book[0], "book_age_us":cut-book[0], "best_opposing_level":book[side][0],
           "recorded_mark_quote":mark[1], "mark_capture_age_us":cut-mark[0]}
    if slot == 0:
        cap = Decimal(band[2] if is_buy else band[1])
        out.update(okx_side_cap=str(cap), okx_cap_age_us=cut-band[0],
                   okx_cap_capture_us=band[0], okx_cap_exchange_time_ms=band[3],
                   inside_captured_okx_cap=(at <= cap if is_buy else at >= cap))
    return out


def verify(run, job_name, name):
    package = ROOT / job_name
    job = json.loads(gzip.decompress(package.read_bytes()))
    native = load(name)
    assert native["job_sha256"] == digest(package)
    assert native["source_sha256"] == job["provenance"]["js_sha256"]
    assert native["host_sha256"] == digest(ROOT / "probe4406.cjs")
    for v in (*job["raw_quote_inputs"], *job["raw_market_inputs"]["files"].values(),
              *job["raw_market_inputs"]["native_price_limits"]):
        assert digest(ROOT / (v.get("filename") or v["file"])) == v["sha256"]
    assert native["polls"] == len(job["polls"])
    assert native["positionReads"] == [native["polls"]+1]*2
    assert native["tickerReads"] == [native["polls"]]*2
    orders_by_tick = defaultdict(list)
    for wire in native["orders"]:
        orders_by_tick[wire["tick"]].append(wire)
    counts, witness = Counter(), {}
    for i, row in enumerate(job["polls"]):
        t, ok, bn, ok_depth, bn_depth, ok_mark, bn_mark, band = row
        assert i==0 or job["polls"][i-1][0] == t-STEP
        assert all(stamp[0] <= t for stamp in row[1:])
        act = branch_for(ok,bn)
        wires=orders_by_tick[i]
        if not act:
            assert not wires
            counts["no signal"]+=1
            continue
        counts[act] += 1
        expected = ([(0,"sell",ok[1],.98,10),(1,"buy",bn[2],1.02,1)] if act=="opening" else
                    [(1,"sell",bn[1],.98,1),(0,"buy",ok[2],1.02,10)])
        assert len(wires)==2
        legs=[]
        for wire,(slot,side,source_px,mult,qty) in zip(wires,expected,strict=True):
            assert (wire["id"],wire["command"],wire["method"],wire["quantity"]) == (slot,side,side.title(),qty)
            assert Decimal(str(wire["limit"])) == Decimal(math.trunc(float(source_px)*mult*100))/100
            legs.append(cross_row(wire,(ok_depth,bn_depth)[slot], band,(ok_mark,bn_mark)[slot], t))

        oks=next(x for x in legs if x["venue"]=="OKX")
        bns=next(x for x in legs if x["venue"]=="Binance")
        cap = "in cap" if oks["inside_captured_okx_cap"] else "out of cap"
        counts[f"{act} {cap}"]+=1
        if oks["okx_cap_age_us"]<=500000:
            counts[f"{act} {cap} <=500ms"]+=1
        counts[f"{act} Binance full top5"]+=int(bns["visible_full_size"])
        counts[f"{act} OKX full top5"]+=int(oks["visible_full_size"])
        counts[f"{act} cap and full top5 both legs"]+=int(oks["inside_captured_okx_cap"] and (
                oks["visible_full_size"] and bns["visible_full_size"]))
        detail={"decision_time":time_repr(t),"time_us":t,"quote_okx":ok,"quote_binance":bn,
                "okx_bid_minus_binance_ask":str(Decimal(ok[1])-Decimal(bn[2])),
                "okx_ask_minus_binance_bid":str(Decimal(ok[2])-Decimal(bn[1])),
                "legs_in_original_submission_order":legs}
        if oks["okx_cap_age_us"]<=500000:
            witness.setdefault(f"{act} {cap} <=500ms",detail)
        if act=="opening" and run=="July ETH":
            witness["sole ETH opening"] = detail

    assert native["logCounts"] == [counts["opening"]+counts["else"],native["polls"]]
    return {"scope":run, "book_and_cap_causal_polls":native["polls"], "counts":counts,
            "receipts": {"job":digest(package),"source_replay":digest(ROOT / name)},
            "witnesses":witness,
            "inputs":{"quotes":job["raw_quote_inputs"],"book_mark_caps":job["raw_market_inputs"]}}



def verify_raw_sole_open(witness):
    cut = witness["time_us"]
    keys = ("okx", "binance")
    prefixes = ("okex-swap-ETH-USDT-SWAP", "binance-futures-ETHUSDT")
    legs = witness["legs_in_original_submission_order"]
    checked = []
    for name,market,leg in zip(keys,prefixes,legs,strict=True):
        selected = {}
        for kind in ("quotes","book_snapshot_5"):
            path = ROOT / f"2024-07-01-{market}-{kind}.csv.gz"
            previous = None
            with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
                for row in csv.DictReader(stream):
                    if int(row["local_timestamp"]) > cut:
                        break
                    previous = row
            assert previous is not None
            selected[kind] = previous
        quote,book = selected["quotes"],selected["book_snapshot_5"]
        assert witness[f"quote_{name}"] == [
            int(quote["local_timestamp"]),quote["bid_price"],quote["ask_price"],int(quote["timestamp"])]
        side="bids" if leg["command"]=="sell" else "asks"
        book_side = [[book[f"{side}[{i}].price"], book[f"{side}[{i}].amount"]] for i in range(5)]
        assert int(book["local_timestamp"]) == leg["book_capture_us"]
        assert book_side[0] == leg["best_opposing_level"]
        assert str(amount_available(book_side,leg["command"]=="buy",Decimal(leg["author_limit_quote"]))) == leg["visible_top5_qty_within_limit"]
        checked.append({"venue":name,"quote_csv_verified":True,"depth_csv_verified":True})

    path=ROOT/"okx-native-price-limit-2024-07-01-0130.ndjson.gz"
    prior,next_in_time=None,None
    for row in gzip.decompress(path.read_bytes()).splitlines():
        if not row:
            continue
        stamp,event=row.decode().split(" ",1)
        moment=datetime.fromisoformat(stamp)
        ticks_100ns = (int(moment.timestamp()) *1_000_000 + moment.microsecond)*10 + int(stamp[26])
        for value in json.loads(event)["data"]:
            if value["instId"]!="ETH-USDT-SWAP":
                continue
            assert value["enabled"] is True
            item={"raw_capture_utc":stamp,"capture_delta_milliseconds":(ticks_100ns-cut*10)/10000,
                  "sell_limit_floor":value["sellLmt"],"exchange_timestamp_ms":int(value["ts"])}
            if ticks_100ns<=cut*10:
                prior = item
            else:
                next_in_time=item
                break
        if next_in_time:
            break
    sell=Decimal(legs[0]["author_limit_quote"])
    assert prior["sell_limit_floor"]==legs[0]["okx_side_cap"]
    assert prior["exchange_timestamp_ms"]==legs[0]["okx_cap_exchange_time_ms"]
    assert sell < Decimal(prior["sell_limit_floor"])
    assert sell >= Decimal(next_in_time["sell_limit_floor"])
    next_delay = next_in_time["capture_delta_milliseconds"]
    assert 500 < next_delay < 650
    return {"raw_market_checks":checked,"last_okx_band_received_by_poll":prior,
            "next_okx_band_packet_after_poll":next_in_time,
            "interpretation":"The captured sell floor moves across the authored limit between the two messages. The next update is after the simulated cutoff and was not used to authorize the source order. Actual submission latency and venue acknowledgement could change acceptance."}

def main():
    base = load("screen4406.json")
    assert len(base["captured_quotes"]) == 12 and len(base["scenarios"]) == 6
    assert all(v["status"] == "scanned" for v in base["scenarios"].values())
    for v in base["captured_quotes"].values():
        assert digest(ROOT / v["filename"]) == v["sha256"]
    auth = base["source"]
    assert digest(ROOT / "4406.md")==auth["md_sha256"]
    assert digest(ROOT / "author.html")==auth["html_sha256"]
    assert digest(ROOT / "intent-first4406.json")==digest(ROOT / "intent-repeat4406.json")
    windows = [
        verify("January ETH","intent-job4406.json.gz","intent-first4406.json"),
        verify("July ETH","intent-job-july-ETH4406.json.gz","intent-july-ETH4406.json"),
        verify("July BTC","intent-job-july-BTC4406.json.gz","intent-july-BTC4406.json"),
    ]
    assert windows[0]["counts"]["else out of cap"]==1381
    assert windows[0]["counts"]["else out of cap <=500ms"]==467
    assert windows[1]["counts"]["opening"]==1
    eth_open = windows[1]["witnesses"]["sole ETH opening"]
    assert eth_open["time_us"]==1719799893200000
    assert eth_open["okx_bid_minus_binance_ask"]=="13.33"
    eth_open["raw_witness_bracket"]=verify_raw_sole_open(eth_open)
    total=sum(x["counts"]["common_poll"] for x in base["scenarios"].values())
    assert sum(x["counts"].get("author_open",0) for k,x in base["scenarios"].items() if k.endswith("/ETH"))==1
    artifact={
        "schema":"fmz_authored_perpetual_limit_intent_diagnostic_v1",
        "coverage":[[4406,"Pending - original futures wallet and closed order lifecycle",
              "Original code and numeric defaults reproduced on archived ETH and BTC venue books. A sole real ETH opening signal and actual historical OKX order price caps were verified. Account position mode, capital, connector acceptance and closed economic outcomes remain unresolved."]],
        "results":[],
        "source":{"pinned_markdown":PUBLIC_PIN,**auth},
        "scope":{"quote_dates":["2023-12-01","2024-01-01","2024-07-01"],"quote_direction":"original default 0",
                 "synchronized_recorded_quote_polls":total,
                 "native_windows":["2024-01-01 00:00 to 00:30 UTC ETH","2024-07-01 02:10 to 02:20 UTC ETH and BTC"],
                 "selection":"December and January are the adjacent first-day public archive dates. July supplies a later public date. The July native window is intentionally targeted around the sole observed original ETH open trigger, so it cannot estimate frequency outside the enumerated samples.",
                 "counterfactual_host":"Each intent probe holds the two futures account views flat and returns null order acknowledgements to the unchanged strategy. The study independently compares each emitted limit to causal top-five quotes and OKX price collars. It does not simulate ongoing account fills or use fabricated order IDs.",
                 "cuts":"Both quote and book selections use the last message received by the source's 700ms UTC-aligned poll. OKX raw price-limit data keep their original exchange time and use receive time for ordering. The diagnostic assumes zero added client latency and independently counts cap age at most 500ms."},
        "execution_constraints":{
            "contract_selection":"swap does not select a margin currency or coin. Pair is supplied by the FMZ exchange object's configured currency. Tested markets are linear USDT.",
            "default_quantity":{"Binance_USD_M":"1 base coin",
                "OKX_ETH_USDT_SWAP":"10 contracts at 0.1 ETH is 1 ETH",
                "OKX_BTC_USDT_SWAP":"10 contracts at 0.01 BTC is 0.1 BTC",
                "BTC_unhedged_size_if_both_equivalent_directions_fill_btc":"0.9",
                "inverse":"Binance COIN-M and OKX coin-margined markets use contract counts with instrument-specific USD face values. A linear base amount crosswalk cannot be reused for inverse exposure."},
            "direction":"FMZ buy/sell are open long/short directions in hedge mode. The branch controlled by Close_diff also uses buy/sell, so it can open opposing gross legs (hedge mode) or reduce and reverse an existing exposure (one-way mode). From flat, the apparent close branch creates new exposures if accepted in either mode. Neither account mode, starting book nor leverage is set by the source.",
            "source_account_state":"Only GetPosition()[0] is read on each venue. The net Binance position difference is called deal_amount. Strict conditions >1 and <1 mean a remaining amount of exactly 1 neither places orders nor terminates.",
            "order_risk":"Legs are submitted sequentially and the order IDs are ignored, with no cancellation or fill confirmation. The two venue fills can diverge. Public visible liquidity and OKX caps are necessary evidence, while historical account constraints and accepted order acknowledgements remain absent. No maker/taker fill, cross-venue P&L or liquidation statistics are inferred."
        },
        "screen":base["scenarios"],"market_quotes":base["captured_quotes"],"independent_native_checks":windows,
        "primary_references":[
            "https://www.fmz.com/syntax-guide/fun/futures/exchange.setdirection",
            "https://www.fmz.com/syntax-guide/conventions/symbol",
            "https://www.fmz.com/syntax-guide/exchanges/cex/okx",
            "https://www.fmz.com/syntax-guide/exchanges/cex/binance",
            "https://www.okx.com/en-gb/help/adjustment-of-face-value-for-usdt-margined-perpetual-swap-futures-trading",
            "https://www.okx.com/en-gb/help/iii-price-limit-rules",
            "https://www.okx.com/docs-v5/en/#public-data-websocket-price-limit-channel",
            "https://docs.tardis.dev/historical-data-details/okex-swap",
            "https://docs.tardis.dev/faq/data#what-is-the-difference-between-exchange-native-and-normalized-data-format"
        ],
        "reproduction_sha256":{f:digest(ROOT/f) for f in ("stage4406.py","depth4406.py","prepare4406.py","probe4406.cjs",
            "depth_july4406.py","prepare_july4406.py",Path(__file__).name,"screen4406.json","intent-first4406.json","intent-repeat4406.json",
            "intent-july-ETH4406.json","intent-july-BTC4406.json")}
    }
    output=ROOT/"fmz-native-round59-4406-okx-binance-swap.json"
    output.write_text(json.dumps(artifact,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print(output.name,digest(output),total, flush=True)
    print([(x["scope"],x["counts"]) for x in windows],flush=True)
    print(eth_open,flush=True)

if __name__ == "__main__":
    main()
