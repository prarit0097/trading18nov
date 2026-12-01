"""Export the two independently verified source-native Deribit closures to workbook rows."""
import json
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from sys import argv

ROOT=Path(__file__).resolve().parent
p=ROOT/"fmz-native-round79-245-deribit-control-evidence.json"
j=json.loads(p.read_text(encoding="utf8"))
assert "native_primary" in j["independent_passes"], "Wait for complete independent native verifier"
controls=j["independent_passes"]["native_primary"]
rows=[]
for day in controls["sessions"]:
    replay=day["replays"][0]
    assert D(replay["threshold"])==D("0.002") and replay["latency_microseconds"]==100000 and D(replay["future_taker_fee_rate"])==D("0.0005")
    if day["date"]=="2021-04-01":
        assert replay["case_closed"] is False and replay["residual_perpetual_usd"]==-10
        continue
    assert replay["case_closed"] and replay["residual_perpetual_usd"]==0 and D(replay["residual_option_size"])==0
    assert replay["source_hedge_fills"]==2 and len(replay["fills"])==4
    assert all(not a["explicitExternalExit"] for a in replay["fills"])
    assert replay["independent_verification"]["direct_quote_funding_and_drawdown_checks"]=="passed"
    op,first,close,last=replay["fills"]
    assert op["slot"]==close["slot"]=="option" and first["slot"]==last["slot"]=="future"
    assert (first["order"],last["order"])==("sell","buy") and first["amount"]==last["amount"]
    assert D(replay["total_exchange_fee_btc"])==D(replay["option_fee_btc"])+D(replay["perp_fee_btc"]) or abs(D(replay["total_exchange_fee_btc"])-D(replay["option_fee_btc"])-D(replay["perp_fee_btc"]))<D("1e-14")
    gross=D(replay["gross_combined_bbo_pnl_btc"])
    fee=D(replay["total_exchange_fee_btc"])
    fund=D(replay["signed_perp_funding_credit_btc"])
    capital=D(replay["capital_btc"])
    net=gross-fee+fund
    assert abs(net-D(replay["net_pnl_btc"]))<D("1e-14")
    assert net<0
    start=datetime.fromtimestamp(op["time"]/1_000_000,timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    stop=datetime.fromtimestamp(last["time"]/1_000_000,timezone.utc).strftime("%H:%M:%S.%f")[:-3]
    rows.append({
        "id":245,
        "group":"Unchanged FMZ Deribit dynamic hedge · original leg and native closure · primary",
        "period":f"{start} to {stop} UTC",
        "market":"Deribit BTC-25JUN21-12000-C option plus BTC-PERPETUAL",
        "quote_currency":"BTC",
        "exit":"Operator-issued source sellOption at fixed 07:29:30 UTC. Original threshold hedge then bought back full BTC perpetual short without an external order.",
        "interval":"10-second original polling loop, 0.002 BTC configured trigger, 100 ms modeled arrivals. 0.1 BTC staged wallet. Drawdown is measured using the one realized episode endpoint and starting BTC wallet; the source report also gives intrahold marked drawdown separately.",
        "trades":1,"unsettled":0,"gross_wins":int(gross>0),"fee_wins":int(gross-fee>0),"net_wins":int(net>0),
        "gross":float(gross),"fees":float(fee),"after_fees":float(gross-fee),"net":float(net),
        "execution":0,"funding":float(fund),"gross_dd":float(max(D(0),-gross)),
        "fee_dd":float(max(D(0),-(gross-fee))),"net_dd":float(max(D(0),-net)),
        "net_dd_pct":float(max(D(0),-net)/capital),
        "realized_gross":float(gross),"realized_after_fees":float(gross-fee),"realized_net":float(net),
    })
assert len(rows)==2
coverage=[[245,"Tested · two source-native Deribit historical hedge closures","Unchanged FMZ code ran on three fixed first-of-month production quote archives. May and June 2021 source-interactive option sale and automatic delta hedge fully closed. Both lost after modeled fees and observed signed funding. April retained a $10 short. Original Testnet account execution and other diagnostics remain pending and unscored."]]
out={
   "coverage":coverage,"results":rows,
   "source_report":{"path":p.name,"sha256":sha256(p.read_bytes()).hexdigest()},
   "scope":"Only the two fully closed 0.002 BTC / 100 ms primary production replay cases contribute workbook statistics. No original Testnet trade is claimed.",
}
f=ROOT/"fmz-native-round79-245-deribit-native-close-workbook.json"
content=json.dumps(out,indent=2,ensure_ascii=False)+"\n"
if "--verify" in argv:
    assert f.read_text(encoding="utf8")==content
else:
    f.write_text(content,encoding="utf8",newline="\n")
print(f.name,sha256(f.read_bytes()).hexdigest())
for r in rows:print(r["period"],r["gross"],r["fees"],r["funding"],r["net"],r["net_dd_pct"])
