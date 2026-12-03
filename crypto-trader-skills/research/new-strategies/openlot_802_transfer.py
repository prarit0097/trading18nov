"""Replay the registered, post-selection RSI basket with venue-specific minutes and risk checks."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip,json,sys
from openlot_802_capture import ROOT,CACHE,NAMES,PERIODS,REG,utc
sys.path.insert(0,str(ROOT.parents[1]))
from basket_replay import CASH,DRAG,reserve
from crypto_skills.delta_plan import plan_batch
from residual_minute import leg

def read():
    manifest=json.loads(gzip.decompress((ROOT/"openlot_802_receipts.json.gz").read_bytes()))
    series=defaultdict(dict);meta=defaultdict(dict)
    for dep in manifest:
        if dep["count"] is None:continue
        raw=gzip.decompress((CACHE/(sha256(dep["url"].encode()).hexdigest()+".gz")).read_bytes())
        assert sha256(raw).hexdigest()==dep["hash"]
        v,kind,s=dep["v"],dep["tf"],dep["s"];res=json.loads(raw)["result"]
        if kind=="meta":
            assert res["symbol"]==s and res["contract_type"]=="perpetual_futures" and res["notional_type"]=="vanilla" and not res["is_quanto"]
            meta[v][s]=res;continue
        for row in res:
            t=row["time"];assert t%(300 if kind=="5m" else 60)==0
            assert row["high"]>=max(row["open"],row["close"]) and min(row["open"],row["close"])>=row["low"]>0
            prior=series[v,kind,s].setdefault(t,row);assert prior==row
    return series,meta


def signed_rsi(bars,a,b):
    last=None;previous=None;gains=[];losses=[];up=down=None;sign=0;when=None;state={}
    for tm in range(a-172800,b,900):
        part=[bars.get(tm+k) for k in (0,300,600)]
        active=[x for x in part if x and x["volume"]>0]
        if any(x is None for x in part) or not active:
            last=previous=up=down=None;gains=[];losses=[];sign=0;when=None;continue
        p=active[-1]["close"]
        if last is not None:
            change=p-last;gain=max(change,0);loss=max(-change,0)
            if up is None:
                gains.append(gain);losses.append(loss)
                if len(gains)==14:up=sum(gains)/14;down=sum(losses)/14
            else:up=(13*up+gain)/14;down=(13*down+loss)/14
            if up is not None:
                rsi=100*up/(up+down) if up+down else None
                if rsi is not None and previous is not None:
                    direction=1 if rsi<30<=previous else -1 if rsi>60>=previous else 0
                    if direction:sign,when=direction,tm+900
                previous=rsi
        last=p
        state[tm+900]=(sign,when,previous)
    return state

def decisions(a,b,tape):
    streams={s:signed_rsi(tape["production","5m",s],a,b) for s in NAMES}
    counts=Counter();events=[]
    for t in range(a,b,300):
        if t%3600 not in (300,1200,2100):continue
        cutoff=t-300;valid=[]
        for s in NAMES:
            side,when,rsi=streams[s].get(cutoff,(0,None,None))
            if side and when is not None and 0<=cutoff-when<=86400:valid.append((s,side,when,rsi))
        valid.sort(key=lambda x:(-x[2],x[0]))
        if len(valid)<4:counts["under_four_recent_crosses"]+=1;continue
        chosen=valid[:4]
        if chosen[0][2]!=cutoff:counts["no_new_cross"]+=1;continue
        counts["signal"]+=1
        events.append(dict(t=t,sides={s:d for s,d,_,_ in chosen},last_cross={s:w for s,_,w,_ in chosen},rsi={s:r for s,_,_,r in chosen}))
    assert sum(counts.values())==(b-a)//3600*3
    return counts,events

def trial(e,markets,maps,venue,mode,cash,loss):
    t=e["t"];sides={s:(v if mode=="candidate" else 1 if mode=="all_long" else -v) for s,v in e["sides"].items()}
    inputs=[];prev={}
    for s,side in sides.items():
        p=markets[s];bar=maps[venue,"1m",s].get(t-60)
        if not bar or bar["volume"]<=0:return dict(status="inactive_planning_minute")
        mid=D(str(bar["close"]));prev[s]=mid
        ticker=dict(product_id=p["id"],timestamp=t*10**6,turnover_usd=mid*D(str(bar["volume"]))*D(p["contract_value"]),
                    quotes=dict(best_bid=mid*(1-DRAG),best_ask=mid*(1+DRAG)))
        inputs.append((p,ticker,dict(side=side)))
    opts=plan_batch(inputs,t,cash,loss,contracts=3)
    if opts["status"]!="planned":return dict(status="planning_veto")
    orders=opts["entries"];assert {q["symbol"] for q in orders}==set(sides)
    padded={q["symbol"]:max(prev[q["symbol"]],D(q["limit"])) for q in orders}
    if reserve(orders,padded,sides,markets,cash,loss) is None:return dict(status="planning_reserve_veto")
    opening={s:maps[venue,"1m",s].get(t) for s in sides}
    if any(not x or x["volume"]<3 for x in opening.values()):return dict(status="missing_entry_volume")
    actual={s:D(str(x["open"])) for s,x in opening.items()}
    if reserve(orders,actual,sides,markets,cash,loss) is None:return dict(status="opening_reserve_veto")
    legs={}
    for s,d in sides.items():
        feed=maps[venue,"1m",s]
        trade={u:feed[u] for u in range(t,t+601,60) if u in feed and feed[u]["volume"]>=3}
        legs[s]=leg(t,trade,maps[venue,"1m","MARK:"+s],d,markets[s],True)
    if any(v["status"]!="modeled" for v in legs.values()):return dict(status="unresolved_exit",legs=legs)
    gross,fee,drag=[sum(v[k] for v in legs.values()) for k in ("gross","fee","drag")]
    return dict(status="modeled",legs=legs,gross=gross,fee=fee,drag=drag,net=gross-fee-drag,stress=gross-1.5*(fee+drag))

def evaluate(events,markets,maps,venue,mode):
    cash=peak=CASH;losses=defaultdict(lambda:D(0));dd=D(0);suspended=False;items=[]
    for e in events:
        t=e["t"];day=(t+19800)//86400
        b=trial(e,markets,maps,venue,mode,CASH,D(0))
        if suspended:q=dict(status="suspended")
        elif cash==CASH and not losses[day]:q=b
        else:q=trial(e,markets,maps,venue,mode,cash,losses[day])
        if q["status"]=="unresolved_exit":suspended=True
        if q["status"]=="modeled":
            cash+=D(str(q["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for v in q["legs"].values():losses[(v["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(v["net"])))
        items.append(dict(t=t,account=q,standalone=b))
    ans=dict(events=items)
    for kind in ("account","standalone"):
        allrows=[q[kind] for q in items];closed=[q for q in allrows if q["status"]=="modeled"]
        ans[kind]=dict(statuses=Counter(q["status"] for q in allrows),closed=len(closed),wins=sum(q["net"]>0 for q in closed),
                      totals={k:sum(q[k] for q in closed) if closed else None for k in ("gross","fee","drag","net","stress")})
    ans["account"].update(terminal_net=None if suspended else float(cash-CASH),terminal_dd=None if suspended else float(dd))
    return ans

def portable_market(data,series,meta):
    pack={"signal_5m":{},"execution_1m":{v:{} for v in meta},"products":{}}
    allowed=("id","symbol","tick_size","contract_value","taker_commission_rate","state","trading_status","contract_type","notional_type","is_quanto",
             "underlying_asset","quoting_asset","settling_asset","contract_unit_currency","default_leverage","position_size_limit")
    pack["products"]={v:{s:{k:x[k] for k in allowed if k in x} for s,x in markets.items()} for v,markets in meta.items()}
    for s in NAMES:
        pack["signal_5m"][s]=[[t,x["close"],x["volume"]] for t,x in sorted(series["production","5m",s].items())]
    for s in NAMES:
        times=set()
        for b in data["blocks"].values():
            for e in b["offers"]:
                if s in e["sides"]:times.update(range(e["t"]-60,e["t"]+601,60))
        for v in meta:
            for symbol in (s,"MARK:"+s):
                stream=series[v,"1m",symbol];dest=pack["execution_1m"][v]
                dest[symbol]=[[t,*[stream[t][k] for k in ("open","high","low","close","volume")]] for t in sorted(times) if t in stream]
    p=ROOT/"openlot_802_market.json.gz"
    p.write_bytes(gzip.compress(json.dumps(pack,separators=(",",":"),sort_keys=True).encode(),mtime=0))
    return sha256(p.read_bytes()).hexdigest()


def run():
    assert sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest()=="fe8ca2950675b742e74622c041b628482cb5a985706067e3b6854ef537345b79"
    series,meta=read();evidence=dict(protocol_sha256=sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),blocks={},account_orders=0,actual_account_pnl=None)
    for name,(a,b) in PERIODS.items():
        counts,events=decisions(utc(a),utc(b),series);venues={}
        for v in ("production","demo"):
            scores={m:evaluate(events,meta[v],series,v,m) for m in ("candidate","all_long","reversed")}
            venues[v]=scores
            for k,z in scores.items():print(name,v,k,z["account"]["closed"],z["account"]["totals"]["net"],z["account"]["terminal_net"],z["standalone"]["closed"])
        evidence["blocks"][name]=dict(start=utc(a),end=utc(b),counts=counts,offers=events,venues=venues)
    evidence["portable_sha256"]=portable_market(evidence,series,meta)
    buf=gzip.compress(json.dumps(evidence,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    (ROOT/"openlot_802_results.json.gz").write_bytes(buf)
if __name__=="__main__":run()
