"""Offline regression cases, using temporary data and existing dated #802 evidence."""
import gzip
import json
import shutil
import tempfile
from pathlib import Path

import openlot_802_future_checks as c


def test(root):
    cache=root/"urls";cache.mkdir();t=c.SLOTS[0]
    shutil.copyfile(c.ROOT/"openlot_802_protocol.md",root/"openlot_802_protocol.md")
    assert c.verify(t,t,root,cache)["status"]=="scheduled"
    assert c.verify(t,t+660,root,cache)["status"]=="not_captured"
    start=t//86400*86400-172800;end=t-300;receipts=[]
    rows=[dict(time=u,open=1,high=1,low=1,close=1,volume=3) for u in range(start,end,300)]
    def save(symbol,bars):
        url=c.candle_url("production",symbol,"5m",start,end-1)
        raw=json.dumps({"success":True,"result":bars}).encode()
        (cache/(c.digest(url.encode())+".gz")).write_bytes(gzip.compress(raw,mtime=0))
        return dict(url=url,received=t+670,count=len(bars),hash=c.digest(raw))
    for s in c.SYMBOLS:receipts.append(save(s,rows))
    report=dict(slot=t,protocol=c.PIN,status="no_signal",receipts=receipts,actual_orders=0,account_pnl=None)
    out=root/f"openlot_802_future_{t}.json";out.write_text(json.dumps(report))
    assert c.verify(t,t+700,root,cache)["status"]=="verified_no_cross_or_roster"
    receipts[0]=save(c.SYMBOLS[0],rows[:-1]);out.write_text(json.dumps(report))
    q=c.verify(t,t+700,root,cache)
    assert q["status"]=="incomplete_signal_inputs" and q["signal_input_missing"][c.SYMBOLS[0]]["count"]==1
    receipts[0]["hash"]="0"*64;out.write_text(json.dumps(report))
    try:c.verify(t,t+700,root,cache)
    except ValueError as error:assert "SHA differs" in str(error)
    else:raise AssertionError("accepted a bad response hash")
    o=c.D("100");price={t+i:(o,o,o,o,c.D(3)) for i in range(0,601,60)}
    mark=price.copy();mark[t]=(o,c.D(103),c.D(98),o,c.D(0))
    prod={"tick_size":"0.1","contract_value":"0.01"}
    a=c.leg(t,price,mark,prod,1)
    assert a["reason"]=="stop" and a["ambiguous_stop_first"] and a["exit_evidence_clock"]==t+60
    assert a["net"]==-(c.D(6)*(c.FEE+c.DRAG))
    del price[t+60]
    assert c.leg(t,price,mark,prod,1)==dict(status="missing_next_active_minute",clock=t+60,trigger="stop")


def archive():
    data=json.loads(gzip.decompress((c.ROOT/"openlot_802_market.json.gz").read_bytes()))
    ref=json.loads(gzip.decompress((c.ROOT/"openlot_802_results.json.gz").read_bytes()))
    sources={s:{u:(c.D(0),c.D(0),c.D(0),c.D(str(p)),c.D(str(v))) for u,p,v in values}
             for s,values in data["signal_5m"].items()}
    checked=legs=0
    for block in ref["blocks"].values():
        offers={q["t"]:q["sides"] for q in block["offers"]}
        for offer in block["offers"]:
            assert c.selection(sources,block["start"]-172800,offer["t"]-300)==offer["sides"]
            checked+=1
        for venue,arms in block["venues"].items():
            market={s:{u:tuple(c.D(str(v)) if v is not None else None for v in data) for u,*data in rows}
                    for s,rows in data["execution_1m"][venue].items()}
            for arm,results in arms.items():
                for e in results["events"]:
                    t=e["t"]
                    for kind in ("account","standalone"):
                        settled=e[kind]
                        if settled["status"]!="modeled":continue
                        total=c.D(0)
                        for s,row in settled["legs"].items():
                            side=1 if arm=="all_long" else offers[t][s]*(1 if arm=="candidate" else -1)
                            built=c.leg(t,market[s],market["MARK:"+s],data["products"][venue][s],side)
                            assert all(c.same(row[k],v) for k,v in built.items())
                            total+=built["net"];legs+=1
                        assert c.same(settled["net"],total)
    assert (checked,legs)==(146,956)
    return checked,legs


if __name__=="__main__":
    alt=Path("F:/Trade-research-scratch")
    with tempfile.TemporaryDirectory(dir=alt if alt.is_dir() else None) as d:test(Path(d))
    print("No network. Scheduled, absent, fully observed flat, missing bar, hash, ambiguous bracket, costs,",
          "and missing exit fixtures pass. Original RSI rosters and costed leg occurrences matched:",archive())
