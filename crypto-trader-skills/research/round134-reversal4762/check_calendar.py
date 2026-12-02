from argparse import ArgumentParser
from bisect import bisect_right
from csv import DictReader
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_DOWN
from hashlib import sha256
from io import TextIOWrapper
from math import gcd
from pathlib import Path
from zipfile import ZipFile
import gzip,json

ap=ArgumentParser()
ap.add_argument("market",type=Path)
ap.add_argument("prior",type=Path)
args=ap.parse_args()
root=Path(__file__).resolve().parent
prior_raw=args.prior.read_bytes()
assert sha256(prior_raw).hexdigest()=="c725369d03dc3728d9cba0a52486169c205a3664a76e4320c8c06d3539082560"
prior=json.loads(prior_raw)
default=prior["pinned_strategy"]["defaults"]
assert default["OpType"]==0 and default["OpMode"]==0 and default["OpAmount"]==1
assert default["Interval"]==1 and default["SlidePrice"]==.1 and default["StopProfit"]==.2 and default["StopLoss"]==.1
assert default["MarginLevel"]==10 and default["Symbol"]=="this_week"
start=int(datetime(2026,7,1,0,0,1,tzinfo=UTC).timestamp())*1_000_000
contract_ids={"this_week":"BTC-USD-260703","next_week":"BTC-USD-260710","quarter":"BTC-USD-260925"}
delays=(0,25,100,250)
tick=D(".1")
precision=D(".0001")
manifest=json.loads((args.market/"market-receipts.json").read_bytes())
def check(file):
    path=args.market/file
    body=path.read_bytes()
    assert sha256(body).hexdigest()==manifest[file]["sha256"]
    return path
def iso(us):
    return datetime.fromtimestamp(us/1_000_000,UTC).isoformat(timespec="microseconds")
def price_trunc(x):
    return x.quantize(precision,ROUND_DOWN)

tape={key:[] for key in contract_ids.values()}
trade_sources=[]
for d in (1,2):
    file=f"BTC-USD-futureschain-trades-2026-07-0{d}.zip"
    trade_sources.append(manifest[file])
    with ZipFile(check(file)) as z,z.open(z.namelist()[0]) as raw:
        for row in DictReader(TextIOWrapper(raw,encoding="ascii")):
            contract=row["instrument_name"]
            if contract in tape:
                tape[contract].append(row)
for k,t in tape.items():
    t.sort(key=lambda r:(int(r["created_time"]),int(r["trade_id"])))
    assert t and all(D(r["price"])%tick==0 and r["side"] in ("buy","sell") for r in t)
    assert len({t0["trade_id"] for t0 in t})==len(t)

def check_contract(role,contract):
    file=contract+".csv.gz"
    with gzip.open(check(file),"rt",encoding="ascii") as raw:
        quotes=list(DictReader(raw))
    all_times=[int(r["local_timestamp"]) for r in quotes]
    assert all_times==sorted(all_times)
    assert all(r["symbol"]==contract and int(r["timestamp"])<=int(r["local_timestamp"]) for r in quotes)
    grid=0
    for row in quotes:
        for px in (D(row["ask_price"]),D(row["bid_price"])):
            assert px%tick==0
            grid=gcd(grid,int(px/tick))
    assert grid==1
    def last_quote(cut):
        i=bisect_right(all_times,cut)-1
        return quotes[i] if i>=0 else None
    t=start
    skipped=0
    while not (q:=last_quote(t)) or not 0<D(q["bid_price"])<D(q["ask_price"]):
        t+=100_000
        skipped+=1
        assert t<start+60_000_000
    order_price=price_trunc(D(q["ask_price"])+D(str(default["SlidePrice"])))
    assert order_price%tick==0
    last=next(r for r in reversed(tape[contract]) if int(r["created_time"])*1000<=t)
    outcome=[]
    for delay in delays:
        end=t+delay*1000
        obs=last_quote(end)
        px,available=D(obs["ask_price"]),D(obs["ask_amount"])
        target=price_trunc(px*(1+D(str(default["StopProfit"]))/100))
        stop=price_trunc(px*(1-D(str(default["StopLoss"]))/100))
        public_before_settlement=[r for r in tape[contract] if t+2_000_000<=int(r["created_time"])*1000<start+28_799_000_000]
        strict_cover=next((r for r in public_before_settlement if r["side"]=="buy" and D(r["price"])>target),None)
        below_stop=next((r for r in public_before_settlement if D(r["price"])<stop),None)
        outcome.append({"delay_ms":delay,"arrival_utc":iso(end),"receiver_bbo":obs,
         "crosses_order_limit":px<=order_price,"displayed_size_at_least_one":available>=1,
         "authored_profit_limit_from_observed_ask":str(target),"authored_stop_from_observed_ask":str(stop),
         "profit_limit_on_tick":target%tick==0,
         "first_strict_buy_through_before_08_utc":strict_cover,
         "first_strict_last_trade_below_stop_before_08_utc":below_stop})
    return {"role":role,"symbol":contract,"first_scheduled_poll_utc":iso(start),"first_valid_poll_utc":iso(t),
            "causal_invalid_ticker_retries":skipped,"source_open_limit_px":str(order_price),
            "source_open_qty":1,"quote_receipt":manifest[file],"quote_count":len(quotes),
            "latest_trade_at_first_poll":last,
            "arrival_cases":outcome}

tests={r:check_contract(r,s) for r,s in contract_ids.items()}
for r,x in tests.items():
    print(x["role"],x["symbol"],x["first_valid_poll_utc"],x["source_open_limit_px"])
    for t in x["arrival_cases"]:
        q=t["receiver_bbo"]
        print(t["delay_ms"],q["ask_price"],q["ask_amount"],t["crosses_order_limit"],t["displayed_size_at_least_one"],
              t["authored_profit_limit_from_observed_ask"],t["profit_limit_on_tick"],
              bool(t["first_strict_buy_through_before_08_utc"]),bool(t["first_strict_last_trade_below_stop_before_08_utc"]))
assert all(not t["profit_limit_on_tick"] for x in tests.values() for t in x["arrival_cases"]
           if t["crosses_order_limit"] and t["displayed_size_at_least_one"])

report={
 "strategy_id":4762,"round":134,"results":[],
 "coverage":[[4762,"Pending · fixed BTC inverse expiry controls leave the limit off tick",
      "The later source accepts current-week, next-week and quarterly OKX BTC inverse configurations. The fixed first July 1 poll and four inherited arrival delays supply no observed full-size opening at which the published default profit limit is on the 0.1 USD tick. Historical connector price normalization and the accepted close and settlement remain unverified."]],
 "protocol_sha256":sha256((root/"protocol.md").read_bytes()).hexdigest(),
 "pinned_source":prior["pinned_strategy"],"prior_report_sha256":sha256(prior_raw).hexdigest(),
 "trade_sources":trade_sources,"cases":tests,
 "admission_boundary":{"venue_tick_usd":"0.1","notional_usd_per_contract":"100","settlement_currency":"BTC",
       "fmz_explicit_precision":"https://www.fmz.com/strategy/108887",
       "fmz_okx_configuration":"https://www.fmz.com/syntax-guide/exchanges/cex/okx",
       "fmz_truncation":"https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision",
       "dynamic_price_limit_spec":"https://www.okx.com/en-gb/help/iii-price-limit-rules",
       "basis":"FMZ's OKEX example explicitly sets precision. Public documents did not supply the historical derivative connector's implied precision without SetPrecision. The OKX order price band parameter is a separate control."},
 "settlement_fee_boundary":{
       "coin_margined_fee_basis":"100 USD face amount × filled quantity × applicable fee rate ÷ fill price",
       "fee_source":"https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee",
       "daily_settlement":"08:00 UTC settles unrealized PnL and changes the account's position entry price. The source caches its pre-settlement holdPrice inside the active loop.",
       "settlement_source":"https://www.okx.com/en-us/help/expiry-futures-daily-settlement-mechanism",
       "no_position_ledger_inference":"A booked order ID, documented input conversion, public book retirement and matching trades would still be needed before accounting. No fills or charged fees credited."},
 "scope":"Independent 1 BTC funded fixture and fixed 1-contract intent. The grade uses displayed L1 capacity and original source arithmetic. Later signed prices are exchange-timestamp possibility checks only; the source-stop poll and an attributed resting order are not reconstructed. The first two seconds are excluded for the price-through diagnostic because an acknowledged initial order ordinarily reaches the cover call only after its wait and confirmation cycles. The diagnostic ends at the venue's next daily settlement. No forced close."
}
data=(json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode()
(root/"round134-4762-calendar-price-grid.json").write_bytes(data)
print(sha256(data).hexdigest())

