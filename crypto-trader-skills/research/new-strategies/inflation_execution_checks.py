"""Independent timeline, portfolio and cost checks for vintage CPI research."""
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
import unittest

from alt_public_verify import near
from basket_replay import plan
from calendar_impulse_verify import verify_state
from alt_public_verify import mark_levels

ROOT=Path(__file__).resolve().parent
SYMBOLS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
QTY=dict(zip(SYMBOLS,(D(".003"),D(".03"),D("3"),D("3"))))


def sunday(year,month,n):
    start=date(year,month,1)
    return start+timedelta(days=(6-start.weekday())%7+7*(n-1))


def eastern_offset(day):
    # BLS announcements are daytime. US daylight saving starts the second Sunday of
    # March and ends the first Sunday of November during these enrolled years.
    return 4 if sunday(day.year,3,2)<=day<sunday(day.year,11,1) else 5


def local_stamp(day,hour,minute):
    wall=datetime(day.year,day.month,day.day,hour,minute,tzinfo=timezone.utc)
    return int((wall+timedelta(hours=eastern_offset(day))).timestamp())


def placebo_stamp(release,release_day,announcements):
    local=datetime.fromtimestamp(release,timezone.utc)-timedelta(hours=eastern_offset(release_day))
    assert local.date()==release_day and local.second==0
    day=release_day-timedelta(days=7)
    while True:
        t=local_stamp(day,local.hour,local.minute)
        if t not in announcements:return t
        day-=timedelta(days=7)


def stamp(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp())


def direction(current,previous):
    if any(v is None for v in (*current,*previous)):return None
    a,b=[D(str(x))-D(str(y)) for x,y in zip(current,previous)]
    if a>0 and b>0:return -1
    if a<0 and b<0:return 1
    return 0


def as_bar(row):return dict(zip(("time","open","high","low","close","volume"),row))


def status(t,series,meta,sign,cash,used):
    hist={s:[as_bar(b)] if (b:=series[s].get(t-60)) else [] for s in SYMBOLS}
    if any(not h or h[0]["volume"]<=0 for h in hist.values()):return "inactive_prior"
    side=dict.fromkeys(SYMBOLS,sign)
    plan_=plan(hist,side,t,meta,cash,used)
    if not plan_:return "planning_veto"
    if any(series[s].get(t,[0]*6)[5]<3 for s in SYMBOLS):return "entry_insufficient"
    risks=margin=D(0)
    for order in plan_[0]:
        s=order["symbol"];q=QTY[s];p=D(str(series[s][t][1]))
        assert int(order["leverage"]) in (1,2,5) and q==3*D(meta[s]["contract_value"])
        sl,tp=mark_levels(p,D(meta[s]["tick_size"]),sign)
        turnover=(p+max(sl,tp))*q
        buffer=turnover*max(D(".001"),D(meta[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
        risk=abs(sl-p)*q+buffer+turnover*D(".00030")+D(".50")
        if risk>10:return "reserve_veto"
        risks+=risk;margin+=p*q/order["leverage"]+buffer
    if risks+used>30 or margin>cash*D(".8"):return "reserve_veto"
    return "admitted"


def check_arm(times,section,series,meta,start,counts):
    assert [(r["t"],r["direction"]) for r in section["events"]]==times
    cash=peak=start;dd=D(0);used=defaultdict(D);suspended=False;matches=defaultdict(dict)
    seen={k:Counter() for k in ("account","candidate","reverse","long")};metrics=defaultdict(list)
    marks=defaultdict(list)
    for t,sign in times:
        assert sign in (-1,1)
    for event in section["events"]:
        t,sign=event["t"],event["direction"];day=(t+19800)//86400
        for name,sd in (("candidate",sign),("reverse",-sign),("long",1),("account",sign)):
            account=name=="account"
            st=event["account"] if account else event["standalone"][name]
            flag=st["status"];seen[name][flag]+=1
            if account and suspended:
                assert flag=="suspended";continue
            nominal,dayloss=(cash,used[day]) if account else (start,D(0))
            independent=status(t,series,meta,sd,nominal,dayloss)
            if independent=="admitted":assert flag in ("unknown_exit","settled")
            else:assert independent==flag
            result=verify_state(t,st,sd,series,meta,nominal,dayloss,counts)
            if flag=="unknown_exit" and account:suspended=True
            if result is None:continue
            net,loss=result;matches[name][t]=net;metrics[name].append(st["model"])
            if account:
                cash+=net;peak=max(peak,cash);dd=max(dd,peak-cash)
                for z,v in loss:used[(z+19800)//86400]+=v
        for name,sd in (("candidate",sign),("reverse",-sign),("long",1)):
            total=D(0)
            for s in SYMBOLS:
                a,b=[series["MARK:"+s].get(z) for z in (t,t+600)]
                if a is None or b is None:total=None;break
                entry,exit_=D(str(a[1])),D(str(b[1]))
                total+=QTY[s]*(sd*(exit_-entry)-D(".00089")*(exit_+entry))
            if total is None:assert event["marks"][name] is None
            else:near(event["marks"][name],total);marks[name].append(total)
    for name in seen:
        vals=section["account"] if name=="account" else section["standalone"][name]
        assert vals["n"]==len(matches[name]) and vals["wins"]==sum(v>0 for v in matches[name].values())
        assert vals["counts"]==seen[name]
        if matches[name]:near(vals["net"],sum(matches[name].values()))
        else:assert vals["net"] is None
        for k in ("stress","gross","fee","drag"):
            if metrics[name]:near(vals[k],sum(v[k] for v in metrics[name]))
            else:assert vals[k] is None
    for name in ("candidate","reverse","long"):
        row=section["marks"][name];arr=marks[name]
        assert row["n"]==len(arr) and row["wins"]==sum(x>0 for x in arr)
        if arr:near(sum(arr),row["net"])
        else:assert row["net"] is None
    for name in ("reverse","long"):
        both=matches[name].keys()&matches["candidate"].keys();v=section["paired"][name]
        assert v["n"]==len(both)
        if both:
            near(sum(matches[name][u] for u in both),v["control"])
            near(sum(matches["candidate"][u] for u in both),v["candidate"])
    stats=section["account"]
    if suspended:assert stats["terminal_net"] is None and stats["terminal_drawdown"] is None
    else:near(stats["terminal_net"],cash-start);near(stats["terminal_drawdown"],dd)
    if matches["account"]:near(stats["observed_drawdown"],dd)
    else:assert stats["observed_drawdown"] is None
    counts["arm_venue_paths"]+=1
    return matches["candidate"]


class TimingTests(unittest.TestCase):
    def test_daylight_saving_placebo_same_wall_time(self):
        cases=(("2025-03-12", "2025-03-12T12:30", "2025-03-05T13:30"),
               ("2026-03-11","2026-03-11T12:30","2026-03-04T13:30"),
               ("2025-11-05","2025-11-05T13:30","2025-10-29T12:30"),
               ("2026-11-04","2026-11-04T13:30","2026-10-28T12:30"))
        for ymd,actual,prior in cases:
            day=date.fromisoformat(ymd)
            self.assertEqual(local_stamp(day,8,30),stamp(actual))
            self.assertEqual(placebo_stamp(stamp(actual),day,set()),stamp(prior))

    def test_already_enrolled_and_explicit_delays(self):
        a=stamp("2025-03-12T12:30"); prior=stamp("2025-03-05T13:30")
        self.assertEqual(placebo_stamp(a,date(2025,3,12),{prior}),stamp("2025-02-26T13:30"))
        self.assertEqual((a+60,a+300),(stamp("2025-03-12T12:31"),stamp("2025-03-12T12:35")))

    def test_economic_comparison(self):
        self.assertEqual(direction((.3,.4),(.2,.3)),-1)
        self.assertEqual(direction((.2,.2),(.3,.3)),1)
        self.assertEqual(direction((.3,.2),(.3,.3)),0)
        self.assertEqual(direction((-.3,.2),(-.4,.3)),0)
        self.assertIsNone(direction((.3,None),(.3,.2)))

    def test_synthetic_market_admission_partial_and_no_entry(self):
        from calendar_impulse import evaluate,tape
        from unittest.mock import patch
        import calendar_impulse
        from basket_replay import PRODUCTS

        t=stamp("2026-03-11T12:31");meta=json.loads(PRODUCTS.read_bytes())["products"]
        for base,missing in (([60000,1700,70,.9],None),([60000,1700,70,.9],"exit"),
                             ([60000,1700,70,.9],"prior"),([110000,3500,180,1.8],None)):
            array={}
            for s,p in zip(SYMBOLS,base):
                for key in (s,"MARK:"+s):
                    array[key]=[[z,p,p,p,p,10] for z in range(t-60,t+601,60)]
                if s=="XRPUSD" and missing:
                    at=t-60 if missing=="prior" else t+600
                    array[s]=[bar for bar in array[s] if bar[0]!=at]
            for capital in (D("136.8"),D(1000)):
                with patch.object(calendar_impulse,"CASH",capital):
                    result=evaluate([(t,-1)],tape(array),meta)
                series={s:{b[0]:b for b in bars} for s,bars in array.items()}
                check_arm([(t,-1)],result,series,meta,capital,Counter())
                if missing=="exit":self.assertIsNone(result["account"]["terminal_net"])
                elif missing=="prior":self.assertEqual(result["account"]["n"],0)
                elif base[0]==110000:self.assertEqual(result["account"]["n"],int(capital==1000))


def audit(check_cache=False):
    source=ROOT/"inflation_vintage_events.json"
    raw_source=source.read_bytes()
    dates=json.loads(raw_source)["events"]
    packbuf=(ROOT/"inflation_execution_market.json.gz").read_bytes()
    pack=json.loads(gzip.decompress(packbuf))
    score=json.loads(gzip.decompress((ROOT/"inflation_execution_results.json.gz").read_bytes()))
    digest=lambda b:sha256(b).hexdigest()
    assert digest((ROOT/"inflation_execution_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==pack["protocol"]
    assert pack["vintage_sha256"]==digest(raw_source) and score["market_sha256"]==digest(packbuf) and score["orders"]==0
    reference={x["reference_month"]:x for x in dates}
    events={}
    enrolled={v["t"] for v in dates}
    counts=Counter()
    expected_states={}
    for row in dates:
        dt=date.fromisoformat(row["release_date"]);t=row["t"]
        assert local_stamp(dt,8,30)==t
        month=date.fromisoformat(row["reference_month"]+"-01")
        last=(month-timedelta(days=1)).isoformat()[:7]
        if last in reference:
            for k in ("headline","core"):
                assert row["previous_"+k]==reference[last][k]
        side=direction((row["headline"],row["core"]),(row["previous_headline"],row["previous_core"]))
        assert side==row["side"],(dt,side,row["side"])
        placebo=placebo_stamp(t,dt,enrolled)
        if t-placebo!=604800:counts["placebos_not_exactly_168h"]+=1
        flag="unknown" if side is None else "abstain" if not side else "signal"
        events[t]=dict(release=t,placebo=placebo,side=side or None,state=flag,reference_month=row["reference_month"])
        expected_states[t]=flag
    assert sorted(events.values(),key=lambda e:e["release"])==pack["events"]
    counts["official_events"]+=len(events)
    clocks={t for v in events.values() for t in (v["release"],v["placebo"])}
    markets={}
    terms=json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    symbols=(*SYMBOLS,*("MARK:"+s for s in SYMBOLS))
    for venue,host in (("demo","cdn-ind.testnet.deltaex.org"),("production","api.india.delta.exchange")):
        series={s:{} for s in symbols};known=set()
        assert pack["products"][venue]==terms[venue+"_products"]
        for receipt in pack["receipts"][venue]:
            s,t=receipt["symbol"],receipt["start"]
            url=urlsplit(receipt["url"])
            assert url.scheme=="https" and url.netloc==host and url.path=="/v2/history/candles"
            assert parse_qs(url.query)==dict(symbol=[s],start=[str(t)],end=[str(t+959)],resolution=["1m"])
            assert (t,s) not in known and s in symbols and t in clocks
            known.add((t,s))
            stamp_set=set()
            for r in receipt["rows"]:
                u,o,h,l,c,v=r
                assert t<=u<t+960 and u%60==0 and u not in stamp_set
                assert 0<l<=min(c,o)<=max(c,o)<=h and v>=0 and int(v)==v
                stamp_set.add(u)
                assert series[s].setdefault(u,r)==r
            if check_cache:
                p=Path("F:/Trade-research-scratch/inflation-execution")/(digest(receipt["url"].encode())+".gz")
                body=gzip.decompress(p.read_bytes())
                assert digest(body)==receipt["response_sha256"]
                reply=json.loads(body)
                observed=[[r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0] for r in reply["result"] if t<=r["time"]<=t+959]
                assert sorted(observed)==receipt["rows"]
            counts["source_pages"]+=1;counts["source_candles"]+=len(receipt["rows"])
        assert known=={(t,s) for s in symbols for t in clocks}
        markets[venue]=series
    for year in ("2025","2026"):
        period=[e for e in events.values() if datetime.fromtimestamp(e["release"],timezone.utc).year==int(year)]
        span=score["periods"][year]
        assert Counter(e["state"] for e in period)==span["classified"]
        refs=defaultdict(dict)
        for name,key,delay,cash in (("primary","release",60,D("136.8")),("delayed","release",300,D("136.8")),
                                    ("placebo","placebo",60,D("136.8")),("primary_1000","release",60,D(1000))):
            signals=sorted((e[key]+delay,e["side"]) for e in period if e["side"])
            assert set(span["arms"][name])==set(markets)
            for v in markets:
                refs[v][name]=check_arm(signals,span["arms"][name][v],markets[v],pack["products"][v],cash,counts)
        for v,results in refs.items():
            match=[]
            for e in period:
                a=results["primary"].get(e["release"]+60)
                b=results["placebo"].get(e["placebo"]+60)
                if a is not None and b is not None:match.append((a,b))
            stored=span["paired"][v]
            assert stored["priced"]==len(match) and stored["primary_better"]==sum(a>b for a,b in match)
            if match:
                near(sum(a for a,b in match),stored["primary_net"]);near(sum(b for a,b in match),stored["placebo_net"])
            else:assert stored["primary_net"] is None and stored["placebo_net"] is None
    print(dict(counts))


if __name__=="__main__":
    import sys
    audit("--check-cache" in sys.argv)


