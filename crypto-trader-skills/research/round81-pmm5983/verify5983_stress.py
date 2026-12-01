
"""Independently check PMM replays, consumed signed volume and inventory-cycle accounting."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import file_digest, sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import csv
import gzip
import json

from replay5983_stress import DATE, PINS

US = 1_000_000
FEE = D(".001")


def iso(t):
    return datetime.fromtimestamp(t/US,timezone.utc).isoformat()


def digest(path):
    with path.open("rb") as file:
        return file_digest(file,"sha256").hexdigest()


def signed_official(path, targets):
    found = {}
    with ZipFile(path) as archive:
        [member] = archive.namelist()
        assert member.removesuffix(".csv")==path.stem
        with archive.open(member) as pipe:
            prior_id = None
            for row in csv.reader(TextIOWrapper(pipe,encoding="ascii",newline="")):
                ident,price,quantity,_,stamp,maker,*_ = row
                ident,stamp = int(ident),int(stamp)*1000
                if prior_id is not None:
                    assert ident==prior_id+1
                prior_id=ident
                if ident not in targets:
                    continue
                assert maker.lower() in {"true","false"}
                found[ident] = (stamp,D(price),D(quantity),"SELL" if maker.lower()=="true" else "BUY")
                if found.keys()==targets:
                    break
    assert found.keys()==targets
    return found


def raw_market(path, asset, targets, inputs):
    found=set()
    consumed=Counter()
    with gzip.open(path,"rt",newline="") as stream:
        for row in csv.DictReader(stream):
            ident=int(row["id"])
            if ident not in targets:
                continue
            assert row["symbol"]==asset+"USDT" and row["exchange"]=="binance"
            assert ident not in found
            found.add(ident)
            stamp,arrival=int(row["timestamp"]),int(row["local_timestamp"])
            price,amount,side=D(row["price"]),D(row["amount"]),row["side"].upper()
            assert (stamp,price,amount,side)==inputs[ident],ident
            for leg in targets[ident]:
                sign=1 if leg["side"]=="BUY" else -1
                assert leg["exchange_us"] == stamp and leg["receipt_us"] == arrival
                assert leg["ack_us"]<stamp<=arrival and leg["side"]!=side
                assert D(leg["trade_price"])==price and D(leg["trade_quantity"])==amount
                assert (D(leg["price"])-price)*sign>0
                taken=D(leg["size"])
                assert taken>0
                consumed[ident]+=taken
                assert consumed[ident]<=amount
            if found==targets.keys():
                break
    assert found==targets.keys()


def quote_checks(path, asset, fills):
    timestamps, prices, gaps = [],[],[]
    previous=0
    with gzip.open(path,"rt",newline="") as stream:
        for row in csv.DictReader(stream):
            recv,exchange=int(row["local_timestamp"]),int(row["timestamp"])
            assert recv>=previous and exchange<=recv
            assert row["exchange"]=="binance" and row["symbol"]==asset+"USDT"
            bid,ask=D(row["bid_price"]),D(row["ask_price"])
            assert 0<bid<=ask
            timestamps.append(recv)
            prices.append((bid,ask))
            if previous and recv-previous>3*US:
                gaps.append((previous,recv))
            previous=recv
    checks=[]
    for group in {item["order"]: item for item in fills}.values():
        ack=group["ack_us"]
        source=ack-1_250_000
        refs=[bisect_right(timestamps,t)-1 for t in (source,ack)]
        assert min(refs)>=0
        ages=[clock-timestamps[i] for i,clock in zip(refs,(source,ack),strict=True)]
        assert min(ages)>=0 and max(ages)<3*US, (asset,group["order"],ages)
        bid,ask=prices[refs[0]]
        mid=(bid+ask)/2
        buy=group["side"]=="BUY"
        expected=(mid*(D(".99") if buy else D("1.01")))//D(".01")*D(".01")
        assert all(D(i["price"])==expected for i in fills if i["order"]==group["order"])
        ack_bid,ack_ask=prices[refs[1]]
        assert expected<ack_ask if buy else expected>ack_bid
        checks.append({"order":group["order"],"source_us":source,"source_quote_receive_us":timestamps[refs[0]],
                       "modeled_ack_us":ack,"ack_quote_receive_us":timestamps[refs[1]],
                       "mid_usdt":str(mid),"limit_usdt":str(expected),"reference_ages_us":ages})
    first,last=min(i["source_us"] for i in checks),max(f["receipt_us"] for f in fills)
    inside=[(a,b) for a,b in gaps if b>=first and a<=last]
    outside=sorted((b-a,a,b) for a,b in gaps if (a,b) not in inside)[-3:]
    return {"scored_order_quotes":checks,
            "gaps_over_3s_during_fill_episode_us":inside,
            "largest_gaps_outside_fill_episode_us":outside,
            "end_quote_local_us":timestamps[-1],
            "end_mid_usdt":str(sum(prices[-1])/2)}


def inventory(fills,replay):
    cycles=[]
    start=None
    gross=fees=q=total_fees=cash=D(0)
    first_index=0
    for i,fill in enumerate(fills):
        if start is None:
            start=fill["receipt_us"]
            first_index=i
        sign=1 if fill["side"]=="BUY" else -1
        lots=D(fill["size"])
        amount=lots*D(fill["price"])
        cost=amount*FEE
        q+=sign*lots
        gross-=sign*amount
        fees+=cost
        cash-=sign*amount+cost
        total_fees+=cost
        assert 4+q>=0
        if q==0:
            cycles.append({"begin_us":start,"end_us":fill["receipt_us"],"fill_count":i+1-first_index,
                           "gross":str(gross),"fees":str(fees),"net":str(gross-fees)})
            gross=fees=D(0)
            start=None
    assert cycles
    assert q==D(replay["inventory_delta"]) and total_fees==D(replay["all_fees_quote"]) and cash==D(replay["cash_delta"])
    assert bool(q)==bool(start)
    assert replay["open_order_count"]==0
    return cycles,{"inventory_delta":str(q),"residual_cash_before_fees":str(gross),"residual_fees":str(fees),
                   "full_day_cash_delta":str(cash),"full_day_fees":str(total_fees),"first_unmatched_receive_us":start}


def drawdown(values):
    peak=running=worst=D(0)
    for value in values:
        running+=value
        peak=max(peak,running)
        worst=max(worst,peak-running)
    return worst


def check_asset(path, asset):
    first=(path/f"{asset}-first.json").read_bytes()
    assert first==(path/f"{asset}-repeat.json").read_bytes()
    replay=json.loads(first)
    assert replay["date"]==DATE and replay["asset"]==asset
    qpath=path/f"feb-{asset}USDT-quotes.csv.gz"
    tpath=path/f"feb-{asset}USDT-trades.csv.gz"
    official=path/f"{asset}USDT-trades-{DATE}.zip"
    for source,expected in zip((qpath,tpath,official),PINS[asset],strict=True):
        assert digest(source)==expected
    assert official.with_suffix(".zip.CHECKSUM").read_text().split()[0]==PINS[asset][-1]
    fills=replay["fills"]
    assert fills==sorted(fills,key=lambda row:row["receipt_us"])
    grouped={}
    for fill in fills:
        grouped.setdefault(fill["trade_id"],[]).append(fill)
    independent=signed_official(official,grouped.keys())
    raw_market(tpath,asset,grouped,independent)
    timing=quote_checks(qpath,asset,fills)
    cycles,residual=inventory(fills,replay)
    for cycle in cycles:
        assert all(not (a<=cycle["end_us"] and b>=cycle["begin_us"] and b-a>=10*US)
                   for a,b in timing["gaps_over_3s_during_fill_episode_us"])
    # Cycle totals are independent of the host's internal FIFO fragmentation.
    for key in ("gross","fees","net"):
        host_total=sum(D(r[key]) for r in replay["matched_fifo_lots"])
        flat_total=sum(D(r[key]) for r in cycles)
        assert host_total==flat_total, (asset,key,host_total,flat_total)
    gross,fees,net=(sum(D(c[k]) for c in cycles) for k in ("gross","fees","net"))
    dd=drawdown(D(c["net"]) for c in cycles)
    gross_dd=drawdown(D(c["gross"]) for c in cycles)
    assert gross-fees==net
    capital=D(replay["initial_mid"])*10
    row={
        "id":5983,"group":"Hummingbot V1 / original-spread spot PMM","market":f"Binance {asset}/USDT spot",
        "period":f"{DATE} {iso(cycles[0]['begin_us'])[11:19]}–{iso(cycles[-1]['end_us'])[11:19]} UTC",
        "exit":"Offsetting native maker fill closes inventory cycle","interval":"1 s + 250 ms receipt",
        "archive_interval":"Event stream","order_family":"Spot maker rotation","quote_currency":"USDT",
        "trades":len(cycles),"unsettled":int(D(residual["inventory_delta"])!=0),
        "gross_wins":sum(D(c["gross"])>0 for c in cycles),"fee_wins":sum(D(c["net"])>0 for c in cycles),
        "net_wins":sum(D(c["net"])>0 for c in cycles),"gross":float(gross),"fees":float(fees),
        "after_fees":float(net),"net":float(net),"execution":0,"funding":0,
        "gross_dd":float(gross_dd),"fee_dd":float(dd),"net_dd":float(dd),"net_dd_pct":float(dd/capital),
        "realized_gross":float(gross),"realized_after_fees":float(net),"realized_net":float(net),
    }
    detail={"replay_sha256":sha256(first).hexdigest(),"independent_receipts":{
               i:[ts,str(px),str(amount),side] for i,(ts,px,amount,side) in independent.items()},
            "closed_cycles":cycles,"residual":residual,"quote_checks":timing,"replay":replay}
    print(asset,len(independent),"verified prints",len(cycles),"cycles",gross,fees,net,
          "residual",residual["inventory_delta"])
    return row,detail


def main(args):
    history=args.history
    screened=(history/"minute-volatility-screen.json").read_bytes()
    rows=json.loads(screened)
    assert len(rows)==72 and Counter(r["asset"] for r in rows)=={"BTCUSDT":36,"ETHUSDT":36}
    for asset in ("BTCUSDT","ETHUSDT"):
        best=min((r for r in rows if r["asset"]==asset),key=lambda v:(
            -min(v["upper_bound_up_candidates"],v["upper_bound_down_candidates"]),v["date"]))
        assert best["date"]==DATE
    data={asset:check_asset(history/DATE,asset) for asset in PINS}
    market={}
    for coin,(book,tape,official) in PINS.items():
        symbol=coin+"USDT"
        slash=DATE.replace("-","/")
        market[coin]={
            "quotes":{"sha256":book,"url":f"https://datasets.tardis.dev/v1/binance/quotes/{slash}/{symbol}.csv.gz"},
            "signed_trades":{"sha256":tape,"url":f"https://datasets.tardis.dev/v1/binance/trades/{slash}/{symbol}.csv.gz"},
            "official":{"sha256":official,"url":f"https://data.binance.vision/data/spot/daily/trades/{symbol}/{symbol}-trades-{DATE}.zip"},
        }
    doc={
        "coverage":[[5983,"Tested · original-spread historical BTC and ETH inventory cycles",
                     "The December 2020 Binance spot stress date produced one fully matched BTC inventory cycle and three ETH cycles at the original 1% spreads and one-unit order size. The post-cycle BTC sale of separately seeded inventory remained unmatched and is shown separately."]],
        "results":[v[0] for v in data.values()],
        "source":"https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/generic/pmm_v1.py",
        "market_inputs":market,
        "stress_date":"2020-12-01 ranked first independently for both assets based on the smaller up/down 1% two-minute envelope count across 36 first-of-month samples, without reference to simulated P&L.",
        "screen_sha256":sha256(screened).hexdigest(),
        "scoring":"All completed inventory-offset cycles on the two separate daily replays. Partial allocations do not inflate the trade denominator.",
        "limits":["Modeled maker cost is 0.10% quote equivalent. Private fees, order queue and venue acknowledgment are unavailable.",
                  "The archived public quote stream has gaps before the fills. Each scored order was generated and admitted with a causally visible snapshot younger than three seconds.",
                  "The BTC delta of minus one represents one additional unmatched sale out of seeded spot assets.",
                  "One stress day with independent asset ledgers does not measure full-market strategy performance."],
        "diagnostics":{k:v[1] for k,v in data.items()},
    }
    args.output.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("history","output"):
        p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
