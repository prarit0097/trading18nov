"""Read-only validation of the two registered follow-ups; never requests market data."""
import argparse
import gzip
import hashlib
import json
import time
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/openlot-802")
SLOTS=(1796342700,1796372400)
PIN="fe8ca2950675b742e74622c041b628482cb5a985706067e3b6854ef537345b79"
SYMBOLS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
BASE={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
FEE,DRAG=D(".00059"),D(".00030")


def ensure(value,message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def candle_url(v,s,res,start,end):
    return BASE[v]+"history/candles?"+urlencode(dict(symbol=s,resolution=res,start=start,end=end))


def candles(src,start,end,step,mark=False):
    refs={}
    for bar in src:
        t=bar["time"]
        ensure(type(t) is int and start<=t<=end and t%step==0 and t not in refs,"duplicate, out of range or off-grid candle")
        o,h,l,c=[D(str(bar[x])) for x in ("open","high","low","close")]
        v=None if mark and bar.get("volume") is None else D(str(bar["volume"]))
        ensure(all(z.is_finite() for z in (o,h,l,c)) and 0<l<=min(o,c)<=max(o,c)<=h
               and (v is None or v.is_finite() and v>=0),"malformed OHLCV")
        refs[t]=(o,h,l,c,v)
    return refs


def execution_coverage(slot, market, symbols):
    """Separate absent response rows from observed undersized trade minutes."""
    planning = slot - 60
    trade_clocks = range(planning, slot+601, 60)
    mark_clocks = range(slot, slot+600, 60)
    output = {}
    for symbol in symbols:
        trade = market[symbol]
        marks = market["MARK:"+symbol]
        output[symbol] = dict(
            planning_volume=str(trade[planning][4]) if planning in trade else None,
            missing_trade_minutes=[clock for clock in trade_clocks if clock not in trade],
            trade_minutes_below_three=[[clock,str(trade[clock][4])] for clock in trade_clocks
                                       if clock != planning and clock in trade and trade[clock][4] < 3],
            missing_protective_mark_minutes=[clock for clock in mark_clocks if clock not in marks],
        )
    return output


def check_trade_admission(slot, market, symbols, status):
    """Check objective traded-volume gates in the original planner's order."""
    planning = slot - 60
    inactive = any(planning not in market[s] or market[s][planning][4] <= 0
                   for s in symbols)
    ensure((status == "inactive_planning_minute") == inactive,
           "planning activity label differs from source")
    if inactive or status in ("planning_veto","planning_reserve_veto"):
        return
    undersized = any(slot not in market[s] or market[s][slot][4] < 3 for s in symbols)
    ensure((status == "missing_entry_volume") == undersized,
           "entry volume label differs from source")


def rsi_site(bars,start,cut):
    """Apply Wilder's recurrence on each contiguous set of accepted 15-minute bars."""
    segments=[[]]
    for begin in range(start,cut,900):
        sample=[bars.get(begin+i) for i in (0,300,600)]
        if any(b is None for b in sample) or not any(b[4]>0 for b in sample):
            segments.append([]);continue
        close=next(b[3] for b in reversed(sample) if b[4]>0)
        segments[-1].append((begin+900,close))
    s=segments[-1]
    if len(s)<16:
        return None
    differences=[right[1]-left[1] for left,right in zip(s,s[1:])]
    up=sum(max(0,x) for x in differences[:14])/D(14)
    down=sum(max(0,-x) for x in differences[:14])/D(14)
    # Compare cross products instead of dividing by gain+loss at each threshold.
    prev=(up,down);site=None
    for index,change in enumerate(differences[14:],15):
        up=(13*up+max(0,change))/14;down=(13*down+max(0,-change))/14
        pu,pd=prev
        if pu+pd and up+down:
            if 7*pu>=3*pd and 7*up<3*down:
                site=(1,s[index][0])
            elif 2*pu<=3*pd and 2*up>3*down:
                site=(-1,s[index][0])
        prev=(up,down)
    return site


def selection(series,start,cut):
    recent=[]
    for symbol,markets in series.items():
        cross=rsi_site(markets,start,cut)
        if cross and cut-cross[1]<=86400:
            recent.append((cross[1],symbol,cross[0]))
    recent.sort(key=lambda r:(-r[0],r[1]))
    return {s:d for _,s,d in recent[:4]} if len(recent)>=4 and recent[0][0]==cut else {}


def leg(t,price,mark,product,side):
    """Rebuild executable trade-bar exit after a completed mark bar or at the deadline."""
    entry=price[t][0];tick=D(str(product["tick_size"]));qty=3*D(str(product["contract_value"]))
    ensure(tick>0 and qty>0 and price[t][4]>=3,"unpriced entry")
    def rounded(v,upper):
        return (v/tick).to_integral_value(rounding=ROUND_CEILING if upper else ROUND_FLOOR)*tick
    stop=rounded(entry*(1-side*D(".01")),side<0)
    target=rounded(entry*(1+side*D(".02")),side>0)
    u=t+600;reason="deadline";ambiguous=False
    for minute in range(t,t+600,60):
        if minute not in mark:
            return dict(status="missing_trigger_minute",clock=minute)
        opening,high,low,_,_=mark[minute];bottom,top=sorted((stop,target))
        if low>bottom and high<top:
            continue
        hit_stop=low<=stop if side==1 else high>=stop
        hit_target=high>=target if side==1 else low<=target
        reason="target" if (opening-target)*side>=0 or not hit_stop else "stop"
        ambiguous=hit_stop and hit_target and bottom<opening<top
        u=minute+60;break
    if u not in price or price[u][4]<3:
        if reason=="deadline":return dict(status="missing_active_deadline",clock=u)
        return dict(status="missing_next_active_minute",clock=u,trigger=reason)
    exit_price=price[u][0]
    if reason=="target":
        exit_price=min(exit_price,target) if side>0 else max(exit_price,target)
    gross=qty*side*(exit_price-entry);turn=qty*(entry+exit_price)
    return dict(status="modeled",exit_evidence_clock=u,reason=reason,ambiguous_stop_first=ambiguous,
                entry=entry,exit=exit_price,gross=gross,fee=turn*FEE,drag=turn*DRAG,net=gross-turn*(FEE+DRAG))


def same(actual,expected):
    if isinstance(expected,D):
        return abs(D(str(actual))-expected)<=D("0.0000001")
    return actual==expected


def original_response(slot, asof, cache, url, item):
    ensure(slot + 660 <= item["received"] <= asof, "invalid result inspection time")
    key = digest(url.encode())
    if item.get("storage") == "slot_product_http":
        ensure(url in {base + "products/" + s for base in BASE.values() for s in SYMBOLS},
               "unexpected dated product source")
        path = cache / f"future-{slot}-products" / (key + ".json")
        if not path.exists():
            raise FileNotFoundError("dated product response unavailable: " + url)
        record = json.loads(path.read_bytes())
        ensure(record["url"] == url and all(record[k] == item[k] for k in ("requested", "received", "hash")),
               "dated product receipt differs")
        ensure(slot + 660 <= record["requested"] <= record["received"], "invalid product receipt order")
        raw = record["body"].encode("utf-8")
    else:
        ensure(item.get("storage") is None, "unrecognized source storage")
        path = cache / (key + ".gz")
        if not path.exists():
            raise FileNotFoundError("original cached response unavailable: " + url)
        raw = gzip.decompress(path.read_bytes())
    ensure(digest(raw) == item["hash"], "original response SHA differs")
    body = json.loads(raw)
    ensure(body.get("success") is True, "failed official response")
    value = body["result"]
    ensure(len(value) == item["count"], "response count differs")
    return value


def verify(slot,asof,root=ROOT,cache=CACHE):
    ensure(slot in SLOTS,"not a registered clock")
    ensure(digest((root/"openlot_802_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PIN,"wrong registration")
    output=root/f"openlot_802_future_{slot}.json"
    report=dict(slot=slot,earliest_audit=slot+660,actual_fill=None)
    if not output.exists():
        return {**report,"status":"scheduled" if asof<slot+660 else "not_captured","verified_return":None}
    ensure(asof>=slot+660,"premature outcome artifact")
    r=json.loads(output.read_bytes())
    ensure(r["slot"]==slot and r["protocol"]==PIN and r["actual_orders"]==0 and r["account_pnl"] is None,"wrong attribution")
    receipts={x["url"]:x for x in r["receipts"]}
    ensure(len(receipts)==len(r["receipts"]),"duplicate source receipt")
    checked=set()
    def original(url):
        ensure(url in receipts,"missing declared source URL")
        value=original_response(slot,asof,cache,url,receipts[url])
        checked.add(url);return value
    start=(slot//86400)*86400-172800;cut=slot-300
    sources={};missing={}
    for s in SYMBOLS:
        sources[s]=candles(original(candle_url("production",s,"5m",start,cut-1)),start,cut-1,300)
        absent=sorted(set(range(start,cut,300))-set(sources[s]))
        if absent:missing[s]=dict(count=len(absent),first=absent[0],last=absent[-1])
    sides=selection(sources,start,cut)
    incomplete=r["status"]=="incomplete_signal_inputs"
    if incomplete:
        ensure(missing and r.get("signal_input_missing")==missing,"signal input gap evidence differs")
    else:
        # Older immutable receipts published observed-only selection even with missing bars.
        ensure(r["status"]==("signal" if sides else "no_signal"),"RSI selection mismatch")
    report.update(status="verified_signal" if sides else "verified_no_cross_or_roster",
                  signal_input_missing=missing,observed_only_sides=sides,verified_priced_legs=0)
    if incomplete or not sides:
        ensure("proposal" not in r and "standalone" not in r,"unexpected result for empty selection")
    else:
        ensure(r["proposal"]==dict(t=slot,sides=sides) and set(r["standalone"])==set(BASE),"roster/direction differs")
        report["standalone_on_observed_inputs"]={}
        report["execution_coverage"]={}
        for v in BASE:
            products={};market={}
            for s in sides:
                product=original(BASE[v]+"products/"+s)
                ensure(product["symbol"]==s and product["contract_type"]=="perpetual_futures"
                       and product["notional_type"]=="vanilla" and not product["is_quanto"],"wrong product terms")
                products[s]=product
                for symbol in (s,"MARK:"+s):
                    market[symbol]=candles(original(candle_url(v,symbol,"1m",slot-60,slot+659)),slot-60,slot+659,60,
                                           mark=symbol.startswith("MARK:"))
            report["execution_coverage"][v]=execution_coverage(slot,market,sides)
            arms=r["standalone"][v]
            ensure(set(arms)=={"candidate","all_long","reversed"},"incomplete controls")
            verified=report["standalone_on_observed_inputs"][v]={}
            for name,arm in arms.items():
                verified[name]=dict(recorded_status=arm["status"],modeled_net=None)
                check_trade_admission(slot,market,sides,arm["status"])
                if arm["status"] not in ("modeled","unresolved_exit"):
                    ensure(arm["status"] in ("inactive_planning_minute","planning_veto","planning_reserve_veto",
                                              "missing_entry_volume","opening_reserve_veto") and "net" not in arm,"unrecognized or priced veto")
                    continue
                ensure(set(arm["legs"])==set(sides),"incomplete basket")
                totals={k:D(0) for k in ("gross","fee","drag","net")};unresolved=False
                for s,registered in sides.items():
                    side=1 if name=="all_long" else -registered if name=="reversed" else registered
                    rebuilt=leg(slot,market[s],market["MARK:"+s],products[s],side)
                    actual=arm["legs"][s]
                    ensure(set(actual)==set(rebuilt) and all(same(actual[k],x) for k,x in rebuilt.items()),"leg outcome differs")
                    if rebuilt["status"]=="modeled":
                        for k in totals:totals[k]+=rebuilt[k]
                        report["verified_priced_legs"]+=1
                    else:unresolved=True
                ensure((arm["status"]=="unresolved_exit")==unresolved,"basket missingness differs")
                if unresolved:
                    ensure("net" not in arm,"unresolved basket has P&L")
                else:
                    totals["stress"]=totals["gross"]-D("1.5")*(totals["fee"]+totals["drag"])
                    ensure(all(same(arm[k],x) for k,x in totals.items()),"basket costs or sums differ")
                    verified[name].update(modeled_net=str(totals["net"]),gross=str(totals["gross"]),
                                          fee=str(totals["fee"]),drag=str(totals["drag"]),stress=str(totals["stress"]))
    ensure(set(receipts)==checked,"unexpected receipt or unused source")
    if missing:
        report["status"]="incomplete_signal_inputs"
    report["verified_raw_receipts"]=len(checked)
    report["admission_scope"]="planning activity, entry volume, settlement paths and costs checked independently; reserve and planner veto labels remain recorded model decisions"
    report["dated_product_responses"]=sum(receipts[url].get("storage")=="slot_product_http" for url in checked)
    report["product_context"]="after-close HTTP times establish receipt only; older cache inspections and later product terms cannot establish at-entry terms"
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("slot",type=int,nargs="?",choices=SLOTS)
    arg=parser.parse_args()
    for t in (SLOTS if arg.slot is None else (arg.slot,)):
        try:print(json.dumps(verify(t,time.time()),sort_keys=True))
        except FileNotFoundError as missing:print(json.dumps(dict(slot=t,status="original_source_missing",reason=str(missing))))
