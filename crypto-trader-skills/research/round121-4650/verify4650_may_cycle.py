import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser()
parser.add_argument("--input", type=Path, required=True)
args = parser.parse_args()
base = Path(__file__).parent

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def checked_rows(path):
    expected = path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    assert sha(path) == expected, path
    with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as stream:
        yield from csv.DictReader(io.TextIOWrapper(stream, encoding="utf8"))

def ms(text):
    return int(dt.datetime.fromisoformat(text).timestamp()) * 1000

def iso(timestamp):
    return dt.datetime.fromtimestamp(timestamp / 1000, dt.UTC).isoformat()

def near(mark, target, side):
    return mark < target if side == "buy" else mark > target

def witness(path, side, limit, size, activation):
    first_any = first_signed = None
    coverage = []
    previous = (-1, -1)
    total = D(0)
    false_side = 0
    for row in checked_rows(path):
        t = int(row["transact_time"])
        trade_id = int(row["agg_trade_id"])
        assert (t, trade_id) > previous
        previous = (t, trade_id)
        assert int(row["first_trade_id"]) <= int(row["last_trade_id"])
        price = D(row["price"])
        if t < activation or not near(price, limit, side):
            continue
        event = row | {"utc": iso(t)}
        if first_any is None:
            first_any = event
        if (row["is_buyer_maker"].lower() == "true") != (side == "buy"):
            false_side += 1
            continue
        if first_signed is None:
            first_signed = event
        coverage.append(event)
        total += D(row["quantity"])
        if total >= size:
            return {"first_strict_trade": first_any,"first_directional_trade": first_signed,
                    "signed_until_size":coverage,"signed_strict_through_total":str(total),
                    "earlier_or_concurrent_wrong_side_prints":false_side}
    raise AssertionError(f"Missing through volume for {side}")

hours_path=args.input/"BTCUSDT-1h-2023-05.zip"
april_path=args.input/"BTCUSDT-1h-2023-04.zip"
entry_path = base / "BTCUSDT-aggTrades-2023-05-01.zip"
exit_path = base / "BTCUSDT-aggTrades-2023-05-03.zip"
fund_path = args.input / "BTCUSDT-fundingRate-2023-05.zip"
mark_path = base / "mark-BTCUSDT-1m-2023-05.zip"
held = [[int(r["open_time"]), *[D(r[x]) for x in ("open","high","low","close")]]
        for r in checked_rows(hours_path)]
history = [[int(r["open_time"]), *[D(r[x]) for x in ("open","high","low","close")]]
           for r in checked_rows(april_path)]
bars = [history[-72:-48],history[-48:-24],history[-24:]]
assert len(history)==30*24 and len(held)==31*24
all_hours = history[-72:] + held
assert all(b[0]-a[0]==3_600_000 for a,b in zip(all_hours,all_hours[1:]))
ohlc4 = [(bars_day[0][1]+ max(h[2] for h in bars_day)+min(h[3] for h in bars_day)+bars_day[-1][4])/4 for bars_day in bars]
raw_limit=sum(ohlc4) /3 * D(".95")
entry_px = raw_limit.quantize(D(".1"), rounding=ROUND_DOWN)
take_unrounded=entry_px * D("1.05")
take_px=take_unrounded.quantize(D(".1"), rounding=ROUND_UP)
stop=entry_px*D(".98")
cash=D("50000")
lot=(cash/entry_px).quantize(D(".001"),rounding=ROUND_DOWN)
start=ms("2023-05-01T00:00:00+00:00")
protected=ms("2023-05-02T00:00:00+00:00")
refresh=ms("2023-05-03T00:00:00+00:00")
cancel=ms("2023-05-04T00:00:00+00:00")
buy=witness(entry_path,"buy",entry_px,lot,start)
sell=witness(exit_path,"sell",take_px,lot,refresh)
b=int(buy["signed_until_size"][-1]["transact_time"])
s=int(sell["signed_until_size"][-1]["transact_time"])
assert start < b < protected < refresh < s < cancel
assert held[0][1] > entry_px
assert next(h for h in held if h[3] <= entry_px)[0] == b//3_600_000*3_600_000
armed_hours=[h for h in held if protected<=h[0]<cancel]
prior_complete_hours=[h for h in armed_hours if h[0]+3_600_000<=s]
assert len(armed_hours)==48 and len(prior_complete_hours)==46
assert min(h[3] for h in armed_hours)>stop
assert max(h[2] for h in prior_complete_hours)<take_px
assert next(h for h in armed_hours if h[2]>=take_px)[0]==s//3_600_000*3_600_000
assert all(next(h for h in armed_hours if h[0]==t)[1]<take_px for t in (protected,refresh))
maker = D(".0002")
fee_buy=lot*entry_px*maker
fee_sell=lot*take_px*maker
fees=fee_buy+fee_sell
gross=lot*(take_px-entry_px)
marks={int(m["open_time"]):m for m in checked_rows(mark_path)}
assert len(marks)==31*24*60
assert list(marks)==list(range(start,start+len(marks)*60_000,60_000))
funding=[]
for f in checked_rows(fund_path):
    t=int(f["calc_time"])
    if not b < t < s:
        continue
    rate=D(f["last_funding_rate"])
    mark=marks[t//60_000*60_000]
    pay=lambda level: -D(mark[level])*lot*rate
    cashflow=pay("open")
    funding.append({"cashflow":cashflow,"sampled_bar_cashflow_range":sorted((pay("high"),pay("low"))),
                   "UTC":iso(t),"minute_start":iso(int(mark["open_time"])),
                   "rate":rate,"mark_open":D(mark["open"])})
assert len(funding)==6
reference=json.loads((base/"official-fundingRate-BTCUSDT-2023-05.json").read_text())
assert [(iso(r["fundingTime"]), D(r["fundingRate"])) for r in reference] == [(f["UTC"],f["rate"]) for f in funding]
assert all(not r["markPrice"] for r in reference)
fund_total=sum(f["cashflow"] for f in funding)
net=gross-fees+fund_total
events=[(t+59_999,"mark",D(m["close"])) for t,m in marks.items() if b<t+59_999<s]
events.extend((int(dt.datetime.fromisoformat(f["UTC"]).timestamp()*1000),"funding",f["cashflow"]) for f in funding)
events += [(b,"enter",entry_px),(s,"exit",take_px)]
peak=cash
dd=D(0)
peak_before_dd_time=start
peak_time=start
trough_time=b
balance=cash
last_mark=entry_px
for t,kind,value in sorted(events):
    if kind=="mark":
        last_mark=value
    elif kind=="funding":
        balance+=value
    elif kind=="enter":
        balance-=fee_buy
    elif kind=="exit":
        balance+=gross-fee_sell
    equity=balance + (lot*(last_mark-entry_px) if kind != "exit" else 0)
    if equity>peak:
        peak_time=t
        peak=equity
    if peak-equity>dd:
        dd=peak-equity
        peak_before_dd_time=peak_time
        trough_time=t
assert balance==cash+net

result = {
 "start_equity_usdt":cash,"size_btc":lot,"entry_limit_unrounded":raw_limit,
 "entry_price_usdt":entry_px,"entry_full_trade_through":buy,"entry_model_fill_utc":iso(b),
 "take_limit_unrounded":take_unrounded,"take_price_usdt":take_px,"exit_full_trade_through":sell,
 "exit_model_fill_utc":iso(s),"stop_unrounded":stop,"sibling_cancel_utc":iso(cancel),
 "completed_entry_input_daily_ohlc4":ohlc4,
 "activation_utc":iso(start),"first_protection_utc":iso(protected),"held_refresh_utc":iso(refresh),
 "lowest_market_trade_while_stop_active":min(h[3] for h in armed_hours),
 "highest_prior_completed_hour":max(h[2] for h in prior_complete_hours),
 "gross_usdt":gross,"maker_each_side":maker,"entry_fee_usdt":fee_buy,"exit_fee_usdt":fee_sell,
 "total_fees_usdt":fees,"after_fees_usdt":gross-fees,
 "funding_events":funding,"funding_cashflow_usdt":fund_total,
 "funding_range_from_sampled_bar_low_high":[sum(f["sampled_bar_cashflow_range"][i] for f in funding) for i in (0,1)],
 "net_usdt":net,"terminal_equity_usdt":balance,"closed_drawdown_usdt":D(0),
 "sampled_marked_drawdown_usdt":dd,"sampled_marked_drawdown_trough_utc":iso(trough_time),
 "sampled_marked_drawdown_peak_utc":iso(peak_before_dd_time),
 "closed_lots":1,"net_wins":int(net>0),"end_inventory_btc":D(0),
 "artifact_sha256":{p.name:sha(p) for p in [hours_path,april_path,entry_path,exit_path,fund_path,mark_path,base/"official-fundingRate-BTCUSDT-2023-05.json"]},
 "model_scope":"Standalone alternate full-reduction model from flat May 1. UTC daily completed-signal clock. 100% equity notional, 0.001 BTC quantity increment, 0.1 USDT price tick. Both maker limits require cumulative signed strictly better execution volume after activation and settle conservatively at limits. Assumed regular maker fee without discounts. Funding rates are official realized rates; the sampled mark-open convention models settlement (issuer funding response has no mark prices). Drawdown sampled at archived minute closes and fee/funding/fill events. No native FMZ order or execution inferred."
}
p=base/"round121-4650-may-cycle.json"
p.write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
print(p, sha(p))
print(json.dumps({k:v for k,v in result.items() if k not in ("funding_events","entry_full_trade_through","exit_full_trade_through","artifact_sha256")},indent=2,default=str))
print("witness",buy["signed_until_size"][-1],sell["signed_until_size"][-1])

