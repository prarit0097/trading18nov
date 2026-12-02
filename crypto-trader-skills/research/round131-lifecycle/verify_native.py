from bisect import bisect_right
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

from bs4 import BeautifulSoup

root=Path(__file__).resolve().parent
def ms(iso):
    return round(datetime.fromisoformat(iso.replace("Z","+00:00")).timestamp()*1000)
def ticks(iso):
    whole,frac=iso.removesuffix("Z").split(".")
    return ms(whole+"+00:00")*10_000+int(frac.ljust(7,"0"))
def clock(value):
    return datetime.fromtimestamp(value/1000,timezone.utc).isoformat(timespec="milliseconds")

receipt=json.loads(root.joinpath("4629-native-receipts.json").read_bytes())
run=Path(sys.argv[1]).read_bytes()
assert sha256(run).hexdigest()=="978383a9b16434d73b9e105eb7d9157f5565d51f2ba21fcdff607e8680f33ab6"
trace=json.loads(run)
author_raw=root.joinpath("4629-author-20211016.html").read_bytes()
author_sha=sha256(author_raw).hexdigest()
assert author_sha=="d46c7de93c57d7fc506f96ca817f69559363fefc0fc1d7ea6e78fd76d1e1ecff"
author=BeautifulSoup(author_raw,"html.parser")
author_code="\n".join(line.rstrip() for line in author.select_one("pre").get_text().splitlines()).strip()+"\n"
author_code_sha=sha256(author_code.encode()).hexdigest()
assert len(author_code.splitlines())==584 and author_code_sha=="a9dec930fa8c870d83c910634c0114186268f304cea063b4d7ce633cc2d6c87f"
assert not author.select('a[href*="/robot/"]')
cuts={i:{side:ms(leg["arrive_on_relay_utc"]) for side,leg in zip(("SELL","BUY"),r["closed"][0]["fills"],strict=True)}
      for i,r in ((r["delay_ms"],r) for r in trace["runs"])}
ordered=sorted(set(value for per_delay in cuts.values() for value in per_delay.values()))
snapshots=[]; depths=[]; bbo=[]; trades=[]
for file in receipt:
    wire=root.joinpath(file["name"]).read_bytes()
    assert sha256(wire).hexdigest()==file["wire_sha256"]
    raw=gzip.decompress(wire)
    assert sha256(raw).hexdigest()==file["raw_sha256"]
    for line in raw.splitlines():
        if not line: continue
        stamp, payload=line.split(b" ",1)
        packet=json.loads(payload)
        kind=packet["stream"].split("@")[1]
        data=packet["data"]
        assert data.get("s","ETHUSDT")=="ETHUSDT"
        seq=ticks(stamp.decode()),data
        {"depthSnapshot":snapshots,"depth":depths,"bookTicker":bbo,"trade":trades}[kind].append(seq)
assert len(snapshots)==1 and len(depths)==60294
snapshot=snapshots[0][1]
start=next(i for i,(_,d) in enumerate(depths) if d["u"]>=snapshot["lastUpdateId"])
assert depths[start][1]["U"]<=snapshot["lastUpdateId"]<=depths[start][1]["u"]
assert all(cur[1]["pu"]==prev[1]["u"] and cur[0]>prev[0] and cur[1]["T"]>=prev[1]["T"] for prev,cur in zip(depths[start:],depths[start+1:]))
assert all(cur[0]>=prev[0] and cur[1]["T"]>=prev[1]["T"] for prev,cur in zip(bbo,bbo[1:]))
def on_book(raw_bids,raw_asks):
    return {D(p):D(v) for p,v in raw_bids}, {D(p):D(v) for p,v in raw_asks}
def top(b):
    bid,ask=b
    p1,p2=max(bid),min(ask)
    return {"bid":[str(p1),str(bid[p1])],"ask":[str(p2),str(ask[p2])]}
def change(book, delta):
    for side,k in zip(book,("b","a"),strict=True):
        for p, q in delta[k]:
            price,amount=D(p),D(q)
            if amount:side[price]=amount
            else:side.pop(price,None)
views={}
for source,which in (("venue_transaction",lambda x:x[1]["T"]*10_000),("collector_receipt",lambda x:x[0])):
    out={}
    market=on_book(snapshot["bids"],snapshot["asks"])
    first=0
    bbo_clock=[which(event) for event in bbo]
    for time in ordered:
        edge=time*10_000
        while first<len(depths)-start and which(depths[start+first])<=edge:
            change(market,depths[start+first][1])
            first+=1
        li=depths[start+first-1]
        assert first>0 and which(li)<=edge<which(depths[start+first])
        idx=bisect_right(bbo_clock,edge)-1
        q=bbo[idx][1]
        recent=[t[1] for t in trades if abs(which(t)-edge)<=20*10000]
        out[time]={"depth":top(market),"depth_u":li[1]["u"],"depth_updates_from_snapshot":first,
                   "depth_venue_time":clock(li[1]["T"]),"depth_received_100ns":li[0],
                   "bbo":{"bid":[q["b"],q["B"]],"ask":[q["a"],q["A"]],"u":q["u"],"time":clock(q["T"]),"received_100ns":bbo[idx][0]},
                   "nearby_market_print_ids":[t["t"] for t in recent]}
    views[source]=out
models=[]
fee_rate=D("0.0004")
for r in trace["runs"]:
    delay=r["delay_ms"]
    result={"arrival_delay_ms":delay}
    for source,market in views.items():
        matches=[]
        for side,leg in zip(("SELL","BUY"),r["closed"][0]["fills"],strict=True):
            observation=market[cuts[delay][side]]
            size=D(leg["quantity"])
            limit=D(leg["limit"])
            quote_side={"SELL":"bid","BUY":"ask"}[side]
            def match(view):
                p,qty=map(D,observation[view][quote_side])
                crossed=p>=limit if side=="SELL" else p<=limit
                return {"price":str(p),"qty":str(qty),"crossed":crossed,"displayed_full_size":crossed and qty>=size}
            matches.append({"side":side,"arrival_utc":clock(cuts[delay][side]),"source_limit":str(limit),
                            "requested_qty":str(size),"raw_depth_match":match("depth"),
                            "raw_bbo_match":match("bbo"),"observation":observation})
        result[source]=matches
    result["separate_fee_reconciliation"]={}
    for source,matches in result.copy().items():
        if source not in views:continue
        def modeled_balances(view):
            if not all(m[view]["displayed_full_size"] for m in matches):return None
            qty=D(matches[0]["requested_qty"])
            assert qty==D(matches[1]["requested_qty"])
            prices=[D(m[view]["price"]) for m in matches]
            gross=qty*(prices[0]-prices[1])
            fee=qty*sum(prices)*fee_rate
            return {"gross_usdt":str(gross),"fees_usdt":str(fee),"net_usdt":str(gross-fee),"quantity_after_two_full_fills":"0"}
        result["separate_fee_reconciliation"][source]={view:modeled_balances(view) for view in ("raw_depth_match","raw_bbo_match")}
    models.append(result)
result={"strategy_id":4629,"results":[],
        "coverage":[[4629,"Pending · native ETH depth and IOC capacity verified",
                     "A dated October 2021 capture matches the pinned publisher source. A native starting book and uninterrupted absolute depth updates independently cover the first modeled ETH IOC short and return-to-flat decision. Signed request creation, original portfolio state and attributed fills remain unresolved."]],
        "publisher_archive":{"url":"https://web.archive.org/web/20211016084452id_/https://www.fmz.com/strategy/322094",
                             "raw_sha256":author_sha,"bytes":len(author_raw),"normalized_code_sha256":author_code_sha,
                             "executable_lines":584,"robot_link_found":False},
        "source_trace_sha256":sha256(run).hexdigest(),"raw_sources":receipt,
        "initial_snapshot":{"last_update_id":snapshot["lastUpdateId"],"venue_time":clock(snapshot["T"]),
                            "receiver_100ns":snapshots[0][0],"joined_update_id":depths[start][1]["u"]},
        "native_depth_messages":len(depths),"first_linked_index":start,
        "last_native_depth_id":depths[-1][1]["u"],"native_bbo_events":len(bbo),"native_market_prints":len(trades),
        "modeled_arrivals":models,
        "qualification_boundary":"A modeled IOC can only take public displayed resting liquidity if it reached the venue at the specified time with valid signing and contemporaneous account eligibility. The public feed contains no strategy order IDs and cannot assign anonymous prints to this strategy. Other portfolio legs are inert in the linked trace."}
raw=(json.dumps(result,indent=2,ensure_ascii=False)+"\n").encode()
root.joinpath("round131-4629-native-ioc-evidence.json").write_bytes(raw)
print("report sha256",sha256(raw).hexdigest())
for model in models:
    print("delay",model["arrival_delay_ms"])
    for source in views:
        print(source,[(i["side"],i["raw_depth_match"],i["raw_bbo_match"]) for i in model[source]])

