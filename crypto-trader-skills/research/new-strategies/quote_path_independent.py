"""Independent native L2 replay of an observed per-second directional opportunity ceiling."""
from bisect import bisect_right
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from itertools import product
from pathlib import Path
import gzip
import json

ROOT=Path(__file__).resolve().parent
DEFAULT=Path("F:/Trade-research-scratch/depth-replenishment-dec03")
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
CLOCKS=[int(datetime(2026,12,3,3,x,tzinfo=timezone.utc).timestamp()*1000) for x in (15,30,45)]
FEES=D(".00089")
CFG=list(product((1,-1),repeat=4))


def native(row):
    msg=row["message"]
    delays=(row["wall_ms"]*1000-msg["ts"],msg["ts"]-msg["lts"])
    try:
        bids,asks=([tuple(D(str(n)) for n in x) for x in msg[k]] for k in ("b","a"))
        enough=min(len(bids),len(asks))>=8 and min(bids[0][1],asks[0][1])>=3
        if any(len(v)!=2 or not all(x.is_finite() and x>0 for x in v) for v in bids+asks):enough=False
        if not (0<=delays[1]<=3000000 and enough and bids[0][0]<asks[0][0]):return None,delays
        if any(a[0]<=b[0] for a,b in zip(bids,bids[1:])) or any(a[0]>=b[0] for a,b in zip(asks,asks[1:])):return None,delays
        return (bids[0][0],asks[0][0]),delays
    except (ValueError,TypeError,IndexError,ArithmeticError):
        return None,delays


def tape(source):
    terminal=json.loads((source/"terminal.json").read_bytes())
    filename=source/"tape.jsonl.gz"; packed=filename.read_bytes();lines=gzip.decompress(packed).splitlines()
    clocks={s:[] for s in SYMS};books={s:[] for s in SYMS};types=Counter();prev=(-1,-1)
    for i,line in enumerate(lines):
        row=json.loads(line);msg=row["message"];cur=row["wall_ms"],row["mono_us"]
        assert row["sequence"]==i and all(a>=b for a,b in zip(cur,prev));prev=cur
        types[msg["type"]]+=1
        if i==0:assert msg["type"]=="capture_start" and msg["endpoint"]=="wss://socket-ind-pub.testnet.deltaex.org" and set(msg["symbols"])==set(SYMS)
        s=msg.get("sy")
        if msg["type"]=="ob_l2" and s in SYMS:
            p,delay=native(row);clocks[s].append((row["wall_ms"],i));books[s].append((p,delay))
    assert terminal["terminal"]==msg["reason"]=="scheduled_deadline" and msg["type"]=="capture_stop"
    assert len(lines)==terminal["records"] and prev[0]>=CLOCKS[-1]+601000
    return clocks,books,dict(sha256=sha256(packed).hexdigest(),types=types,rows=len(lines))


def selected(clocks,quotes,boundary,strict):
    chosen={}
    for s in SYMS:
        i=bisect_right(clocks[s],(boundary,float("inf")))
        if i>=len(clocks[s]) or clocks[s][i][0]>boundary+1000:return None
        price,delay=quotes[s][i]
        if price is None or strict and delay[0]<0:return None
        chosen[s]=i
    final=max(clocks[s][i] for s,i in chosen.items())
    stale=[];changed=[];local_old=[]
    for s,i in chosen.items():
        at=bisect_right(clocks[s],final)-1
        value,delay=quotes[s][at]
        if at!=i:stale.append(s)
        if value!=quotes[s][i][0] or (strict and delay[0]<0):changed.append(s)
        if final[0]*1000-clocks[s][i][0]*1000+sum(quotes[s][i][1])>3000000:local_old.append(s)
    return dict(px={s:quotes[s][i][0] for s,i in chosen.items()},seq={s:clocks[s][i][1] for s,i in chosen.items()},
                skew_ms=final[0]-min(clocks[s][i][0] for s,i in chosen.items()),refreshed=stale,changed=changed,
                selected_update_over_3s_at_last_receipt=local_old)


def affordable(start,config,products):
    margin=risk=D(0)
    for s,d in zip(SYMS,config):
        p=start[s][d==1];meta=products[s];qty=D(meta["contract_value"])*3;t=D(meta["tick_size"])
        sl=(p*(1-d*D(".01"))/t).to_integral_value(rounding=ROUND_CEILING if d<0 else ROUND_FLOOR)*t
        tp=(p*(1+d*D(".02"))/t).to_integral_value(rounding=ROUND_CEILING if d>0 else ROUND_FLOOR)*t
        turn=qty*(p+max(sl,tp));f=turn*max(D(".001"),D(meta["taker_commission_rate"])*D("1.18")+D(".0001"))
        loss=qty*abs(p-sl)+f+turn*D(".00030")+D(".50")
        if loss>10:return False
        risk+=loss;margin+=qty*p/5+f
    return risk<=30 and margin<=D("136.8")*D(".8")


def analyze(clocks,quotes,t,strict,products):
    series=[selected(clocks,quotes,t+1000*i,strict) for i in range(601)]
    entry=series[0];exits={i:q for i,q in enumerate(series[1:],1) if q is not None}
    result=dict(known_entry=bool(entry),exit_seconds=len(exits),deadline_book=600 in exits,
                exit_max_skew_ms=max((b["skew_ms"] for b in exits.values()),default=None),
                exits_superseded_before_last_receipt=sum(bool(v["refreshed"]) for v in exits.values()),
                exits_price_or_validity_changed_before_last_receipt=sum(bool(v["changed"]) for v in exits.values()),
                exits_any_update_older_than_3s_at_last_receipt=sum(bool(v["selected_update_over_3s_at_last_receipt"]) for v in exits.values()))
    if not entry:return result,None
    result.update(entry_skew_ms=entry["skew_ms"],entry_changed_before_last_receipt=entry["changed"])
    eligible=[c for c in CFG if affordable(entry["px"],c,products)];values={c:{} for c in eligible};points={}
    for i,q in exits.items():
        by_coin={}
        for s in SYMS:
            bid,ask=entry["px"][s];endbid,endask=q["px"][s];qty=3*D(products[s]["contract_value"])
            long=(endbid-ask)*qty;short=(bid-endask)*qty
            f_long=(endbid+ask)*qty*FEES;f_short=(bid+endask)*qty*FEES
            by_coin[s]={1:(long-f_long,long-D("1.5")*f_long),-1:(short-f_short,short-D("1.5")*f_short)}
        for config in eligible:
            values[config][i]=tuple(sum(by_coin[s][d][k] for s,d in zip(SYMS,config)) for k in (0,1))
        if len(eligible)==16:
            optimum=tuple(sum(max(v[1][k],v[-1][k]) for v in by_coin.values()) for k in (0,1))
            assert optimum==tuple(max(values[c][i][k] for c in eligible) for k in (0,1))
            points[i]=optimum
        elif eligible:points[i]=tuple(max(values[c][i][k] for c in eligible) for k in (0,1))
    labels=lambda c:"".join("L" if d>0 else "S" for d in c)
    configs={}
    for cfg,path in values.items():
        positive=[i for i,(v,_) in path.items() if v>0]; dd=D(0);peak=D(0)
        for base,_ in path.values():peak=max(peak,base);dd=max(dd,peak-base)
        configs[labels(cfg)]=dict(best=max((v[0] for v in path.values()),default=None),worst=min((v[0] for v in path.values()),default=None),
                best_stressed=max((v[1] for v in path.values()),default=None),deadline=path.get(600),profitable_seconds=len(positive),
                consecutive_profitable_pairs=sum(i+1 in positive for i in positive),missing_followup=sum(i<600 and i+1 not in path for i in positive))
        result.setdefault("observed_path_drawdown",{})[labels(cfg)]=dd if path else None
    result.update(admitted=len(eligible),best_600s=points.get(600),best_any_second=[max((v[k] for v in points.values()),default=None) for k in (0,1)],
                  best_seconds=[min((i for i,v in points.items() if v[k]==max(a[k] for a in points.values())),default=None) for k in (0,1)],
                  positive_configurations=sum(v["profitable_seconds"]>0 for v in configs.values()),
                  positive_following_pairs=sum(v["consecutive_profitable_pairs"] for v in configs.values()))
    return result,configs


def main(source):
    from basket_replay import PRODUCTS
    meta=json.loads(PRODUCTS.read_bytes())["products"];clocks,quotes,receipt=tape(source)
    outputs={};expected=ROOT/"quote_path_results.json"
    if not expected.exists():raise SystemExit("Wait for primary summary to compare")
    ref=json.loads(expected.read_bytes())
    public=json.loads(gzip.decompress((ROOT/"quote_path_inputs.json.gz").read_bytes()))
    assert receipt["sha256"]==public["source_sha256"] and receipt["rows"]==public["rows"]
    compared=0
    for t in CLOCKS:
        for i,bucket in enumerate(public["clocks"][str(t)]):
            boundary=t+1000*i
            for s in SYMS:
                j=bisect_right(clocks[s],(boundary,float("inf")))
                if j>=len(clocks[s]) or clocks[s][j][0]>boundary+1000:
                    assert s not in bucket;continue
                wall,seq=clocks[s][j];price,ages=quotes[s][j]
                stored=bucket[s];compared+=1
                assert stored["seq"]==seq and stored["received"]==wall and stored["exchange"]==wall*1000-ages[0]
                assert stored["updated"]==stored["exchange"]-ages[1] and stored["strict"]==(price is not None and ages[0]>=0)
                assert (price is None and stored["prices"] is None) or (price==tuple(map(D,stored["prices"])))
        pair={}
        for label,strict in (("relative",False),("strict",True)):
            report,configs=analyze(clocks,quotes,t,strict,meta)
            orig=ref["windows"][str(t)][label];assert report["known_entry"]==orig["entry_available"] and report["exit_seconds"]==orig["observably_priced_exit_seconds"]
            # Match per-configuration extrema before publishing a compact independent report.
            modeled=json.loads(json.dumps(configs or {},default=str))
            assert modeled.keys()==orig["configurations"].keys()
            for tag,m in modeled.items():
                for k,v in m.items():
                    other=orig["configurations"][tag][k]
                    if isinstance(v,str):assert D(v)==D(other)
                    elif isinstance(v,list):assert tuple(map(D,v))==tuple(map(D,other))
                    else:assert v==other
            pair[label]=report
        outputs[str(t)]=pair
    result=dict(tape=receipt,individual_selected_receipts_verified=compared,windows=outputs)
    (ROOT/"quote_path_independent_results.json").write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf8")
    for t,v in outputs.items():
        for k,r in v.items():
            print(t,k,{key:x for key,x in r.items() if key!="observed_path_drawdown"})


if __name__=="__main__":main(DEFAULT)
