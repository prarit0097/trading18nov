import argparse
import json
import sys
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from replay4650 import DAY, END, FEE, H, INITIAL, M, MARKETS, PIN, ROOT, START, build_days, dd, funding_map, pin_tick, snapshot_bars

NAME = "fmz-native-round97-4650-minute-quantity-boundary.json"


def load(path):
    return json.loads(path.read_bytes())


def d(row,key):
    return D(row[key])


def audit(market, sc, archive, extra):
    step = MARKETS[market]
    source = archive.ohlcv(market,"1h")
    market_funding = funding_map(archive, market, extra)
    calendars = {n:snapshot_bars(step,build_days(source, offset),offset)
                 for n,offset in (("utc",0),("utc_plus8",16*H))}
    orders = {}
    cohorts, all_bounds = 0, 0
    for name, r in sc.items():
        clock, zero, _ = name.split("|")
        clears = r["ledger"]
        open_ = [r["terminal"]] if r["terminal"] else []
        actual = [*clears,*open_]
        if zero == "reject":
            assert not clears and not r["trades"] and len(open_) == 1
        cash = INITIAL
        last_exit = START
        for i, row in enumerate(actual):
            close = i < len(clears)
            begin = row["entry_ms"]
            until = row["exit_ms"] if close else END
            stamp = row["entry_posted_ms"]
            size = d(row,"size")
            assert last_exit <= begin < until <= END and stamp <= begin < stamp + DAY
            assert calendars[clock][stamp]["last_observation"] + DAY == stamp
            order = row["entry_trigger_prices"]
            if row["entry_rule"] == "Long":
                assert row["side"] == 1 and d(order,"buy") == calendars[clock][stamp]["entry"]
                assert d(row,"fill") == d(row,"ref") and d(row,"fill") <= d(order,"buy")
                assert abs(cash / d(row,"fill") - size) < D(".001")
                key = (stamp,begin,"Long",str(order["buy"]))
                orders[key] = (row,step)
            else:
                assert zero=="one" and row["side"]==-1 and size==1 and begin==last_exit
                assert d(row,"fill") == d(clears[i-1],"exit_fill")
                assert row["entry_rule"] == clears[i-1]["exit_rule"]
            seen = row["funding_legs"]
            posted = [t for t in market_funding if begin < t <= until and t < END]
            assert len(seen)==len(posted)
            total = D(0)
            for t,e in zip(posted,seen,strict=True):
                rate, mark, raw, iv = market_funding[t]
                assert e["ms"]==t and e["rate_ms"]==raw and iv==e["resolution"]
                assert d(e,"rate")==rate and d(e,"mark")==mark
                flow = -row["side"] * size * rate * mark
                assert d(e,"credit")==flow
                total += flow
            assert total==d(row,"funding")
            if close:
                cohorts += 1
                settle = d(row,"exit_fill")
                apparent = row["side"] * size * (d(row,"exit_ref") - d(row,"ref"))
                fees = size * (d(row,"fill")+settle)*FEE
                gap = apparent-row["side"]*size*(settle-d(row,"fill"))
                assert apparent == d(row,"pnl") and gap==d(row,"execution") and fees==d(row,"total_fees")
                assert apparent-fees-gap+total==d(row,"net")
                assert apparent-fees==d(row,"after_fees")
                cash += d(row,"net")
                if row["exit_rule"]!="Long":
                    assert row["side"]==1
                    post, trigger = row["exit_posted_ms"], row["exit_trigger_prices"]
                    avg = d(row,"fill")*(1+FEE)
                    assert d(trigger,"stop") == pin_tick(avg*D(".98"),step)
                    assert d(trigger,"take") == pin_tick(avg*D("1.05"),step)
                    assert begin < post <= until < post+DAY
                    key=(post,until,row["exit_rule"],str(trigger["stop"]),str(trigger["take"]))
                    orders[key]=(row,step)
                last_exit = until
        assert d(r,"net")==sum((d(t,"net") for t in clears),D(0))
        assert d(r,"gross")==sum((d(t,"pnl") for t in clears),D(0))
        assert r["trades"]==len(clears) and r["unsettled"]==len(open_)
        assert r["net_wins"]==sum(d(t,"net")>0 for t in clears)
        x,p=dd([d(t,"net") for t in clears])
        assert (x,p)==(d(r,"net_dd"),d(r,"net_dd_pct"))
        assert not r["ambiguous_one_minute"]
        all_bounds+=len(actual)

    # Re-read 1m archives independently, and witness each first eligible
    # crossing within its actual final submission interval.
    entries = defaultdict(list)
    for key, x in orders.items():
        entries[key[0]].append((key,x[0],x[1]))
    active = []
    verified=set()
    for candle in archive.rows(market,"1m",minimum="2022-12"):
        t=int(candle[0])
        if t < START: continue
        if t >= END: break
        active.extend(entries.get(t, []))
        if not active:
            continue
        o,h,l = (D(v) for v in candle[1:4])
        waiting=[]
        for key,row,tick in active:
            _, expected, name, *data = key
            if name=="Long":
                limit = D(data[0])
                meets = min(o,l) <= limit-tick
                if meets: assert min(o,limit) == d(row,"fill")
            else:
                sl,tp = map(D,data)
                meets = l<=sl or h>=tp+tick
                if meets:
                    stop = o<=sl or (o<tp+tick and l<=sl)
                    assert (name=="Stop")==stop
                    price = min(o,sl)-tick if stop else max(o,tp)
                    assert price == d(row,"exit_fill")
            if meets:
                assert t==expected,(market,key,t)
                verified.add(key)
            else:
                assert t<expected
                waiting.append((key,row,tick))
        active=waiting
    assert verified==orders.keys()
    return {"closed_portfolio_positions_recomputed":cohorts,
            "positions_including_terminal_validated":all_bounds,
            "unique_first_market_crossings":len(verified)}


def main(archive, extra):
    data=load(ROOT/"replay4650.json")
    proof={asset:audit(asset,v,archive,extra) for asset,v in data.items()}
    synthetic=load(ROOT/"piner-zero4650.json")
    assert synthetic["version"]=="0.13.0" and len(synthetic["receipts"])==4
    for r in synthetic["receipts"]:
        expected = r["opposite_entry_requested_quantity"]
        assert r["closed_count"]==1 and r["terminal_qty"]==-expected
    for market, variants in data.items():
        for clock in ("utc","utc_plus8"):
            assert variants[f"{clock}|one|True"]==variants[f"{clock}|one|False"]
        assert d(variants["utc|one|True"],"net") * d(variants["utc_plus8|one|True"],"net") < 0
    report={
       "coverage":[[4650,"Pending · minute replay changes P&L sign across plausible session clocks",
           "Sixteen causal BTC/ETH diagnostic ledgers compare touched-on-minute orders and explicit zero handling. Under the inferred one-unit reversal, net P&L changes sign on both markets between UTC and UTC+8 candles. Controlled Pine runtime can close without opening short on literal zero. The historic FMZ planner, clock and original fills remain unresolved."]],
       "results":[],
       "markets":data,"audit":proof,"literal_quantity_probe":synthetic,
       "pinned_source_sha256":PIN,
       "snapshot_documentation": {
           "publisher":"https://www.fmz.com/strategy/431665",
           "fmz_pine":"https://www.fmz.com/doc/9293",
           "upstream_engine":"https://github.com/heyphat/piner",
           "binance_archives":"https://github.com/binance/binance-public-data"},
       "scope": {
           "amounts":"Quoted USDT. 50,000 USDT research seed, 1 bp per fill, one-tick through for limit and market-stop quote offset. Binary archive marks apply at nominal 8h boundary preceding same-minute order replay.",
           "timing":"Three completed daily OHLC4 candles generate the long bid at open of next daily interval. Planned stop and take are enabled only at the next completed daily decision after entry. An opposing entry is applied as close to flat, close plus one base unit, or no action according to the separately named assumption.",
           "execution":"All fills are modeled. Favorable limit gaps improve to the minute open. Each venue candle records aggregate price crossing and cannot prove a particular order was admitted or filled.",
           "engine_control":"The standalone broker control starts from one synthetic long and separately tests a profit and stop-side reversal. It verifies the open-source Piner 0.13.0 zero case and explicit one-unit control. It does not replicate the production FMZ compiler or provide source-original scores.",
           "native_evidence":"The historical FMZ terminal short supports an inferred one-unit size, but the 2023 execution clock, exact zero handling and booked fills remain unavailable."
       }
    }
    raw=(json.dumps(report,default=str,ensure_ascii=False,indent=2)+"\n").encode("utf8")
    (ROOT/NAME).write_bytes(raw)
    print("Verified independent minute crossings and cash", proof, sha256(raw).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("minute_archive",type=Path)
    p.add_argument("r95_scratch",type=Path)
    p.add_argument("r95_code",type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(a.r95_code.resolve()))
    from replay2823 import Archives
    main(Archives(a.minute_archive),a.r95_scratch)
