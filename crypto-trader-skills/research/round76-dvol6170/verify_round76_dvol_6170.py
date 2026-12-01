from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import json

R="nonpine-round76-deribit-dvol-fixed-intraday-6170.json"
W="nonpine-round76-deribit-dvol-fixed-intraday-6170-workbook.json"
E="all-observed-closed-trades6170.json"
legs=("BTC_USDC-30OCT26-84000-C","BTC_USDC-30OCT26-84000-P","BTCDVOL_USDC-28OCT26")
coins=(D(".01"),D(".01"),D("1.9"))
denom=D("1000")

def load(path):
    return json.loads(Path(path).read_bytes())

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def agree_values(sized,actual):
    assert abs(D(sized)-actual)<=D("0.0000000000000000000000001")

def run():
    r,w,d=map(load,(R,W,E))
    assert r["evidence"]["name"]==E and r["evidence"]["sha256"]==sha(E)
    assert w["source_report"]=={"path":R,"sha256":sha(R)}
    data=d["market_sources"]
    begin=data["entry_decision_after_all_books_reset_us"]
    ending=data["exit_decision_us"]
    assert data["original_entry_research_trigger_us"]==1790822734879039
    assert begin==1790822735218939 and ending==1790841300000000
    assert begin-data["original_entry_research_trigger_us"]==339900
    assert max(k[0] for k in data["entry_book_reconnection_snapshots"].values())==begin
    assert len(data["raw_dvol_disconnection_bounds_us"])==3
    assert all(b>a for a,b in data["raw_dvol_disconnection_bounds_us"])
    assert data["raw_dvol_sequence_breaks_outside_resnapshots"]==0
    assert len(data["raw_files"])==319 and data["normalized_and_raw_exact_exchange_time_bbo_matches"]==493
    assert data["historical_orderbook_dvol_raw_exit"]["state"]=="open"
    a=data["historical_orderbook_dvol_raw_exit"]
    assert ending-5_000_000<int(a["local_timestamp"])<=ending
    assert tuple(map(D,(a["bid_price"],a["ask_price"],a["bid_amount"],a["ask_amount"])))==(D("36.1"),D("44.9"),D("6"),D("5.9"))
    assert data["declaration_normalized_dvol_last_quote_age_us_at_exit"]>48*60*1_000_000
    assert abs(D(data["post_reconnect_atm_option_expiry_future_mark"])-84000)<abs(D(data["post_reconnect_atm_option_expiry_future_mark"])-83000)
    perleg=sum(D(o["vega"]) for o in data["post_reconnect_vega_witness"].values())/100
    assert D(data["post_reconnect_total_vega"])==perleg
    assert perleg.quantize(D(".1"),rounding=ROUND_HALF_UP)==coins[2]
    assert D(data["post_reconnect_vega_left_after_short_DVOL"])==perleg-coins[2]
    assert all(int(k["asof_us"])<=begin for k in data["post_reconnect_vega_witness"].values())

    for x in d["readouts"]:
        lag=x["latency_us"]
        assert lag in (0,250000,1000000)
        assert x["entry_arrival_us"]==begin+lag and x["exit_arrival_us"]==ending+lag
        sign=x["option_sign"]
        assert sign in (-1,1)
        part=x["by_leg_pnl_and_fees"]
        total=commission=opt=0
        ts={"entry":begin,"exit":ending}
        for i,s in enumerate(legs):
            signed=coins[i]*sign*(-1 if i==2 else 1)
            assert signed==D(part[s]["size"])
            assert int(data["symbol_contract_meta"][s]["expiry_ms"])*1000>ending+lag
            assert int(data["symbol_contract_meta"][s]["creation_ms"])*1000<begin
            for phase,prefix in (("entry","open"),("exit","close")):
                selection=x[phase][s]
                after=selection["arrival_book"]
                orig=selection["decision_book"]
                native=selection["native_status_band_witness"]
                expected_ask=(signed>0 if phase=="entry" else signed<0)
                side="ask" if expected_ask else "bid"
                action_idx=x["entry_index_mark"] if phase=="entry" else x["exit_index_mark"]
                a0=D(orig[side+"_price"])
                a1=D(after[side+"_price"])
                low,high=map(D,native["price_bands"])
                assert selection["side"]==side and D(selection["q"])==coins[i]
                assert 0<=ts[phase]-int(orig["local_timestamp"])<=60_000_000
                assert 0<=ts[phase]+lag-int(after["local_timestamp"])<=60_000_000
                assert int(after["timestamp"])<=int(after["local_timestamp"])
                assert 0<=ts[phase]+lag-int(native["local_timestamp"])<=60_000_000
                assert native["state"]=="open"
                assert D(orig[side+"_amount"])>=coins[i] and D(after[side+"_amount"])>=coins[i]
                for px in (a0,a1):
                    assert low<=px<=high
                assert a0==D(selection["limit"]) and a1==D(selection["px"])==D(part[s][prefix])
                assert a1<=a0 if expected_ask else a1>=a0
                rate=D(data["symbol_contract_meta"][s]["taker_rate"])
                assert rate==[D(".0003"),D(".0003"),D(".00035")][i]
                fee=D(action_idx)*rate*coins[i] if i<2 else a1*rate*coins[i]
                if i<2:
                    fee=min(fee,D(".125")*a1*coins[i])
                assert fee==D(part[s]["fees"][0 if phase=="entry" else 1])
                commission+=fee
            gross=signed*(D(part[s]["close"])-D(part[s]["open"]))
            assert gross==D(part[s]["gross"])
            total+=gross
            if i<2:
                opt+=gross-sum(map(D,part[s]["fees"]))
        assert D(x["total_fee_usdc"])==commission and D(x["gross_usdc"])==total
        assert D(x["net_usdc"])==total-commission and D(x["unhedged_straddle_net_usdc"])==opt
        if lag!=250000:
            continue
        risk=x["risk_250ms"]
        assert risk["path_observations"]["skipped_disconnect_timestamps"]==59
        assert risk["path_observations"]["marks"]==99606
        assert risk["path_observations"]["crossable_quotes"]==(99601 if sign>0 else 99606)
        assert D(risk["min_free_cash_surplus_over_maintenance_USDC"])>D("780")
        for phase in ["cross_gross","cross_net","mark"]:
            summary=risk["drawdown"][phase]
            e=risk["largest_drawdown_witness"][phase]
            def check_equity(p):
                if "base_equity_usdc" in p:
                    assert D(p["base_equity_usdc"])==denom
                    return denom
                value=denom-D(p["included_fee_usdc"])+sum(D(part[s]["size"])*(D(p["prices"][s])-D(part[s]["open"])) for s in legs)
                assert value==D(p["equity_usdc"])
                return value
            top,bottom=check_equity(e["high"]),check_equity(e["low"])
            assert top>=bottom
            assert top-bottom==D(summary["peak_to_trough_USDC"])
            agree_values(summary["fraction_of_rolling_peak"],(top-bottom)/top)
        if sign>0:
            row=w["results"][0]
            assert row["trades"]==1 and row["unsettled"]==0 and row["net_wins"]==0
            assert D(x["net_usdc"])==D("-18.57502182") and D(r["primary"]["net_usdc"])==D(x["net_usdc"])
            assert row["net"]==float(x["net_usdc"]) and row["fees"]==float(commission)
            assert row["net_dd"]==float(risk["drawdown"]["cross_net"]["peak_to_trough_USDC"])
            assert row["net_dd_pct"]==float(risk["drawdown"]["cross_net"]["fraction_of_rolling_peak"])
            assert abs(row["gross"]-row["fees"]-row["net"])<1e-12
    print("Verified original-session closure after the three book snapshots; six modeled IOCs for each of six scenarios; causal depth, prices, margin/drawdown proof, fees, and 1 workbook outcome.")

if __name__=="__main__":
    run()
