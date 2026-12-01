"""Check detached native order lifecycle, captured venue data, and cash outcomes."""
import csv
import gzip
import io
import json
from datetime import datetime
from decimal import Decimal as D
from zipfile import ZipFile

from stage_execution4425 import ROOT, PRIOR, Q, TAKER, MAKER, OPENING_PRICE, TARGET, sha, stamp, when

NAME = "fmz-native-round83-4425-btc-dual-wallet"


def load(name):
    return json.loads((ROOT/name).read_bytes(), parse_float=D)


def emit(name, payload):
    (ROOT/name).write_text(json.dumps(payload, default=str, indent=2)+"\n", encoding="utf8")


def near(actual, expected):
    assert abs(D(actual)-D(expected)) < D("1e-9"), (actual,expected)


def websocket(path):
    with path.open(encoding="utf8") as data:
        for line in data:
            if not line.strip():
                continue
            received, wire = line.split(" ",1)
            dt = datetime.fromisoformat(received)
            us = int(dt.timestamp())*1_000_000+dt.microsecond
            yield us, received, json.loads(wire)


def book(witness, at, side, messages):
    row, level = witness["row"], witness["levels"][0]
    row_at = int(row["local_timestamp"])
    px, size = D(level["price"]), D(level["available"])
    assert row_at <= at
    exact, size_event, ticker = None,None,None
    for us, arrival, envelope in messages:
        m = envelope["data"]
        assert m["s"] == "BTCUSDT"
        if us > at:
            continue
        if envelope["stream"].endswith("@bookTicker") and (ticker is None or us>=ticker[0]):
            ticker = (us,arrival,m)
        if m.get("e") == "depthUpdate" and us <= row_at:
            if us == row_at and m["E"]*1000 == int(row["timestamp"]):
                exact = {"receipt":arrival,"update_id":m["u"],"native_event_ms":m["E"]}
            for price, amount in m[side]:
                if D(price)==px:
                    size_event = {"size":amount,"receipt":arrival,"update_id":m["u"]}
    assert exact and size_event and ticker
    assert D(size_event["size"]) == size
    assert D(ticker[2][side]) == px and D(ticker[2][side.upper()]) >= Q
    return {"normalized":row,"execution_level":level,"exact_historical_native_depth_update":exact,
            "latest_matching_raw_depth_size":size_event,"latest_raw_top_quote_before_arrival":ticker}


def tradeproof(tape, raw_frames):
    proof = tape["short_target_proof"]
    raw, official = proof["observed"],proof["official_agg"]
    rows = [(u,s,v["data"]) for u,s,v in raw_frames if v["data"].get("e")=="aggTrade"
            and v["data"]["f"] <= int(raw["id"]) <= v["data"]["l"]]
    assert len(rows)==1
    us, stamp_text, evt = rows[0]
    assert evt["a"]==int(official[0]) and evt["m"] is True
    assert D(evt["p"])==D(official[1])==D(raw["price"]) < TARGET[1]
    assert D(evt["q"])==D(official[2])==D(raw["amount"]) > Q
    assert 0 <= tape["timeline"]["short_receipt"]-us < 1000
    return {"matched_trade":evt,"raw_received":stamp_text,"official_agg_archive_row":official,
            "conservative_replay_receipt":stamp(tape["timeline"]["short_receipt"])}


def funding(tape):
    archive = ROOT/"funding202010.zip"
    dig = "4c55b191c101f39c7fb193a6529665dd9e83302ca21876521e4c93b3902e9fb1"
    assert sha(archive) == dig == (ROOT/(archive.name+".CHECKSUM")).read_text().split()[0]
    with ZipFile(archive) as zipped:
        with zipped.open(zipped.namelist()[0]) as source:
            official = {int(r["calc_time"])*1000:r for r in csv.DictReader(io.TextIOWrapper(source))}
    legs, events = [], []
    for event in tape["funding"]:
        historical = official[int(event["event_us"])]
        assert int(historical["funding_interval_hours"])==8
        assert D(historical["last_funding_rate"])==D(event["rate"])
        leg = Q*D(event["mark"])*D(event["rate"])
        assert leg==D(event["long_wallet_debit"])==D(event["short_wallet_credit"])
        legs.append(leg)
        events.append({"sampled_mark_and_model_transfer":event,"verified_official_rate_row":historical})
    assert len(legs)==2
    return [-sum(legs),sum(legs)],events


def drawdown(tape, legs):
    start,time_end = tape["timeline"]["decision"],tape["timeline"]["long_receipt"]
    with gzip.open(PRIOR/"derivative_ticker.csv.gz","rt",newline="") as data:
        observations = [(when(r),0,D(r["mark_price"])) for r in csv.DictReader(data)
                        if start-2_000_000 <= when(r) <= time_end]
    fees_and_fills = [(leg["receipt_us"],1,leg) for leg in legs]
    mark = D(tape["marks"]["samples"]["decision"]["mark_price"])
    pos, entry = [D(0),D(0)],[D(0),D(0)]
    gross = net = gross_peak = net_peak = D(13)
    dd_gross = dd_net = D(0)
    for _,event,row in sorted(observations+fees_and_fills,key=lambda e:(e[0],e[1])):
        if event==0:
            mark=row
        else:
            owner=row["wallet"]
            if row["effect"]=="open":
                entry[owner]=row["price"]
                pos[owner]=Q if row["side"]=="BUY" else -Q
            else:
                pos[owner]=D(0)
            gross += row["realized_gross"]
            net += row["realized_gross"]-row["fee"]
        unreal = sum(q*(mark-e) for q,e in zip(pos,entry))
        gross_peak,net_peak = max(gross_peak,gross+unreal),max(net_peak,net+unreal)
        dd_gross,dd_net = max(dd_gross,gross_peak-gross-unreal),max(dd_net,net_peak-net-unreal)
    assert pos == [0,0]
    return {"gross":dd_gross,"net":dd_net,"peak_gross":gross_peak,"peak_net":net_peak,
            "end_net_equity":net,"mark_updates_checked":len(observations)}


def main():
    p = ROOT/"closed4425.json"
    assert p.read_bytes() == (ROOT/"closed4425-repeat.json").read_bytes()
    old,tape,native = load("scope4425.json"),load("execution_inputs4425.json"),load("closed4425.json")
    assert old["script_sha256"] == sha(ROOT/"source4425.js")
    assert native["halt"].startswith("1317 ")
    assert [w["position"] for w in native["accounts"]] == [0,0]
    assert [w["dual"] for w in native["accounts"]] == [False,False]
    assert [w["cross"] for w in native["accounts"]] == [True,False]
    status = {o["orderId"]:o["status"] for _,o in native["orders"]}
    assert status=={1:"FILLED",2:"FILLED",3:"CANCELED",4:"CANCELED",5:"FILLED",6:"CANCELED",7:"FILLED"}
    open_raw = list(websocket(ROOT/"raw-lower-0000.bin"))
    close_raw = list(websocket(ROOT/"raw-lower-1616.bin"))
    witnesses = [book(row,row["receipt_us"],side,open_raw) for row,side in zip(tape["market_open"],["a","b"])]
    witnesses.append(book(tape["market_close"],tape["timeline"]["long_receipt"],"b",close_raw))
    target = tradeproof(tape,close_raw)
    assert not any(u >= tape["market_open"][1]["receipt_us"] and m["data"].get("e") == "aggTrade" and m["data"]["m"] and D(m["data"]["p"]) <= TARGET[1] for u,_,m in open_raw)
    funding_cash, funding_evidence = funding(tape)
    prices = [*OPENING_PRICE,TARGET[1],D(tape["market_close"]["vwap"])]
    gross_by_order = [D(0),D(0),Q*(prices[1]-prices[2]),Q*(prices[3]-prices[0])]
    direction, maker_taker = ["BUY","SELL","BUY","SELL"],["taker","taker","maker","taker"]
    legs = []
    for row,price,side,liquidity,pnl in zip(native["fills"],prices,direction,maker_taker,gross_by_order):
        assert row["price"]==price and row["amount"]==Q and row["side"]==side and row["liquidity"]==liquidity
        fee = price*Q*(MAKER if liquidity=="maker" else TAKER)
        near(row["fee"],fee)
        near(row["pnl"],pnl)
        legs.append({**row,"fee":fee,"realized_gross":pnl,"receipt_utc":stamp(row["receipt_us"])})
    assert len(legs) == len(native["fills"]) == 4
    wallets = []
    for w,start in enumerate((D(5),D(8))):
        fee = sum(r["fee"] for r in legs if r["wallet"]==w)
        gain = sum(r["realized_gross"] for r in legs if r["wallet"]==w)
        settled = start+gain-fee+funding_cash[w]
        near(native["accounts"][w]["wallet"],settled)
        wallets.append({"wallet":w,"gross":gain,"fees":fee,"funding":funding_cash[w],"end_wallet":settled})
    gross = sum(gross_by_order)
    fees = sum(row["fee"] for row in legs)
    after = gross-fees
    assert sum(funding_cash)==0
    net = after+sum(funding_cash)
    assert net==sum(w["end_wallet"] for w in wallets)-13==D("-0.50739502")
    dd = drawdown(tape,legs)
    assert dd["end_net_equity"]==13+net
    coverage = [[4425,"Tested · conditional paired orphan-close lifecycle",
                 "Native FMZ order, cancellation and orphan closure complete 0.022 BTC per wallet. Signed trade-through, causal depth and funding verify historical inputs. Wallet, margin filters, arrival and matching are offline execution assumptions."]]
    result = {
        "id":4425,"group":"FMZ BTC dual-wallet hedge / native orphan closure","market":"Binance BTCUSDT USD-M perpetual",
        "quote_currency":"USDT","period":"2020-10-01 00:00:02.102783 to 16:16:04.250 UTC",
        "exit":"Short GTC profit target trades through; authored orphan cleanup cancels protections and offsets remaining long via MARKET.",
        "interval":"1s native polling and modeled 250ms cleanup; signed trades and causal book replay",
        "trades":1,"unsettled":0,"gross_wins":0,"fee_wins":0,"net_wins":0,
        "gross":float(gross),"fees":float(fees),"after_fees":float(after),"net":float(net),"funding":0,"execution":0,
        "gross_dd":float(-gross),"fee_dd":float(-after),"net_dd":float(-net),"net_dd_pct":float(-net/13),
        "realized_gross":float(gross),"realized_after_fees":float(after),"realized_net":float(net),
    }
    report = {
        "id":4425,"coverage":coverage,"metrics_ledger":result,
        "scope":"One dated source-faithful conditional simulation. No observed private account fill or claim of expected performance.",
        "source":{
            "publisher":old["publication_url"],"sha256":old["script_sha256"],
            "official_open_close_one_way":"https://www.fmz.com/bbs-topic/10133",
            "parameters":old["defaults"],
            "path":"Unchanged original init, onTick, updateAccount, updateTick, makeOrder, waitOrder, cancelAll, closeAll and onexit. Detached host and UI-only status stub. R73 fallback required two open wallets; signed trade precedence makes the earlier native orphan branch the correct continuation in this fixture.",
        },
        "execution":{
            "clock":tape["timeline"],"closed_order_states":status,"native_trace":native["log"],
            "signed_trade_traversal_proof":target,"market_depth_proof":witnesses,"legs":legs,"terminal":native["halt"],
            "queue_model":"Unchanged 0.022 BTC resting target fills at own limit 10594.41 after first strictly lower signed 5.225 BTC Sell print at 10594.26. No earlier qualifying or same-price opposing trade in replay. Receipt uses conservative later observed normalized capture. This is a conditional price-priority inference.",
            "timing_model":"October 1 first-month sample frozen in R73. Then 1s poll and 250ms market-transport model. All three used price/size levels were independently corroborated by raw depth updates and contemporaneous top quotes. Closing snapshot had 0.058 BTC and newer causal raw quote still had 0.026 BTC at 10586.33, each enough for 0.022.",
            "stop_and_liquidation":"Both wallets start ONE-WAY. Long cross and short isolated 50x. Signed price-priority target closes short before its orphan poll at 16:16:04 UTC. All remaining protections canceled; no liquidation or triggered STOP before confirmed flat. Native plain opposite SELL offsets the long in ONE-WAY; later cancel cannot change already filled market order.",
            "wallet_assumptions":"5/8 USDT pre-funded, 0.01/.001 filters and .004 maintenance model inherited from R73. The contemporaneous authenticated exchange metadata and wallet receipt are unavailable. Near-date primary margin-rate table retained for context.",
            "margin_rate_context":"https://www.binance.com/en/support/announcement/detail/f55d25695ca8453ab4c132c1fd4dc36a",
            "margin_and_marks":tape["marks"],
            "cleanup_quote_sensitivity_USDT":{latency:ev["vwap"] for latency,ev in tape["market_sensitivity"].items()}
        },
        "fees_and_risk":{
            "starting_combined_equity_USDT":13,"full_gross_USDT":gross,"total_fees_USDT":fees,"net_USDT":net,
            "historical_regular_fee_schedule":"https://www.binance.com/en/support/announcement/detail/360037673592",
            "taker_fee_rate":TAKER,"maker_fee_rate":MAKER,
            "official_funding_rate_archive":"https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2020-10.zip",
            "funding_settlement":funding_evidence,"gross_aggregate_funding_USDT":sum(funding_cash),
            "funding_wallet_credits":"Same mark and rate on each equal and opposite leg, short credit allocated to available balance rather than isolated collateral. Both wallet ledgers independently reconciled.",
            "funding_wallet_guide":"https://www.binance.com/en/blog/futures/457299340443288694",
            "wallets_flat":wallets,"closed_equity_net_drawdown_USDT":-net,"marked_equity_drawdown_USDT":dd,
            "count":"One strategy cycle completed via four individual fills. Closed equity drawdown is on the combined 13 USDT. Intracycle witnessed mark-to-market is reported separately.",
        },
        "provenance":{
            "normalized_binance_reference":"https://docs.tardis.dev/historical-data-details/binance-futures",
            "raw_stream_url":"https://api.tardis.dev/v1/data-feeds/binance-futures?from=2020-10-01",
            "raw_filter":{"channels":["depth","bookTicker","aggTrade"],"symbols":["btcusdt"],"minute_offsets":[0,976]},
            "official_agg_url":"https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-10-01.zip",
            "archives_sha256":{**tape["source_digests"],**{f:sha(ROOT/f) for f in (
                "raw-lower-0000.bin","raw-lower-1616.bin","funding202010.zip","execution_inputs4425.json")}},
            "deterministic_offline_receipt_sha256":sha(p),
            "programs":{f:sha(ROOT/f) for f in ("stage_execution4425.py","lifecycle4425.cjs","verify_execution4425.py")},
        }
    }
    emit(NAME+".json",report)
    emit(NAME+"-workbook.json",{"coverage":coverage,"source_report":NAME+".json","results":[result]})
    print("Verification passed with both wallets flat and no active orders.")
    print("Gross",gross,"fees",fees,"net",net,"closed DD",-net,"marked DD",dd["net"])
    print("Report",sha(ROOT/(NAME+".json")))
    print("Workbook",sha(ROOT/(NAME+"-workbook.json")))


if __name__ == "__main__":
    main()
