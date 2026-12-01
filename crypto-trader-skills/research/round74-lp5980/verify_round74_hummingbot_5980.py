from collections import Counter
from datetime import datetime, UTC
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path
from statistics import median
import hashlib
import json

REPORT="nonpine-round74-hummingbot-lp-rebalancer-5980.json"
WORKBOOK="nonpine-round74-hummingbot-lp-rebalancer-5980-workbook.json"
Q=2**128
MOD=2**256
WETH=10**18
USDC=10**6
TIP=10**6

def load(f):
    return json.loads(Path(f).read_bytes())

def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()

def mark(o):
    return F(int(o["sqrt_price_x96"])**2*10**12,2**192)

def value(raw,p):
    a,b=raw
    return F(a,WETH)*p+F(b,USDC)

def exact(raw):
    return F(D(raw))

def eq(expected,reported):
    assert abs(expected-exact(reported))<F(1,10**21),(float(expected),reported)

def inside(s,j,bounds):
    lo,hi=bounds
    g=s["global"][j]
    left=s["lower"][2+j]
    right=s["upper"][2+j]
    below=left if lo<=s["tick"] else g-left
    above=right if s["tick"]<hi else g-right
    return (g-above-below)%MOD

def derive_fee(pos,st,j):
    first,last=st
    movement=(inside(last,j,pos["ticks"])-inside(first,j,pos["ticks"]))%MOD
    assert movement<=(last["global"][j]-first["global"][j])%MOD
    return (movement*pos["l"])>>128

def peak_dd(seed,changes):
    at=peak=seed
    max_loss=max_frac=F(0)
    for inc in changes:
        at+=inc
        peak=max(at,peak)
        max_loss=max(max_loss,peak-at)
        max_frac=max(max_frac,1-at/peak)
    return max_loss,max_frac

def check_one():
    truth=load(REPORT)
    wb=load(WORKBOOK)
    assert wb["source_report"]=={"path":REPORT,"sha256":digest(REPORT)}
    for f,h in truth["evidence_sha256"].items():assert digest(f)==h,(f,h)
    for f,z in truth["source"]["source_pins"].items():
        if Path(f).is_file():assert digest(f)==z["sha256"],f
    path=load("lp-native-threshold-preflight5980.json")
    minute=load("uni-base-weth-usdc-minute-checkpoint.json")
    assert len(minute)==4321
    assert datetime.fromtimestamp(minute[0]["poll_utc"],UTC).isoformat()==truth["scope"]["start_utc"]
    assert datetime.fromtimestamp(minute[-1]["poll_utc"],UTC).isoformat()==truth["scope"]["end_utc_exclusive"]
    for i,o in enumerate(minute):
        assert o["height"]==minute[0]["height"]+300*i
        assert o["poll_utc"]==minute[0]["poll_utc"]+60*i
        assert o["last_known_utc"]==o["poll_utc"]-1
    by={o["height"]:o for o in minute}
    check=load("independent-grid5980.json")
    assert [[s["height"],s["sqrt_price_x96"],s["tick"]] for s in minute[::30]]==check["observations"]
    assert len(check["observations"])==145
    contiguous=load("tick-continuity5980.json")
    state=load("historical-fee-pairs5980.json")
    credit=load("fee-growth-result5980.json")
    op=load("operator-fee-evidence5980.json")
    portfolio=load("scored-model5980.json")
    sample=portfolio["cost_witnesses"]
    assert Counter(x["action"] for x in sample)=={"open":9,"close":4}
    assert len({x["tx"] for x in sample})==13
    assert all(x["checked_two_archives"] and x["is_direct_manager_call"] for x in sample)
    intervals=path["positions"]
    assert len(intervals)==31 and len(path["open_attempts_not_submitted"])==18
    assert all(x["close_reason"]=="native executor limit" for x in intervals[:-1])
    assert intervals[-1]["close_reason"]=="terminal sample forced LP unwind"
    uses=sorted({x[y]["height"] for x in intervals for y in ("open","close")}|{r[0] for r in path["open_attempts_not_submitted"]})
    assert uses==sorted(map(int,op["observations"])) and len(op["providers"])==2 and not any(op["observations"].values())
    computed=[]
    last=minute[0]["height"]
    for i,p in enumerate(intervals,1):
        h,k=[p[z]["height"] for z in ("open","close")]
        assert last<=h<k
        last=k
        assert by[h]==p["open"] and by[k]==p["close"]
        pair=state[str(i)]
        assert len(set(pair["source_match"]))==2
        start,end=pair["state"]
        assert [start["height"],end["height"]]==[h,k]
        assert [start["sqrtPriceX96"],end["sqrtPriceX96"]]==[int(by[z]["sqrt_price_x96"]) for z in (h,k)]
        for j,key in enumerate(("lower","upper")):
            row=contiguous[2*(i-1)+j]
            assert row["position"]==i and row["tick"]==p["ticks"][j]
            assert [row["start_block"],row["end_block"]]==[h,k]
            amount=start[key][0]
            minimal=amount
            assert row["opening_gross"]==amount and start[key][-1]==end[key][-1]==1
            ordered=(h,2**64)
            for b,li,delta,tx in row["event_deltas"]:
                assert ordered<(b,li) and h<b<=k and len(tx)==66
                ordered=b,li
                amount+=delta
                minimal=min(minimal,amount)
            assert minimal==row["minimum_gross"] and minimal>0
            assert amount==end[key][0]==row["closing_gross"]
        computed.append([derive_fee(p,pair["state"],j) for j in (0,1)])
        assert computed[-1]==credit[i-1]["credit_atoms"]
    capital=path["original_wallet_raw"]
    seed_wei=truth["scope"]["starting_wallet_raw_weth_usdc_eth"][2]
    init=value(capital,mark(minute[0]))+F(seed_wei,WETH)*mark(minute[0])
    eq(init,truth["primary"]["idle_and_active_wallet_start_including_gas_reserve"])
    for name,z in portfolio["scenarios"].items():
        rows=z["cycles"]
        profile=median if "median" in name else max
        role={}
        for a in ("open","close"):
            r=[x for x in sample if x["action"]==a]
            role[a]=[int(profile([x[k] for x in r])) for k in ("receipt_gas_used","receipt_l1_wei")]
        samples=[r[0] for r in path["open_attempts_not_submitted"]]
        def gas(h,a):
            units,l1=role[a]
            return units*(int(by[h]["basefee_wei"])+TIP)+l1
        gross,nett=[],[]
        gas_paid=0
        spent=F(0)
        last=minute[0]["height"]-1
        wallet=capital[:]
        for i,(p,t) in enumerate(zip(intervals,rows)):
            h,k=p["open"]["height"],p["close"]["height"]
            retry=[r for r in samples if last<=r<h]
            assert len(retry)==t["retry_count_since_previous_close"]
            deposited=p["deposit_amounts_raw"]
            returned=p["exit_amounts_before_fees_raw"]
            earned=[0,0] if "no_pool_fee" in name else computed[i]
            assert all(a>=b for a,b in zip(wallet,deposited))
            wallet=[x-y+v+f for x,y,v,f in zip(wallet,deposited,returned,earned)]
            cost=[(h,gas(h,"open")),(k,gas(k,"close"))]+[(r,gas(r,"open")) for r in retry]
            gas_paid+=sum(x[1] for x in cost)
            quoted=sum(F(count,WETH)*mark(by[b]) for b,count in cost)
            principal=value(returned,mark(by[k]))-value(deposited,mark(by[h]))
            inc=principal+value(earned,mark(by[k]))
            eq(inc,t["gross_pnl_before_gas"])
            eq(inc-quoted,t["net_pnl"])
            gross.append(inc)
            nett.append(inc-quoted)
            spent+=quoted
            last=k
        eq(sum(gross),z["gross_before_gas"])
        eq(sum(nett),z["net_after_gas"])
        eq(spent,z["gas_at_event_marks"])
        assert z["wins_after_gas"]==sum(x>0 for x in nett)
        q=mark(minute[-1])
        end=value(wallet,q)+F(seed_wei-gas_paid,WETH)*q
        passive=value(capital,q)+F(seed_wei,WETH)*q
        assert wallet+[seed_wei-gas_paid]==z["ending_assets_raw_weth_usdc_eth"]
        eq(end,z["wallet_terminal_mark"])
        eq(end-passive,z["relative_to_passive_wallet_final_mark"])
        for x,y in zip(peak_dd(init,nett),z["closed_cycle_net_drawdown"]):eq(x,y)
        for x,y in zip(peak_dd(init,gross),z["closed_cycle_gross_drawdown"]):eq(x,y)
    r=wb["results"][0]; p=truth["primary"]
    assert r["id"]==5980 and r["trades"]==len(intervals) and r["net_wins"]==p["wins_after_gas"]
    assert abs(r["gross"]-r["fees"]-r["net"])<1e-12
    assert r["net_dd_pct"]==float(p["closed_cycle_net_drawdown"][1])
    assert r["net"]==float(p["net_after_gas"])
    print("Verified 4,321 causal minutes; 145 second-provider price marks; 62 reconciled active boundaries; 31 fee and funded withdrawal cycles; 18 charged attempts; 13 matching cost witnesses; three scenario ledgers and workbook checks.")

if __name__=="__main__":check_one()
