from bisect import bisect_right
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip,json

root=Path(__file__).resolve().parent
plain=lambda p:json.loads((root/p).read_bytes())
zjson=lambda p:json.loads(gzip.decompress((root/p).read_bytes()))
hashfile=lambda p:sha256((root/p).read_bytes()).hexdigest()
d=lambda x:Decimal(str(x))
utc=lambda t:datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
archive=plain("extension-receipt.json")
assert set(archive["books"])=={"11","12","13","14","15"}
assert archive["official_minutes_matching_trades"]>5000
result=zjson("extended-first.json.gz")
again=zjson("extended-repeat.json.gz")
assert result==again
assert len(result["results"])==1
test=result["results"][0]
assert test["required"] is None and test["closed"],test["required"]
assert test["latency_ms"]==100 and test["day_phase_ms"]==57_600_000
input=zjson("input4595-compact.json.gz")
assert input["provenance"]["continuous_extension"]==archive
assert hashfile("input4595-compact.json.gz")==result["input_sha256"]
previous=plain("receipts/fmz-native-round67-4595-eth-quarter-entry.json")
books=test["events"]
orders={x[2]:x for x in books if x[0]=="order"}
fills=[x for x in books if x[0]=="fill"]
stop_order=next(order for order in orders.values() if order[4])
first_held=next(state for state in test["regimes"] if state[3] and state[5]==1)
trade_times=[trade[0] for trade in input["trades"]]
signed_last=input["trades"][bisect_right(trade_times,stop_order[8][0]-100)-1]
stop_trigger=first_held[4]-2*first_held[6]
assert signed_last[3]/100<stop_trigger
assert any(event[0]=="strategy_log" and any(isinstance(part,str) and "\u591a\u4ed3\u6b62\u635f" in part for part in event[2]) for event in books)
keys={(x[8][0],x[8][1],x[6],x[3]) for x in fills if x[7]=="taker"}
needed_trade={x[8][1] for x in fills if x[7]=="maker"}
market_quotes={}
by_time=defaultdict(list)
for key in keys: by_time[key[0]].append(key)
for t,bid,ask in input["books"]:
    for k in by_time.get(t,()):
        qty=(ask if k[3]==1 else bid)[k[1]][1]
        price=(ask if k[3]==1 else bid)[k[1]][0]
        if price==k[2]:
            market_quotes[k]=qty
market_trades={row[1]:row for row in input["trades"] if row[1] in needed_trade}
assert len(keys)==len(market_quotes) and needed_trade==set(market_trades)
fees,settlements={},{}
maximum=Decimal(0)
def audit(events):
    qty0=cost=gross=fee=d(0)
    entries=exits=d(0)
    sign=1
    opening=None
    closed=None
    for x in events:
        _,now,oid,side,reduce,qty,price,style,witness,cost_fee,realized,cohort=x
        qty=d(qty)
        side=d(side)
        val=qty*d(1000)/d(price)
        o=orders[oid]
        assert o[1]<=now and side*(d(price)-d(o[5]))<=0
        assert price>0 and qty>0 and (side,reduce)==(o[3],o[4])
        if style=="maker":
            assert witness==market_trades[witness[1]] and witness[0]>o[1] and witness[2]==int(side==-1)
            assert side*(d(witness[3])-d(o[5]))<0 and qty<=witness[4]
        else:
            assert witness[0]<=now and qty<=market_quotes[(witness[0],witness[1],price,int(side))]-witness[2]
        rate=d(".0005") if style=="taker" else d(".0002")
        fee+=val*rate
        assert abs(val*rate-d(cost_fee))<d("1e-12")
        if not reduce:
            if not qty0:sign=side
            assert side==sign
            qty0+=qty
            cost+=val
            entries+=qty
            opening=opening or now
        else:
            assert side==-sign and qty<=qty0
            allocation=cost*qty/qty0
            qty0-=qty
            cost-=allocation
            exits+=qty
            one=sign*(allocation-val)
            gross+=one
            assert abs(one-d(realized))<d("1e-12")
            if qty0==0:closed=now
    return {"qty":qty0,"gross":gross,"fee":fee,"open":opening,"close":closed,"entries":entries,"exits":exits}
by_cohort=defaultdict(list)
for x in fills:by_cohort[x[-1]].append(x)
audited={cid:audit(events) for cid,events in by_cohort.items()}
closed=[]
for cohort in test["closed"]:
    cid=cohort["id"]
    verification=audited[cid]
    assert verification["qty"]==0 and verification["entries"]==verification["exits"]
    assert abs(verification["gross"]-d(cohort["gross"]))<d("1e-12")
    assert abs(verification["fee"]-d(cohort["fees"]))<d("1e-12")
    assert (verification["open"],verification["close"])==(cohort["opened"],cohort["closed"])
    closed.append(verification)
closed.sort(key=lambda x:x["close"])
pnl=sum(x["gross"] for x in closed)
comm=sum(x["fee"] for x in closed)
net=pnl-comm
def drawdown(items):
    value=peak=d(".1")
    dd=pct=d(0)
    for v in items:
        value+=v
        peak=max(peak,value)
        dd=max(dd,peak-value)
        pct=max(pct,(peak-value)/peak)
    return dd,pct
gdd,_=drawdown([x["gross"] for x in closed])
ndd,pct=drawdown([x["gross"]-x["fee"] for x in closed])
cover=[[4595,"Tested - authored ETH inverse quarter on continuous official archive",
        "Unchanged published thermostat and all authored overrides replay on the same inverse quarterly contract type using a later ETH-USD expiry. The 2026 alternative has one verified position open and completely closed by the original stop logic. The author's 2021 reproducible window is still incomplete."]]
row={"id":4595,"group":"Authored thermostat quarterly ETH / primary",
     "period":"2026-09-10 to 2026-09-15 UTC",
     "market":"OKX ETH-USD-260925 inverse quarterly futures",
     "quote_currency":"ETH","exit":"Original stop closes all eight contracts",
     "interval":"CMI D1, shock H1, trend D1, original 2 s poll and 100 ms modeled API calls",
     "trades":len(closed),"unsettled":len(test["terminal"]["position"]),
     "gross_wins":sum(x["gross"]>0 for x in closed),"fee_wins":sum(x["gross"]>x["fee"] for x in closed),"net_wins":sum(x["gross"]>x["fee"] for x in closed),
     "gross":float(pnl),"fees":float(comm),"after_fees":float(net),"net":float(net),"execution":0,"funding":0,
     "gross_dd":float(gdd),"fee_dd":float(ndd),"net_dd":float(ndd),"net_dd_pct":float(pct),
     "realized_gross":float(pnl),"realized_after_fees":float(net),"realized_net":float(net)}

detailed={"coverage":cover,"results":[row],"source":previous["source"],"original_2021_checkpoint":{"path":"fmz-native-round67-4595-eth-quarter-entry.json","sha256":hashfile("receipts/fmz-native-round67-4595-eth-quarter-entry.json")},
          "market_extension":archive,"book_staging":plain("compact-receipt.json"),"used_native_result_checksum":hashfile("extended-first.json.gz"),
          "same_native_repeat":result==again,"exact_authored_body_checksum":input["provenance"]["source"]["body_sha256"],
          "fee_rates":{"maker":.0002,"taker":.0005},
          "execution":{"read_latency_ms":100,"venue_latency_ms":100,"wallet_mode":"isolated replay assumption",
                       "initial_eth_assumed":.1,"maintenance_stress":"0.75% tier test and BBO adverse by 1%; positive margin stress",
                       "archive":"contiguous official minute, orderbook and signed trade captures. Decisions use only updates as of each modeled view timestamp.",
                       "daily_phase_utc":"16:00","periodic_funding":None,
                       "settlement_rule_url":"https://www.okx.com/en-us/help/expiry-futures-daily-settlement-mechanism",
                       "settlement":"Inverse ETH cashflow uses fill cost basis. Daily venue settlement applies to cross-margin positions. The modeled account uses isolated margin and the expiry lies after replay cutoff."},
          "source_stop_witness":{"native_threshold":stop_trigger,"causal_trade":signed_last,"first_close_limit":stop_order[5]/100},"settled_cohorts":closed,"full_market_journal":test}
out_dir=root/"receipts"
detailed_path=out_dir/"fmz-native-round67-4595-eth-quarter-settled.json"
workbook_path=out_dir/"fmz-native-round67-4595-eth-quarter-workbook.json"
detailed_path.write_text(json.dumps(detailed,default=str,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
workbook_path.write_text(json.dumps({"coverage":cover,"results":[row],"source_report":{"path":detailed_path.name,
                                                   "sha256":sha256(detailed_path.read_bytes()).hexdigest()}},indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
print(row)
for path in (detailed_path,workbook_path):print(path.name,sha256(path.read_bytes()).hexdigest())
