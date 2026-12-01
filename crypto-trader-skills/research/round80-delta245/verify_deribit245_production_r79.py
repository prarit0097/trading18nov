"""Independently reconcile fills, cash, fees, funding, and unchanged-source intents."""
import argparse
import csv
import gzip
import hashlib
import json
from decimal import Decimal
from pathlib import Path

D = Decimal
S = 1_000_000
PERIOD = 8*3600*S
ROOT = Path(__file__).resolve().parent
OUT = "fmz-native-round79-245-deribit-control-evidence.json"
DOC = "https://docs.deribit.com/api-reference/"
DST = "https://support.deribit.com/hc/en-us/articles/"


def load(p):
    return json.loads(p.read_text(encoding="utf8"), parse_float=D)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def near(x,y,tolerance=D("2e-13")):
    assert abs(D(x)-D(y)) <= tolerance, (x,y)


def direct_funding(perp_trades,ticker_file,expiry_us=None):
    if not perp_trades:
        return D(0)
    changes = [
        (f["time"], f["amount"] if f["order"]=="buy" else -f["amount"])
        for f in perp_trades
    ]
    if expiry_us is not None:
        changes.append((expiry_us,0))
    z = D(0)
    prev = None
    active = D(0)
    i = 0
    with gzip.open(ticker_file, "rt", encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            t = int(row["local_timestamp"])
            while i<len(changes) and changes[i][0] <= t:
                assert prev
                at, change = changes[i]
                since, funding_rate, index = prev
                z -= active * (at-since)/PERIOD * funding_rate/index
                active += change
                prev = (at,funding_rate,index)
                i += 1
            if i==len(changes):
                break
            if prev is not None and active:
                since,funding_rate,index = prev
                z -= active*(t-since)/PERIOD*funding_rate/index
            prev = (t,D(row["funding_rate"]),D(row["index_price"]))
    assert i==len(changes), (i,len(changes))
    return z


def check(fixture, r, raw_ticker):
    assert not r["refusals"] and r["most_conservative_margin_headroom_btc"]>0
    actual_fills = {}
    for trade in r["fills"]:
        actual_fills.setdefault(trade["submit"],[]).append(trade)
    qty = D(0)
    usd = D(0)
    option_cash = D(0)
    futures_inverse = D(0)
    fees = D(0)
    peak = r["capital_btc"]
    dd_btc = dd_fraction = D(0)
    funding_mark = D(0)
    prior_integral = None

    def mark(frame):
        nonlocal peak, dd_btc, dd_fraction
        _, _, greek, _, tick, _, _ = frame
        nav = r["capital_btc"] + option_cash + qty*D(greek[2]) + futures_inverse - usd/D(tick[2]) + funding_mark - fees
        peak = max(peak,nav)
        dd_btc = max(dd_btc,peak-nav)
        dd_fraction = max(dd_fraction,(peak-nav)/peak)
        return nav

    def accrue(frame):
        nonlocal prior_integral, funding_mark
        current=frame[5][1]
        if prior_integral is not None:
            funding_mark -= usd*(current-prior_integral)
        prior_integral=current

    arrived = fixture["fills_by_latency"][str(r["latency_microseconds"])]
    for i, frame in enumerate(fixture["samples"]):
        t,opt,greeks,pq,pt,_,_ = frame
        fillt,fopt,_,fpq,_,_,l2 = arrived[i]
        expected = []
        accrue(frame)
        mark(frame)
        if i==2:
            assert qty==0
            expected.append(("option","buy",D("0.1"),D(opt[2])))
        if i==r["option_close_command_poll"]:
            assert qty==D("0.1")
            expected.append(("option","sell",qty,D(opt[4])))
        delta = qty*(D(greeks[3])-D(greeks[2]))+usd/D(pt[2])
        side = "buy" if delta<0 else "sell"
        quote_price = D(pq[2] if delta<0 else pq[4])
        if abs(delta)>r["threshold"]:
            amount = (abs(delta)*quote_price//10)*10
            if amount>10:
                expected.append(("future",side,amount,None))
        observed = actual_fills.get(t,[])
        authored = [w for w in observed if not w["explicitExternalExit"]]
        assert len(authored)==len(expected), (r["date"],r["threshold"],i,delta,expected,authored)
        for w,e in zip(authored,expected):
            slot,direction,amount,limit = e
            assert (w["slot"],w["order"],w["amount"])==(slot,direction,amount)
            if slot=="future":
                near(w["observedDelta"],delta)
                assert w["polledQuote"]==quote_price
            else:
                assert w["price"]<=limit if direction=="buy" else w["price"]>=limit
        if observed or i==len(fixture["samples"])-1:
            accrue(arrived[i])
        for w in observed:
            if w["explicitExternalExit"]:
                mark(arrived[i])
            is_opt = w["slot"]=="option"
            if w["explicitExternalExit"]:
                assert i==len(fixture["samples"])-1 and w["amount"]==abs(usd)
            book = fopt if is_opt else fpq
            ask = w["order"]=="buy"
            side_idx = 2 if ask else 4
            sign = 1 if ask else -1
            assert w["time"]==fillt and w["quote_source_time"]==book[0]<=fillt
            assert w["venue_quote_time"]==book[1] and abs(book[0]-book[1])<10*S
            assert w["price"]==D(book[side_idx]) and w["amount"]<=D(book[side_idx+1])
            if is_opt:
                assert w["price"]==D(l2[side_idx-2]) and w["displayed_size"]==D(l2[side_idx-1])
                qty += sign*w["amount"]
                amount_price = w["amount"]*w["price"]
                option_cash -= sign*amount_price
                fee = min(D("0.0003")*w["amount"],amount_price*D("0.125"))
            else:
                usd += sign*w["amount"]
                amount_inverse = D(w["amount"])/D(w["price"])
                futures_inverse += sign*amount_inverse
                fee = amount_inverse*r["future_taker_fee_rate"]
            fees += fee
            near(w["fee"],fee)
        if observed or i==len(fixture["samples"])-1:
            last_nav=mark(arrived[i])
    assert usd==r["residual_perpetual_usd"] and qty==r["residual_option_size"]
    assert r["case_closed"]==(usd==qty==0)
    funding = direct_funding([w for w in r["fills"] if w["slot"]=="future"],raw_ticker, arrived[-1][0])
    near(r["total_exchange_fee_btc"],fees)
    near(r["signed_perp_funding_credit_btc"],funding)
    near(funding, funding_mark)
    near(r["marked_equity_at_final_btc"],last_nav)
    near(r["marked_drawdown_btc"],dd_btc)
    near(r["marked_drawdown_equity_frac"],dd_fraction)
    if r["case_closed"]:
        near(r["gross_option_pnl_btc"],option_cash)
        near(r["gross_perp_pnl_btc"],futures_inverse)
        near(r["net_pnl_btc"],option_cash+futures_inverse-fees+funding)
    else:
        assert r["gross_combined_bbo_pnl_btc"] is None and r["net_pnl_btc"] is None
    return {"observed_source_fills":len([w for w in r["fills"] if not w["explicitExternalExit"]]),"direct_quote_funding_and_drawdown_checks":"passed"}


def build():
    input_specs = (("primary","deribit-production-control245.json","causal-fixture"),
                   ("full_day_exploratory","deribit-production-extended245.json","causal-extended"),
                   ("native_primary","deribit-production-native-control245.json","causal-fixture"),
                   ("native_full_day_exploratory","deribit-production-native-extended245.json","causal-extended"))
    records = {}
    orig=None
    if not (ROOT/"normalizer.ts").read_text(encoding="utf8").count("updateFundingRate(deribitTicker.current_funding)"):
        raise ValueError("Funding normalization source missing")
    for mode, fname, prefix in input_specs:
        raw_path = ROOT/fname
        results = load(raw_path)
        orig=results["source"]
        cases=[]
        for day in results["results"]:
            fxp=ROOT/f"{prefix}-{day['date']}.json"
            fx=load(fxp)
            assert digest(fxp)==day["causal_fixture_sha256"]
            for m in day["market"].values():
                assert digest(ROOT/m["filename"])==m["sha256"]
            maxh=max(abs(r[-1]) for r in day["funding_agreement_hourly"])
            assert maxh < D("0.0000006")
            ticker = ROOT/day["market"]["pt"]["filename"]
            variants=[]
            for i,test in enumerate(day["tests"]):
                if "replay_blocker" in test:
                    assert "native_full_day" in mode and day["date"]=="2021-06-01"
                    assert "Top-of-book future quantity insufficient" in test["replay_blocker"]
                    variants.append(test)
                    continue
                verify_result=check(fx,test,ticker)
                slim={k:v for k,v in test.items() if k not in ("quantizedTicks",)}
                slim["independent_verification"]=verify_result
                variants.append(slim)
            cases.append({"date":day["date"],"inputs":day["market"],"fixture_sha256":digest(fxp),"hourly_funding_checks":day["funding_agreement_hourly"],"replays":variants})
        primary = [x["replays"][0] for x in cases]
        base = [x["replays"][2] for x in cases]
        configured = [i for i in primary if "replay_blocker" not in i]
        assert all(a["threshold"] == D("0.002") and a["latency_microseconds"]==100000 and a["future_taker_fee_rate"]==D("0.0005") for a in configured)
        assert all(a["threshold"]==1 and a["source_hedge_fills"]==0 for a in base)
        assert all(a["source_hedge_fills"]==(2 if mode.startswith("native") else 1) for a in configured)
        if mode=="native_primary":
            assert [r["residual_perpetual_usd"] for r in configured]==[-10,0,0]
        if mode=="native_full_day_exploratory":
            assert len(configured)==2 and all(r["residual_perpetual_usd"]==0 for r in configured)
        records[mode]={
            "raw_replay_script_output_sha256":digest(raw_path),
            "sessions":cases,
            "metrics": {
                "source_configured_hedge_primary_btc_net_sum_across_proven_closed_only":sum(a["net_pnl_btc"] for a in configured if a["case_closed"]),
                "unchanged_default_step_baseline_btc_net_sum":sum(a["net_pnl_btc"] for a in base),
                "difference_btc_by_day_where_both_closed":[a["net_pnl_btc"]-b["net_pnl_btc"] if a["case_closed"] else None for a,b in zip(primary,base)],
                "paired_date_count":3,
                "positive_configured_closed_session_count":sum(a["case_closed"] and a["net_pnl_btc"]>0 for a in configured),
                "configured_closed_session_count":sum(a["case_closed"] for a in configured),
                "source_triggered_hedges":sum(a["source_hedge_fills"] for a in configured),
                "futures_manual_flatten_count_excluded_from_source_triggers":sum(any(w["explicitExternalExit"] for w in a["fills"]) for a in configured),
                "total_tests_independently_reconciled":sum("independent_verification" in r for a in cases for r in a["replays"]),
            },
        }
    published = {
        "strategy_id":245,
        "status":"Original author historical Testnet execution Pending; bounded production archive controls independently reproduced.",
        "source_code_digest":orig,
        "sources":{
            "source":"https://www.fmz.com/strategy/265090",
            "author_article":"https://www.fmz.com/bbs-topic/6726",
            "command_delta":DOC+"account-management/private-get_account_summary",
            "inverse_mark_sized_delta_example":DOC+"account-management/private-get_positions",
            "original_market_option_criteria":DST+"31424939096093-Inverse-Options",
            "original_market_perp_criteria":DST+"31424954847133-Inverse-Perpetual",
            "funding":"https://insights.deribit.com/education/perpetual-swap-funding/",
            "funding_in_asset_denominator":DST+"31424939178397-Funding-Specifications",
            "funding_archive_normalizer":"https://github.com/tardis-dev/tardis-node/blob/master/src/mappers/deribit.ts",
            "funding_archive_normalizer_sha256":digest(ROOT/"normalizer.ts"),
            "historical_data_source":"https://docs.tardis.dev/historical-data-details/deribit",
            "fee_change":"https://insights.deribit.com/exchange-updates/deribit-lowers-option-trading-fees-to-make-the-market-more-accessible-to-retail-traders/",
            "earlier_perp_commission_witness":"https://insights.deribit.com/exchange-updates/deribit-perpetual-comes-out-of-beta-with-100x-leverage/",
        },
        "test_parameters":{
            "instrument":"BTC-25JUN21-12000-C long 0.1 contract and BTC-PERPETUAL for inverse hedging",
            "quote_packet_availability":"As-of collector-observed timestamp. Both submitted and time-of-arrival contra book sides were used for crossing. No mid execution. Marketable option limits at archived displayed prices and a genuine size check with every fill. Top-of-book fee model and no assumed fills beyond displayed volume.",
            "entry_and_exit":"Source option selector and Buy/Sell commands consume one per 10-second iteration. Two diagnostics issue the original sellOption command two polls before the fixed boundary, preserve any unclosed futures at stop, and never issue external futures actions. Two additional diagnostics use an externally specified perpetual flatten only to quantify a forced closure scenario. The author did not prescribe a dated or scheduled exit.",
            "clock":"Primary 02:09:50–07:29:50 UTC avoids settlement-window issues and starts near author snapshot time if that display used UTC+8. Separate exploratory 00:00:10–23:59:50 extension. Each samples same distinct production days with original option open. Windows are paired sensitivity and must not be pooled.",
            "selected_trigger":"0.002 BTC source parameter chosen within the historical author log's upper bound. Exact historic threshold and account environment remain unknown. Baseline is source default 1 BTC. Report tests 0.0005 BTC, 0.00025 BTC and a 250 ms arrival delay independently. Main fill model 100 ms.",
            "initial_capital_and_margin":"Hypothetical 0.1 BTC separate same-account wallet per sample. Option premium deducted from cash, conservative 2% of marked perpetual notional margin screening measured from remaining margin balance. This is a standalone scenario and not an original historical wallet or margin-configuration claim.",
            "expenses":"0.03% inverse option fee, with 12.5% premium cap. Historical tier/statement unavailable. 0.05% perpetual taker primary and old 0.075% sensitivity. Each order pays fees to both open/close. No additional off-tape fees were modeled. Actual position funding accrues in BTC continuous signed tick-rate integral over each actual modeled exposure interval using index conversion; whole-hour raw rates crosscheck to venue series.",
            "mark_and_pnl":"Inverse perpetual exposure delta uses signed USD divided by contract mark and option NTD is size times archived exchange Black-Scholes delta less mark premium. Gross P&L includes recorded spread and inverse trade reciprocals, but excludes exchange commissions and funding. Drawdown is active simulated BTC equity peak-to-trough, including premium, closed P&L, fees, marks and funding. It is a fraction of prior marked balance.",
        },
        "independent_passes":records,
        "limits":[
            "The three sessions are publicly archived production market windows. They cannot verify March 2021 default Testnet account executions or end-to-end wallet P&L.",
            "Each fully replayed configured session placed one initial hedge. There were no native rebalances before the manual option disposal. The unchanged source then acted on the remaining perpetual delta in both native-only variants. Two native primary cycles fully flattened and April ended with a 10 USD short. Full-day June second-hedge top-level displayed depth is insufficient, so no result is assigned. Only the explicit external close scenarios force a flat end at the modeled boundary.",
            "A distinct manual market test does not establish exact account identity, actual transfer or funding ledger, producer paid fees or strategy generalization. Inputs are anonymized public records. No accounts, placements or private access are exercised.",
        ],
    }
    return published


def conv(v):
    if isinstance(v,D):
        return str(v)
    raise TypeError(type(v).__name__)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",action="store_true")
    a=ap.parse_args()
    report=build()
    p=ROOT/OUT
    content=json.dumps(report,indent=2,ensure_ascii=False,default=conv)+"\n"
    if a.build:
        p.write_text(content,encoding="utf8",newline="\n")
    else:
        assert p.read_text(encoding="utf8")==content
    for key,result in report["independent_passes"].items():
        print(key,result["metrics"])
    print(digest(p))
