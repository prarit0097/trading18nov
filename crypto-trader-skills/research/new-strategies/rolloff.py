"""Anticipate exact flat-price source crossover arithmetic on two predeclared archives."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from grid_release import load, seal
from holdout_calendar import utc_date, COINS
from openlot_802_transfer import evaluate
from runner_tranche import bars, fixed_account_summary

ROOT=Path(__file__).resolve().parent
BLOCKS=(("july","2026-07-11","seasonal_room_07_production.json.gz"),
        ("november","2026-11-22","seasonal_room_production.json.gz"))
HURDLE=D("0.00267")


def archives(label,production):
    maps=defaultdict(dict); hashes={}
    for venue,files in (("demo",[f"native_reactivation_{label}_demo_{n}.json.gz" for n in (1,2)]),
                        ("production",[production])):
        for filename in files:
            path=ROOT/filename;hashes[filename]=sha256(path.read_bytes()).hexdigest()
            for page in load(path):
                d=maps[venue,"1m",page["symbol"]]
                for t,o,h,l,c,v in page["rows"]:
                    item=dict(time=t,open=o,high=h,low=l,close=c,volume=v)
                    assert d.setdefault(t,item)==item
    return maps,hashes


def predict(prices):
    p=prices[-1];a=sum(prices[-13:]);b=sum(prices[-49:]);short=sum(prices[-14:])/14
    cross=a/13; regime=(14*b-50*a)/36
    if p<=short and p>max(cross,regime):
        return 1,(p-max(cross,regime))/p
    if p>=short and p<min(cross,regime):
        return -1,(min(cross,regime)-p)/p
    return 0,None


def observed(prices,x):
    a=sum(prices[-14:])/14
    s1=(sum(prices[-13:])+x)/14; s2=(sum(prices[-49:])+x)/50
    return 1 if prices[-1]<=a and x>s1>s2 else -1 if prices[-1]>=a and x<s1<s2 else 0


def run():
    terms=load(ROOT/"openlot_802_market.json.gz")["products"]
    out={}
    for label,day,prod in BLOCKS:
        begin=utc_date(day);end=begin+10*86400
        tape,hashes=archives(label,prod)
        daily=bars(tape["demo","1m","BTCUSD"],begin,end)
        history={r["closeTime"]//1000:D(str(r["close"])) for g in daily for r in g if r["volume"]>0}
        states=Counter();actual=Counter();raw=[]
        for t in range(begin+86400,end,300):
            if t%3600 not in (300,1200,2100):continue
            until=t-300; values=[history.get(u) for u in range(until-49*900,until+1,900)]
            if None in values:states["missing_50_source_bars"]+=1;continue
            side,room=predict(values)
            future=history.get(t+600)
            realized=None if future is None else observed(values,future)
            actual["unknown" if realized is None else str(realized)]+=1
            if not side:
                states["no_projected_cross"]+=1;continue
            assert observed(values,values[-1])==side
            robust=(room>=HURDLE)
            states["robust_cross" if robust else "cross_below_buffer"]+=1
            raw.append(dict(t=t,side=side,buffer_bps=float(10000*room),actual=realized,robust=robust))
        assert sum(states.values())==648
        models={}
        for subset,rows in (("registered",[r for r in raw if r["robust"]]),("unbuffered",raw)):
            events=[dict(t=r["t"],sides=dict.fromkeys(COINS,r["side"])) for r in rows]
            models[subset]={v:{arm:fixed_account_summary(evaluate(events,terms[v],tape,v,arm))
                               for arm in ("candidate","reversed","all_long")} for v in ("demo","production")}
        out[label]=dict(dependencies=hashes,counts=dict(states),actuals=dict(actual),triggers=raw,models=models)
        print(label,states,flush=True)
    source=load(ROOT/"openlot_traces.json.gz")["traces"]["2078"]["results"][0]["source_sha256"]
    seal(ROOT/"rolloff_results.json.gz",dict(blocks=out,orders=0,account_pnl=None,source_sha256=source,
         protocol=sha256((ROOT/"rolloff_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()))


if __name__=="__main__":
    run()
