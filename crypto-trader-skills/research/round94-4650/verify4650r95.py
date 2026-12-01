from collections import Counter
from csv import reader
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from zipfile import ZipFile
import sys

ROOT=Path(__file__).resolve().parent
RESEARCH=ROOT.parent.parent
PRIOR=RESEARCH/"round91"/"stop4650"
ROUND68=RESEARCH/"round68"/"4650"
sys.path.insert(0,str(PRIOR))
sys.dont_write_bytecode=True
from model_4650_r91 import A, H, DAY, P0, CAPITAL, FEE, agg, archive, bars, documented_ticks, iso, ts
sys.path.pop(0)

START=ts("2022-12-31T16:00")
END=ts("2023-11-08T16:00")
ANCHOR=ts("2023-11-07T16:00")
EXPECTED_COUNT=59
EXPECTED_PNL=D("-9606.009416")
EXPECTED_FEE=D("198.304677033")
EXPECTED_BASIS=D("24961.199")
EXPECTED_FLOAT=D("-9767.301")
NAME="fmz-native-round95-4650-feed-and-cost-basis.json"


def file_hash(p):
    with p.open("rb") as f:
        return sha256(f.read()).hexdigest()


def pack_hash(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()


def read_q(asset,iv):
    path=ROOT/f"fmz-{asset}_USDT.swap-{iv}.json"
    receipt=RECEIPTS[path.name]
    assert file_hash(path)==receipt["sha256"]
    data=json.loads(path.read_bytes())
    assert data["schema"]==["time","open","high","low","close","vol"]
    detail=data["detail"]
    assert detail["alias"]==asset+"USDT" and detail["contractType"]=="swap"
    rows={}
    for t,*r in data["data"]:
        rows[t]=tuple(D(p).scaleb(-detail["quotePrecision"]) for p in r[:4])+(D(r[4]).scaleb(-detail["basePrecision"]),)
    dt=H if iv=="1h" else DAY
    assert len(data["data"])==len(rows) and tuple(rows)==tuple(range(min(rows),max(rows)+dt,dt))
    manifest={"source":receipt["url"],"capture_file_sha256":receipt["sha256"],
              "normalized_schema_data_sha256":pack_hash({k:data[k] for k in ("detail","schema","data")}),
              "first_open_utc":iso(min(rows)),"last_open_utc":iso(max(rows)),"rows":len(rows),
              "contract_metadata":detail}
    return rows,manifest


def verify_archive(p):
    digest=file_hash(p)
    assert digest==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    return digest


def official(p):
    verify_archive(p)
    with ZipFile(p) as z:
        return {int(r[0]):tuple(D(x) for x in r[1:6]) for r in reader(z.read(z.namelist()[0]).decode("ascii").splitlines()) if r[0].isdigit()}


def comparison(x,y):
    common=sorted(set(x)&set(y))
    assert common
    o=[(t,x[t],y[t]) for t in common if x[t][:4]!=y[t][:4]]
    v=[(t,x[t][4],y[t][4]) for t in common if x[t][4]!=y[t][4]]
    return {"common_rows":len(common),"equal_ohlc":len(common)-len(o),"equal_volume":len(common)-len(v),
            "ohlc_mismatch_examples":[[iso(t),u,w] for t,u,w in o[:4]],
            "volume_mismatch_examples":[[iso(t),u,w] for t,u,w in v[:4]]}


def stage():
    qi={}
    receipts={}
    for asset in ("BTC","ETH"):
        q1,r1=read_q(asset,"1h")
        qd,rd=read_q(asset,"1d")
        q_utc={t:agg(q1,t) for t in qd if t+23*H<=max(q1)}
        qi[asset]=(q1,qd)
        receipts[asset]={"fmz_1h":r1,"fmz_1d":rd,"fmz_daily_vs_fmz_hourly_utc":comparison(qd,q_utc)}
    listed=[p for p in sorted(A.glob("BTCUSDT-1h-*.zip"))]
    base={}
    binance={}
    for p in listed:
        binance|=official(p)
        base[p.name]=verify_archive(p)
    receipts["BTC"]["official_1h_sha256"]=base
    receipts["BTC"]["fmz_vs_official_binance_hourly"]=comparison(qi["BTC"][0],binance)
    eth_path=ROUND68/"ETHUSDT-1h-2023-02.zip"

    # Round68 uses its ZIP manifest, together with Binance's canonical archive URL.
    manifest=json.loads((ROUND68/"archive-manifest.json").read_bytes())
    eth_row=next(r for r in manifest if r["file"]==eth_path.name) if isinstance(manifest,list) else manifest[eth_path.name]
    eth_expected=eth_row["sha256"]
    assert file_hash(eth_path)==eth_expected
    with ZipFile(eth_path) as z:
        e={int(r[0]):tuple(D(x) for x in r[1:6]) for r in reader(z.read(z.namelist()[0]).decode("ascii").splitlines()) if r[0].isdigit()}
    receipts["ETH"]["February_official_hourly_sha256"]=eth_expected
    receipts["ETH"]["fmz_vs_official_binance_hourly_February"]=comparison(qi["ETH"][0],e)
    return qi,receipts


def simulate(q, funding, ticks, *, shift, lag, spread, basis_fee, fill):
    realized=fees=carry=D(0)
    pos=0
    amount=basis=D(0)
    source_delay={"next_hour":H,"next_day":DAY}[lag]
    start_key=None
    limit=None
    all_fills=[]
    closure=[]
    peak=CAPITAL
    closed_equity=CAPITAL
    closed_dd=D(0)
    entry_fee=entry_funding=D(0)
    entry_t=None
    for h,track in ticks:
        d=((h-shift*H)//DAY)*DAY+shift*H
        if start_key!=d:
            start_key=d
            limit=sum(sum(agg(q,d-a*DAY)[:4]) for a in (1,2,3))*D(".95")/12
        for t,last in track:
            bid,ask=last-spread,last+spread
            if t==h and h in funding and pos:
                event_funding=-pos*amount*last*funding[h]
                carry+=event_funding
                entry_funding+=event_funding
            event=price=None
            trigger_base=basis*(1+basis_fee)
            armed=pos==1 and ((h//H>entry_t//H) if source_delay==H else (d>((entry_t-shift*H)//DAY)*DAY+shift*H))
            if armed and bid<trigger_base*D(".98"):
                event,price="Stop",bid
            elif armed and bid>trigger_base*D("1.05"):
                event,price="Take",trigger_base*D("1.05") if fill=="limit" else bid
            elif pos<=0 and ask<limit:
                event,price="Long",limit if fill=="limit" else ask
            if event is None:
                continue
            target=1 if event=="Long" else -1
            closing_fee=amount*price*FEE
            gross=pos*amount*(price-basis) if pos else D(0)
            qty=((CAPITAL+realized+gross-fees-closing_fee+carry)/price).quantize(D(".001"),rounding="ROUND_FLOOR") if target>0 else D(1)
            if qty<1:
                continue
            if pos:
                realized+=gross
                fees+=closing_fee
                net=gross-entry_fee-closing_fee+entry_funding
                closed_equity+=net
                peak=max(peak,closed_equity)
                closed_dd=max(closed_dd,(peak-closed_equity)*100/peak)
                closure.append({"entry":iso(entry_t),"exit":iso(t),"side":pos,"qty":amount,"entry_price":basis,
                                "exit_price":price,"gross":gross,"costs":entry_fee+closing_fee,"cash_funding":entry_funding,
                                "net":net,"exit_source":event})
                all_fills.append({"utc":iso(t),"action":"close","source":event,"signed_qty":-pos*amount,"price":price})
            pos,amount,basis,entry_t=target,qty,price,t
            entry_fee=qty*price*FEE
            entry_funding=D(0)
            fees+=entry_fee
            all_fills.append({"utc":iso(t),"action":"open","source":event,"signed_qty":target*qty,"price":price})
    assert abs(fees-sum(r["costs"] for r in closure)-entry_fee)<D("1e-18")
    assert abs(realized-sum(r["gross"] for r in closure))<D("1e-18")
    assert abs(carry-sum(r["cash_funding"] for r in closure)-entry_funding)<D("1e-18")
    assert abs(closed_equity-CAPITAL-sum(r["net"] for r in closure))<D("1e-18")
    unreal=pos*amount*(q[ANCHOR][0]-basis)
    wins=sum(r["net"]>0 for r in closure)
    return {"fill_events":len(all_fills),"terminal_price":basis,"terminal_signed_qty":pos*amount,
            "terminal_float_at_publisher_anchor":unreal,"terminal_margin_10x":amount*basis/10,
            "gross":realized,"total_modeled_fees_including_open":fees,
            "total_public_funding_estimate_including_open":carry,
            "closed_after_fees":sum(r["gross"]-r["costs"] for r in closure),
            "closed_net":closed_equity-CAPITAL,"closed_dd_pct":closed_dd if closure else None,
            "close_count":len(closure),"close_wins_after_fees_and_funding":wins,
            "close_net_win_pct":D(wins)*100/len(closure) if closure else None,
            "publisher_aggregate_discrepancy":{
                "fill_legs_minus_native_event_label":len(all_fills)-EXPECTED_COUNT,
                "realized_gross_minus_native":realized-EXPECTED_PNL,
                "total_fees_minus_native":fees-EXPECTED_FEE,"float_minus_native":unreal-EXPECTED_FLOAT},
            "first_six_model_fills":all_fills[:6],"last_four_model_fills":all_fills[-4:],
            "complete_closed_diagnostic_ledger":closure}


def checksummed_signed_tape(historical):
    ref=ROUND68/"archive-manifest.json"
    meta=json.loads(ref.read_bytes())
    p=ROUND68/"BTCUSDT-aggTrades-2023-02-09.zip"
    def row_for(name):
        return next(r for r in meta if r["file"]==name) if isinstance(meta,list) else meta[name]
    start=ts("2023-02-09")
    basewindows=(0,16)
    output={}
    for shift in basewindows:
        prior_day=((start-shift*H)//DAY)*DAY+shift*H
        day=prior_day if shift==0 else prior_day+DAY
        limit=sum(sum(agg(historical,day-a*DAY)[:4]) for a in (1,2,3))*D(".95")/12
        if shift==16:
            assert all(historical[t][2]>=limit for t in range(start,day,H))
        start_at=max(start,day)
        use_end=ts("2023-02-10")
        assert len([t for t in historical if start_at<=t<use_end])==((use_end-start_at)//H)
        sizes={"entry_full_qty_assuming_conservative_limit_price":(CAPITAL/limit).quantize(D(".001"),rounding="ROUND_FLOOR")}
        stop_cut=limit*(1+FEE)*D(".98")
        take_cut=limit*(1+FEE)*D("1.05")
        output[shift]={"activation_day_start_utc":iso(day),"limit":limit,"buy_input":sizes,
            "doc_fee_basis_stop":stop_cut,"doc_fee_basis_take":take_cut}
    staged=[]
    for name in ("BTCUSDT-aggTrades-2023-02-09.zip","BTCUSDT-aggTrades-2023-02-13.zip","BTCUSDT-aggTrades-2023-02-15.zip"):
        p=ROUND68/name
        digest=file_hash(p)
        assert digest==row_for(name)["sha256"]
        staged.append({"filename":name,"sha256":digest,"url":row_for(name)["url"]})
        active=[(0,kind) for kind in ("entry",)] + [(16,"entry")] if "-09." in name else [(0,"stop")] if "-13." in name else [(16,"take")]
        found={k:None for k in active}
        volume={k:D(0) for k in active}
        attained={}
        last=(-1,-1)
        with ZipFile(p) as z:
            csv=reader(line.decode("ascii") for line in z.open(z.namelist()[0]))
            for r in csv:
                if not r[0].isdigit():
                    continue
                rid,t,price,size,maker=int(r[0]),int(r[5]),D(r[1]),D(r[2]),r[6].lower()=="true"
                assert (t,rid)>last
                last=t,rid
                for shift,kind in active:
                    scope=output[shift]
                    if kind=="entry":
                        accept=t>=ts(scope["activation_day_start_utc"].replace("+00:00","")) and maker and price<scope["limit"]
                    elif kind=="stop":
                        accept=maker and price<scope["doc_fee_basis_stop"]
                    else:
                        accept=(not maker) and price>scope["doc_fee_basis_take"]
                    if not accept:
                        continue
                    k=shift,kind
                    observation={"agg_id":rid,"at_utc":iso(t),"price":price,"size":size,"seller_aggressor":maker}
                    if found[k] is None:
                        found[k]=observation
                    volume[k]+=size
                    needed=scope["buy_input"]["entry_full_qty_assuming_conservative_limit_price"]
                    if volume[k]>=needed and k not in attained:
                        attained[k]=observation|{"cumulative_crossing_size":volume[k]}
        for k in active:
            shift,kind=k
            scope=output[shift]
            scope[kind+"_first_cross"]=found[k]
            scope[kind+"_cumulative_size_witness"]=attained[k]
            assert found[k] and attained[k]
    # No earlier full hourly candle after entry touched the stop or target. A
    # trade tape confirms market-side availability, not maker queue priority.
    for shift,kind in ((0,"stop"),(16,"take")):
        scope=output[shift]
        e=ts(scope["entry_first_cross"]["at_utc"].replace("+00:00",""))
        x=ts(scope[kind+"_first_cross"]["at_utc"].replace("+00:00",""))
        assert x>e
        lower,upper=scope["doc_fee_basis_stop"],scope["doc_fee_basis_take"]
        hour_range=range(e//H*H+H,x//H*H,H)
        conflicting=[{"at_utc":iso(h),"low":historical[h][2],"high":historical[h][1]}
                     for h in hour_range if historical[h][2]<=lower or historical[h][1]>=upper]
        scope["full_hour_bars_checked_between_witnesses"]=len(hour_range)
        scope["earlier_full_hour_bar_conflicts"]=conflicting[:12]
        scope["conflict_count"]=len(conflicting)
    return {"checksummed_inputs":staged,"witnesses":output,
            "limitation":"First qualifying aggressor print and cumulative crossing volume do not establish actual FMZ planner activation, book queue, or historical no-lookahead fill prices and cannot be scored."}


def main():
    q,receipt=stage()
    historical=q["BTC"][0]
    for t in range(START-4*DAY,END,H):assert t in historical
    funding={t//H*H:D(row[2]) for t,row in archive("BTCUSDT-fundingRate-*.zip")}
    funding_receipt={p.name:verify_archive(p) for p in A.glob("BTCUSDT-fundingRate-*.zip")}
    ticks=tuple((t,tuple(documented_ticks(t,historical[t]))) for t in range(START,END,H))
    variants={}
    for shift,lag,spread,basis_fee,fill in product((0,16),("next_hour","next_day"),(P0,D(".1")),(D(0),FEE),("quote","limit")):
        label=f"{shift}utc_{lag}_spread_{spread}_basis_fee_{basis_fee}_{fill}"
        variants[label]=simulate(historical,funding,ticks,shift=shift,lag=lag,spread=spread,basis_fee=basis_fee,fill=fill)
    baseline=variants["0utc_next_hour_spread_0.001_basis_fee_0_quote"]
    assert baseline["fill_events"]==63 and baseline["terminal_price"]==EXPECTED_BASIS
    assert baseline["terminal_float_at_publisher_anchor"]==EXPECTED_FLOAT
    exact=[k for k,v in variants.items() if v["fill_events"]==EXPECTED_COUNT and v["gross"]==EXPECTED_PNL and v["total_modeled_fees_including_open"]==EXPECTED_FEE]
    assert exact==[]
    assert all(v["terminal_price"]!=EXPECTED_BASIS for k,v in variants.items() if "spread_0.1_" in k)
    q_doc=receipt["BTC"]["fmz_1h"]["contract_metadata"]
    assert q_doc["priceTick"]==.1 and q_doc["minQty"]==.001
    prior=PRIOR/"fmz-native-round91-4650-template-terminal-short.json"
    source=A/"4650.md"
    screen=A/"publisher.png"
    assert file_hash(source)=="f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
    assert file_hash(screen)=="344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae"
    result={"round":95,"strategy_id":"4650","status":"pending","results":[],
            "original":{"current_public_description":"https://www.fmz.com/strategy/431665",
                 "public_archive":"https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665",
                 "source_sha256":file_hash(source),"native_screenshot_sha256":file_hash(screen),
                 "prior_evidence_sha256":file_hash(prior),"published_native_event_label":EXPECTED_COUNT,
                 "published_realized":EXPECTED_PNL,"published_fees":EXPECTED_FEE,
                 "terminal_inferred_raw_entry":EXPECTED_BASIS,"terminal_reported_unrealized":EXPECTED_FLOAT,
                 "current_public_html_caveat":"The public strategy page shows first lines and a screenshot, requiring login for full source. The linked dated public archived Pine body is independently pinned, with no posted CSV order log."},
            "first_party_sources":{
                 "position_basis":"https://www.fmz.com/doc/9293#strategy.position_avg_price",
                 "execution_and_quotes":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
                 "historic_template":"https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293",
                 "download_and_stats":"https://www.fmz.com/user-guide/backtesting-system/reading-backtest-results",
                 "metric_boundary":"Current FMZ winningRate is the share of increasing profit-series samples, which cannot fill a closed-trade win-rate field. The screenshot alone cannot derive a closed-trade win rate."},
            "current_response_feed_and_market_receipts":receipt,
            "diagnostic_funding_zip_sha256":funding_receipt,
            "signed_market_paths_under_disclosed_limit_clock":checksummed_signed_tape(historical),
            "current_FMZ_data_diagnostics":{"eligibility":"Preserves Pine signal declarations but assumes old template min=1, explicit zero opposite entry maps to one unit, one-basis quote, 1bp per fee and causal synthetic hours. Alternate fees are charged in all cases; the basis factor only changes the 98/105% trigger. This is unscored.",
                "variant_count":len(variants),"exact_native_event_realized_fee_joint_matches":exact,
                "causal_parent_session":"UTC or UTC+8 chart boundary; use completed three-day SMA, calendar or hourly protection-activation sensitivity; no end-forced close.",
                "filled_quote_boundary":"Current FMZ venue-native tick 0.1 and historical simulator-compatible assumed 0.001 are separate modeled quotes. The venue tick does not attest historical Pine settings.",
                "scenarios":variants},
            "remaining_dependency":"The archived Pine planner or saved dated order logs plus effective simulation settings and ledger. New sources prove market data and implementation differences but do not close native execution identity."}
    out=ROOT/NAME
    out.write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print("report SHA",file_hash(out))
    for asset in receipt:
        print(asset,{k:v for k,v in receipt[asset].items() if "_vs_" in k})
    for k in ("0utc_next_hour_spread_0.001_basis_fee_0_quote","0utc_next_hour_spread_0.001_basis_fee_0.0001_quote",
              "0utc_next_hour_spread_0.1_basis_fee_0.0001_quote","16utc_next_day_spread_0.1_basis_fee_0.0001_limit"):
        v=variants[k]
        print(k,v["fill_events"],v["terminal_price"],v["gross"],v["total_modeled_fees_including_open"])
    for k,r in result["signed_market_paths_under_disclosed_limit_clock"]["witnesses"].items():
        print(k,{a:b for a,b in r.items() if any(x in a for x in ("_first_","conflict_count","_witness"))})


if __name__=="__main__":
    RECEIPTS=json.loads((ROOT/"fmz-receipts.json").read_bytes())
    main()
