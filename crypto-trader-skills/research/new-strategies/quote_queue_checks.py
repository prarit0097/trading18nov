"""Independent reconstruction of the queued choice, quote sides, costs and risk."""
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from aligned_pair_checks import COINS, options, provider_bounds, violations

BASE=Path(__file__).resolve().parent
DEVELOPMENT=1796276100


def examine(slot):
    src=BASE/("aligned_pair_evidence.json.gz" if slot==DEVELOPMENT else f"quote_queue_{slot}.json.gz")
    raw=src.read_bytes()
    data=json.loads(gzip.decompress(raw))
    saved=json.loads((BASE/f"quote_queue_{slot}_results.json").read_bytes())
    assert sha256(raw).hexdigest()==saved["source_sha256"]
    assert sha256((BASE/"quote_queue_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==saved["protocol_sha256"]
    assert saved["account_pnl"] is None and saved["orders"]==0
    run=data["run"]
    probes=run["probes"] if "probes" in run else {k:v["before"] for k,v in run["phases"].items()}
    source=data["books_and_controls"]
    books={s:[r for r in source if r.get("symbol")==s and r["kind"]=="book"] for s in COINS}
    controls=[r for r in source if r["kind"]=="control"]
    products=data["products"]
    quantities={s:3*D(str(products[s]["contract_value"])) for s in COINS}

    def inspect(t,name,cached):
        probe=probes[name]
        try:
            low,high=provider_bounds(probe,run["start"],t,True)
        except (KeyError,ValueError,AssertionError):
            assert cached==dict(usable=False,reasons=["clock_unverified"])
            return False, {}
        before=[r for r in controls if r["received_ms"]<=t*1000-low]
        stream=(sum(r["event"]=="connection_open" for r in before)==1 and
                any(r["event"]=="subscribed" and r["received_ms"]+1<t*1000-high and
                    any(ch["name"]=="ob_l1" and set(ch["symbols"])==set(COINS) for ch in r["channels"]) for r in before))
        stream=stream and not any(r["event"] in ("connection_end","subscription_error","book_stale","book_gap") or
                                  r["event"]=="invalid_market_message" and r.get("channel")=="ob_l1" for r in before)
        ok=True
        choices={}
        for s in COINS:
            rows=options(books[s],t,low,high)
            chosen=cached["symbols"][s]
            assert [r["observation_seq"] for r in rows]==chosen["sequences"]
            why=violations(rows,t,(low,high))
            prefix=[r for r in books[s] if r["received_ms"]<=t*1000-low]
            if any(b["exchange_us"]<a["exchange_us"] or b["publish_us"]<a["publish_us"] for a,b in zip(prefix,prefix[1:])):
                why.add("book_sequence_regressed")
            if not stream:
                why.add("subscription_or_stream_interruption")
            assert set(chosen["reasons"])==why
            if why:
                ok=False
            choices[s]=rows
        assert cached["usable"]==ok
        return ok,choices

    def compare_money(arm,sd,opens,exits):
        prices={s:sorted({D(r["ask" if sd[s]==1 else "bid"]) for r in opens[s]}) for s in COINS}
        permitted=True
        for mix in product(*(prices[s] for s in COINS)):
            margin=risk=D(0)
            for s,price in zip(COINS,mix):
                q=quantities[s]
                tick=D(str(products[s]["tick_size"]))
                direction=sd[s]
                round_stop=ROUND_FLOOR if direction==1 else ROUND_CEILING
                round_take=ROUND_CEILING if direction==1 else ROUND_FLOOR
                stop=(price*(1-direction*D(".01"))/tick).to_integral_value(rounding=round_stop)*tick
                take=(price*(1+direction*D(".02"))/tick).to_integral_value(rounding=round_take)*tick
                notional=(price+max(stop,take))*q
                fee=notional*max(D(".001"),D(str(products[s]["taker_commission_rate"]))*D("1.18")+D(".0001"))
                leg=abs(stop-price)*q+fee+notional*D(".0003")+D(".5")
                permitted &= leg<=10
                margin+=price*q/5+fee
                risk+=leg
            permitted &= margin<=D("136.80")*D(".8") and risk<=30
        if not permitted:
            assert arm=={"status":"risk_veto"}
            return
        assert arm["status"]=="priced_public_endpoint"
        for name,bps in (("net",D(".00089")),("stress_net",D(".001335"))):
            lo=hi=D(0)
            for s in COINS:
                d=sd[s]
                closes={D(r["bid" if d==1 else "ask"]) for r in exits[s]}
                values=[quantities[s]*(d*(exit_-entry)-bps*(exit_+entry)) for exit_ in closes for entry in prices[s]]
                lo+=min(values)
                hi+=max(values)
            assert [lo,hi]==list(map(D,arm[name]))

    inspect(slot+30,"entry",saved["fixed_entry"])
    inspect(slot+630,"exit",saved["fixed_exit"])
    grid=saved["search"]
    assert [g["t"] for g in grid]==list(range(slot+30,slot+30+len(grid))) and 1<=len(grid)<=11
    chosen=None
    for g in grid:
        assert chosen is None
        ok,at=inspect(g["t"],"entry",g["quote"])
        if ok:
            chosen=g["t"]
    assert saved["decision"]==chosen
    if chosen is None:
        assert len(grid)==11 and all(saved[k] is None for k in ("directions","attempt","exit","outcomes"))
        print(slot,"verified full search, no four-way clock")
        return
    pre_ok,prior=inspect(chosen-2,"entry",saved["prior"])
    expected={}
    for s in COINS:
        depths=[D(r["bid_contracts"])-D(r["ask_contracts"]) for r in at[s]+prior.get(s,[])]
        if pre_ok and (all(v>0 for v in depths) or all(v<0 for v in depths)):
            expected[s]=1 if depths[0]>0 else -1
    signal=expected if len(expected)==4 else None
    assert signal==saved["directions"]
    entry_ok,opens=inspect(chosen+1,"entry",saved["attempt"])
    exit_ok,exits=inspect(chosen+601,"exit",saved["exit"])
    out=saved["outcomes"]
    if entry_ok and exit_ok:
        for sides in product((-1,1),repeat=4):
            key="".join("L" if d==1 else "S" for d in sides)
            compare_money(out["all_16_retrospective"][key],dict(zip(COINS,sides)),opens,exits)
        assert out["always_long"]==out["all_16_retrospective"]["LLLL"]
        if signal:
            key="".join("L" if signal[s]==1 else "S" for s in COINS)
            assert out["candidate"]==out["all_16_retrospective"][key]
            assert out["reverse"]==out["all_16_retrospective"][key.translate(str.maketrans("LS","SL"))]
    else:
        assert all(out[k] is None for k in ("always_long","candidate","reverse","best_hindsight_bound","all_16_retrospective"))
    print(slot,"first simultaneous",chosen-slot,"direction",signal,"attempt",entry_ok,"exit",exit_ok)


if __name__=="__main__":
    for arg in sys.argv[1:]:
        examine(int(arg))
