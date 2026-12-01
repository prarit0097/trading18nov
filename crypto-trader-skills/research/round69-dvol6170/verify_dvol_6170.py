from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import csv
import gzip
import io
import json
import requests

r=Path(__file__).resolve().parent
stem="nonpine-round69-deribit-dvol-hedge-6170"
canonical=(r/(stem+".json")).read_bytes()
x=json.loads(canonical,parse_float=Decimal)
wb=json.loads((r/(stem+"-workbook.json")).read_bytes())
assert wb["source_report"]["sha256"]==sha256(canonical).hexdigest() and wb["coverage"]==x["coverage"]
assert wb["coverage"][0][0]==6170 and wb["coverage"][0][1].startswith("Pending")
assert not wb["results"] and not x["results"]
e=x["modeled_test_fixed_before_new_market_path_downloads"]
settle=x["delivery"]
state=x["full_scope_public_trade_and_mark_coverage"]
q=Q("0.01")
v=Q("1.9")
fee_ix=Q("83374.32")
cutoff=e["entry_observation"]
n=int(cutoff["future_quote"]["local_timestamp"])
quotes=[z["quote"] for z in cutoff["option_bbo"]]+[cutoff["future_quote"]]
assert Q(e["straddle_absolute_vega_USDC"])==Q("1.8904699")
assert Q(e["absolute_initial_unit_sensitivity_residual_USDC_per_equal_vol_point"])==v-Q(e["straddle_absolute_vega_USDC"])
assert Q(e["BTC_USDC_fee_index_per_unit_at_cutoff"])==fee_ix

def fetch(url):
    response=requests.get(url,timeout=35)
    response.raise_for_status()
    return response.content

def jget(url):
    return json.loads(fetch(url),parse_float=Decimal)

def decompressed(b):
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as csvfile:
        return list(csv.DictReader(io.TextIOWrapper(csvfile,encoding="utf-8",newline="")))

def verify_market():
    subscriptions=[]
    with ThreadPoolExecutor(6) as pool:
        settle_future=pool.submit(jget,settle["DVOL_official_delivery_query"])
        settle_btc=pool.submit(jget,settle["BTC_USDC_official_delivery_query"])
        volatility_window=pool.submit(jget,settle["DVOL_1min_source"]["url"])
        for sym,ref in e["venue_quote_streams_captured_by_Tardis"].items():
            subscriptions.append((sym,ref,pool.submit(fetch,ref["url"])))
        ticker=[]
        for sym,doc in e["asof_derivative_ticker_inputs"].items():
            ticker.append((sym,doc,pool.submit(fetch,doc["url"])))
        market_prints=[]
        for sym,doc in state.items():
            ref=doc["trade_marks"]
            market_prints.append((sym,ref,pool.submit(jget,ref["url"])))
        expiry_future=next(i for i in settle_future.result()["result"]["data"] if i["date"]=="2026-10-28")
        expiry_btc=next(i for i in settle_btc.result()["result"]["data"] if i["date"]=="2026-10-30")
        assert Q(expiry_future["delivery_price"])==Q("37.297")
        assert Q(expiry_btc["delivery_price"])==Q("78119.02")
        observations=[z for z in volatility_window.result()["result"]["data"] if 1793170800000<=z[0]<1793174400000]
        assert len(observations)==60
        lo=sum(Q(o[3]) for o in observations)/60
        hi=sum(Q(o[2]) for o in observations)/60
        assert (lo,hi)==tuple(map(Q,settle["DVOL_60m_TWAP_range_from_confirmed_1minute_index_candles"]))
        assert lo<=Q(expiry_future["delivery_price"])<=hi
        markets={}
        for sym,ref,fetched in subscriptions:
            b=fetched.result()
            assert sha256(b).hexdigest()==ref["sha256"]
            markets[sym]=decompressed(b)
            assert len(markets[sym])==ref["rows"]
        for sym,ref,fetched in ticker:
            b=fetched.result()
            assert sha256(b).hexdigest()==ref["sha256"]
            rr=max((i for i in decompressed(b) if int(i["local_timestamp"])<=n),key=lambda i:int(i["local_timestamp"]))
            assert rr==ref["row"]
        hours=[]
        for sym,ref,fetched in market_prints:
            body=fetched.result()["result"]
            trades=body["trades"]
            assert not body["has_more"] and len(trades)==ref["all_prints"]
            assert trades[0]["timestamp"]==ref["first_timestamp"] and trades[-1]["timestamp"]==ref["last_timestamp"]
            hours.append({z["timestamp"]//3_600_000 for z in trades if z["timestamp"]<1793174400000})
        assert len(set.intersection(*hours))==x["both_option_and_DVOL_exchange_trade_marks_in_same_UTC_hour_before_DVOL_expiry"]==0
    return markets

all_streams=verify_market()
cs,ps,fs=(all_streams[k["symbol"]] for k in quotes)
obs=[None,None]
cursor=[0,0]
all_pairs=[]
for f in fs:
    stamp=int(f["local_timestamp"])
    for i,opt in enumerate((cs,ps)):
        while cursor[i]<len(opt) and int(opt[cursor[i]]["local_timestamp"])<=stamp:
            obs[i]=opt[cursor[i]]
            cursor[i]+=1
    if stamp<n or any(o is None for o in obs):
        continue
    xset=[*obs,f]
    if any(not row[key] for row in xset for key in ("bid_price","ask_price","bid_amount","ask_amount")):
        continue
    if any(Q(row["bid_price"])<=0 or Q(row["bid_price"])>Q(row["ask_price"]) for row in xset):
        continue
    if any(Q(row["bid_amount"])<qty or Q(row["ask_amount"])<qty for row,qty in zip(xset,(Q(".1"),Q(".1"),v))) or any(stamp-int(o["local_timestamp"])>60_000_000 for o in obs):
        continue
    all_pairs.append(xset)
assert all_pairs[0]==quotes and len(all_pairs)==1520

for amounts, qprice, side in ((x["terminal_diagnostics"][0],("bid_price","ask_price"),1),(x["terminal_diagnostics"][1],("ask_price","bid_price"),-1)):
    a,b=qprice
    price_prem=sum(Q(z[a]) for z in quotes[:2])
    future_price=Q(quotes[-1][b])
    exp_btc,exp_dvol=map(Q,("78119.02","37.297"))
    pnl_option=side*q*(price_prem-(Q(84000)-exp_btc))
    pnl_future=side*v*(exp_dvol-future_price)
    fee=q*fee_ix*Q("0.0003")*2+q*exp_btc*Q("0.00015")+v*future_price*Q("0.00035")+v*exp_dvol*Q("0.0005")
    assert pnl_option+pnl_future==Q(amounts["gross_total_USDC"])
    assert pnl_option+pnl_future-fee==Q(amounts["net_total_USDC"])
    p=[]
    for pair in all_pairs:
        change=side*q*(price_prem-sum(Q(z[b]) for z in pair[:2]))+side*v*(Q(pair[-1][a])-future_price)
        p.append(change)
    raw=x["first_day_hypothetical_exit_quote_diagnostics"]["short_option_long_DVOL" if side==1 else "long_option_short_DVOL"]
    assert p[0]==Q("-18.12")
    assert min(p)==Q(raw["lowest_before_fee_close_proxy_USDC"]) and max(p)==Q(raw["highest_before_fee_close_proxy_USDC"])
print("Re-fetched 6 archived quote/ticker streams, all 3 official trade histories, 2 delivery feeds and the one-minute DVOL settlement-index window.")
print("Independently joined 1,520 observed depth snapshots and verified both rational fee-inclusive payoff and first-day exit-crossing diagnostics.")
print("Workbook retains one Pending determination, zero scored trades and no full-period portfolio drawdown.")
