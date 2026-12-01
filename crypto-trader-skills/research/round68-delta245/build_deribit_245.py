from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
NAME="fmz-native-round68-245-deribit-testnet-valuation"
NATIVE="https://test.deribit.com/api/v2/public/"
MAIN="https://www.deribit.com/api/v2/public/"
HIST="https://history.deribit.com/api/v2/public/"
OPTION="BTC-25JUN21-12000-C"


def load(name):
    return json.loads((ROOT/name).read_bytes(),parse_float=D)


def digest(name):
    return sha256((ROOT/name).read_bytes()).hexdigest()


def ref(file,url,**summary):
    return {"url":url,"sha256":digest(file),**summary}


def expiry_fix(host,offset):
    file=f"{host}-delivery-offset-{offset}.json"
    rows=[row for row in load(file)["result"]["data"] if row["date"]=="2021-06-25"]
    assert len(rows)==1
    site=NATIVE if host=="test" else MAIN
    return ref(file,site+f"get_delivery_prices?index_name=btc_usd&offset={offset}&count=100",**rows[0])


def instrument(host,asset,file):
    row=load(file)["result"]
    assert row["instrument_name"]==asset
    fields=("instrument_name","instrument_id","contract_size","min_trade_amount","settlement_currency","expiration_timestamp","tick_size","price_index")
    return ref(file,host+"get_instrument?instrument_name="+asset,**{f:row[f] for f in fields})


prior=load("fmz-round57-245-deribit-hedge.json")
assert digest("245.md")==prior["proof"]["raw_sha256"]
snap=prior["observed"]["position_snapshot"]
option=snap["option_position"]
market_sides=prior["observed"]["hedge_log"]
test_option=instrument(NATIVE,OPTION,"test-old-option-instrument.json")
prod_option=instrument(HIST,OPTION,"history-old-option-instrument.json")
test_perp=instrument(NATIVE,"BTC-PERPETUAL","test-perpetual-instrument.json")
prod_perp=instrument(HIST,"BTC-PERPETUAL","history-perpetual-instrument.json")
assert test_option["instrument_id"]==3583 and prod_option["instrument_id"]==4667
assert test_perp["contract_size"]==10
assert test_option["min_trade_amount"]==option["size"]
expiry=datetime.fromtimestamp(test_option["expiration_timestamp"]/1000,tz=timezone.utc)
assert expiry.isoformat()=="2021-06-25T08:00:00+00:00"
settlements=[expiry_fix(host,off) for host in ("test","www") for off in (1900,1950)]
assert [x["delivery_price"] for x in settlements]==[D("34140.87")]*2+[D("34140.41")]*2
index=settlements[0]["delivery_price"]
qty=option["size"]*test_option["contract_size"]
strike=D("12000")
premium=qty*option["average_price"]
position_mark=qty*option["mark_price"]
payoff=qty*max(index-strike,D(0))/index
assert position_mark-premium==option["total_profit_loss"]
net_delta=option["delta"]-position_mark
residual=snap["sum_delta"]-net_delta
assert net_delta==D(".02023103") and residual==D("-.02103103")

chart_file="test-perpetual-expanded-chart.json"
chart=load(chart_file)["result"]
ticks=chart["ticks"]
assert chart["status"]=="ok" and len(ticks)==3601
assert ticks==list(range(ticks[0],ticks[-1]+60_000,60_000))
minute_index={t:i for i,t in enumerate(ticks)}
fund=load("test-perpetual-expanded-funding.json")["result"]
assert len(fund)==60
assert [row["timestamp"] for row in fund]==list(range(fund[0]["timestamp"],fund[-1]["timestamp"]+3_600_000,3_600_000))
status=load("test-tradingview-BTC-25JUN21-12000-C.json")["result"]["status"]
error=load("test-retired-option-mark.json")["error"]["data"]["reason"]
test_trade_count=len(load("test-entire-option-trades.json")["result"]["trades"])
main_trade_count=len(load("history-entire-option-trades.json")["result"]["trades"])
assert (status,error,test_trade_count,main_trade_count)==("no_data","instrument is not active",0,567)

def ms(t):
    return int(t.timestamp()*1000)


records=[]
for i,item in enumerate([*market_sides,snap],1):
    displayed=item["displayed_time"]
    r={"displayed_time":displayed,"author_data":item,"clock_candidates":[]}
    if i<=3:
        d=abs(item["reported_delta"])
        size=item["market_order_usd"]
        lo,hi=D(size)/d,D(size+10)/d
        r["admissible_BBO_quote_if_delta_and_truncation_are_exact"]={"lower_inclusive":lo,"upper_exclusive":hi}
    for off in (0,8):
        utc=datetime.fromisoformat(displayed).replace(tzinfo=timezone.utc)-timedelta(hours=off)
        u=utc.replace(second=0,microsecond=0)
        n=minute_index[ms(u)]
        candle={field:chart[field][n] for field in ("open","low","high","close","volume")}
        q=f"test-submission-window-{i}-{off}.json"
        assert load(q)["result"]=={"trades":[],"has_more":False}
        search_route=NATIVE+"get_last_trades_by_instrument_and_time?instrument_name=BTC-PERPETUAL"
        search_route+=f"&start_timestamp={ms(utc-timedelta(minutes=1))}&end_timestamp={ms(utc+timedelta(minutes=1))}&include_old=true&count=1000"
        comparison=(candle["high"]>=lo and candle["low"]<hi) if i<=3 else candle["low"]<=snap["perpetual_bbo"]["bid_price"]<=snap["perpetual_bbo"]["ask_price"]<=candle["high"]
        r["clock_candidates"].append({
            "display_utc_offset_hours_assumed":off,"utc_time":utc.isoformat(),"utc_minute":u.isoformat(),
            "testnet_chart_context":candle,"trade_candle_range_compatible_with_BBO_diagnostic":comparison,
            "public_trade_probe":ref(q,search_route,returned_trade_count=0)
        })
    records.append(r)
assert all(row["clock_candidates"][1]["trade_candle_range_compatible_with_BBO_diagnostic"] for row in records)
assert not records[-1]["clock_candidates"][0]["trade_candle_range_compatible_with_BBO_diagnostic"]

coverage=[[245,"Pending · exact Deribit Testnet expiry and order context verified, account history unavailable","Official exact testnet option expiry and benchmark recovered. The shown long alone loses 0.0166984891861 BTC before fees if held to expiry. The author account delta observations, command sequence, fills, fee/funding receipts and actual terminal size remain unavailable."]]
report={
 "coverage":coverage,"results":[],
 "classification":"Historical public venue evidence and one position-conditional option payoff. No scored strategy performance.",
 "prior_exact_source":prior["proof"],
 "prior_control_package_sha256":digest("fmz-round57-245-deribit-hedge.json"),
 "sources":{
  "author_strategy":prior["sources"]["author"],"author_tutorial":prior["sources"]["tutorial"],
  "screenshots":prior["sources"]["screenshots"],"docker_clock_and_N_semantics":"https://www.fmz.com/bbs-topic/5447",
  "official_testnet_reference":"https://support.deribit.com/hc/en-us/articles/28685393662365-Deribit-Testnet",
  "official_delivery_API":"https://docs.deribit.com/api-reference/market-data/public-get_delivery_prices",
  "dated_inverse_call_payout":"https://insights.deribit.com/education/cryptocurrency-call-options/",
  "official_account_delta":"https://docs.deribit.com/api-reference/account-management/private-get_account_summary",
  "dated_2020_option_premium_delta_context":"https://insights.deribit.com/industry/hedging-the-market-risk-of-crypto-collateral/",
  "original_account_receipt_definition":"https://support.deribit.com/hc/en-us/articles/25944587269021-Transaction-log",
  "dated_2021_settlement_underlying_revision":"https://support.deribit.com/hc/en-us/articles/25944782980253-25-June-2021"
 },
 "options_and_perpetual_instrument_metadata":[test_option,prod_option,test_perp,prod_perp],
 "matching_expiry_benchmarks":settlements,
 "observed_author_snapshot":snap,
 "observed_2021_03_28_GetAccount_timeout_display_time":"18:39:15, historical account response and exact zone unspecified",
 "option_leg_at_expiry_if_size_unchanged":{
  "settlement_formula":"contracts × multiplier × max(delivery index − strike, 0) / delivery index",
  "shown_cost_basis_BTC":premium,"shown_mark_value_BTC":position_mark,
  "shown_snapshot_unrealized_pnl_BTC":position_mark-premium,"before_fee_option_intrinsic_delivery_BTC":payoff,
  "before_fee_pnl_vs_cost_BTC":payoff-premium,"mark_to_expiry_change_BTC":payoff-position_mark,
  "actual_terminal_quantity":None,"actual_payout_and_fees":None,"after_fee_PnL":None,
  "interpreting": "This fixes the terminal payoff only for the 0.1 BTC call position shown earlier if it remained open. The author screenshot is a mark and average basis, not the detailed fills or expiry ledger."
 },
 "snapshot_delta_reconciliation":{
  "account_total_delta_BTC":snap["sum_delta"],"shown_position_delta_BTC":option["delta"],
  "position_mark_BTC":position_mark,"shown_option_net_transaction_delta_BTC":net_delta,
  "unexplained_residual_account_delta_BTC":residual,
  "limits":"The documented option contribution is the position's Black-Scholes delta minus the mark value of its held quantity. Additional option/futures positions or account differences can explain the residual. The two FMZ connector labels do not identify a shared Deribit subaccount, so the residual cannot establish a futures fill."
 },
 "historical_testnet_data":{
  "perpetual_chart":ref(chart_file,NATIVE+"get_tradingview_chart_data?instrument_name=BTC-PERPETUAL&start_timestamp=1616846400000&end_timestamp=1617062400000&resolution=1",one_minute_rows=len(ticks),volume_unit="BTC"),
  "perpetual_funding":ref("test-perpetual-expanded-funding.json",NATIVE+"get_funding_rate_history?instrument_name=BTC-PERPETUAL&start_timestamp=1616846400000&end_timestamp=1617062400000",hourly_records=len(fund),min_rate=min(x["interest_1h"] for x in fund),max_rate=max(x["interest_1h"] for x in fund),assigned_account_funding=None),
  "option_chart":ref("test-tradingview-BTC-25JUN21-12000-C.json",NATIVE+"get_tradingview_chart_data?instrument_name=BTC-25JUN21-12000-C&start_timestamp=1616889600000&end_timestamp=1617062400000&resolution=1",status=status),
  "option_historical_mark_endpoint":ref("test-retired-option-mark.json",NATIVE+"get_mark_price_history?instrument_name=BTC-25JUN21-12000-C&start_timestamp=1616846400000&end_timestamp=1617062400000",error=error),
  "exact_option_all_testnet_prints":ref("test-entire-option-trades.json",NATIVE+"get_last_trades_by_instrument?instrument_name=BTC-25JUN21-12000-C&include_old=true&count=1000",returned_trades=test_trade_count),
  "exact_option_all_production_prints":ref("history-entire-option-trades.json",HIST+"get_last_trades_by_instrument?instrument_name=BTC-25JUN21-12000-C&include_old=true&count=1000",returned_trades=main_trade_count),
  "candidate_clock_records":records,
  "timing_limits":"UTC+8 provides compatible chart context for all three submissions and the snapshot. Candle OHLC is not a BBO archive and quote collection precedes account calls, so displayed time zone and exact logged quote remain unverified. The anonymous trade API returned zero records in each queried window even where candles reported trades. Do not infer no fills.",
 },
 "blockers":[
  "Original account and subaccount map, threshold command and actual UTC clock plus complete per-iteration authenticated position and delta observations.",
  "Original option/hedge order and fill IDs with acceptance, time, positions, fees and funding. Public testnet candles and same-name production records cannot establish a user's fills.",
  "Actual option position held into delivery and released cashflows plus a combined hedge valuation timeline for metrics."
 ]
}
def save(file,obj):
    p=ROOT/file
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8")
    print(p.name,digest(p.name))
    return p
p=save(NAME+".json",report)
save(NAME+"-workbook.json",{"coverage":coverage,"results":[],"source_report":{"path":p.name,"sha256":digest(p.name)}})
print("Option isolated premium, delivery, gross P&L and unexplained snapshot residual",premium,payoff,payoff-premium,residual)
