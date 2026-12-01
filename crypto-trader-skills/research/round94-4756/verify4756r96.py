from bisect import bisect_right
from csv import DictReader
from datetime import UTC, datetime
from decimal import Decimal as D, localcontext
from gzip import open as open_gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PRIOR=ROOT.parent.parent/"round76"/"liquidation4756"/"fresh"
US=1_000_000
BASE=1_622_505_600*US
LAST=BASE+240*US
QTY=D(3)
FEE=D(".0005")
LEV=D(20)
NAME="fmz-native-round96-4756-btc-eth-capacity.json"


def iso(t):
    return datetime.fromtimestamp(t/US,UTC).isoformat(timespec="microseconds")


def digest(p):
    with p.open("rb") as f:
        return sha256(f.read()).hexdigest()


def load(p,sha):
    assert digest(p)==sha
    descriptor=open_gzip(p,"rt",encoding="utf-8",newline="") if p.suffix==".gz" else p.open(encoding="utf-8",newline="")
    with descriptor as reader:
        rows=list(DictReader(reader))
    ts=[int(r["local_timestamp"]) for r in rows]
    assert ts==sorted(ts) and min(ts)>=BASE
    return rows,ts


def feed(asset,family,kind,btc,eth):
    n=f"{family}-{kind}."+("csv.gz" if kind=="liquidations" else "csv")
    root,ref=(PRIOR,btc) if asset=="BTC" else (ROOT,eth)
    n=(n if asset=="BTC" else "eth-"+n)
    data=load(root/n,ref[n]["sha256"])
    expected=asset+("USD_PERP" if family=="coin" else "USDT")
    assert all(r["symbol"]==expected for r in data[0])
    return data


def at(v,t):
    rows,clock=v
    i=bisect_right(clock,t)-1
    assert i>=0
    return rows[i],clock[i]


def depth(quote,side):
    k="ask" if side=="buy" else "bid"
    return D(quote[k+"_price"]),D(quote[k+"_amount"])


def signed(tape,t,price,side,quantity,delay=250_000):
    rows,arrival=tape
    i,j=bisect_right(arrival,t),bisect_right(arrival,t+delay)
    qty=D(0)
    included=[]
    for r in rows[i:j]:
        a=int(r["local_timestamp"])
        e=int(r["timestamp"])
        p=D(r["price"])
        if e<t or r["side"]!=side or (side=="buy" and p<price) or (side=="sell" and p>price):
            continue
        qty+=D(r["amount"])
        included.append({"id":r["id"],"event_utc":iso(e),"receipt_utc":iso(a),"price":p,"qty":r["amount"]})
        if qty>=quantity:
            return {"target_contract_qty":quantity,"cumulative_qty":qty,"crossing_prints":included}
    return None


def inverse_position_value(opened,closed,side,quantity,face):
    return side*quantity*face*(D(1)/opened-D(1)/closed)


def build_scope(signal_file,execution,funding,face,origin,process_ms):
    events,actual=signal_file
    quote,tape=execution
    begin=BASE+origin*US
    cursor=bisect_right(actual,begin)
    position=0
    entry=None
    closed=[]
    fills=[]
    status_counts={}
    stage_counts={"received_liquidation_messages":0,"consumed_buckets":0,"same_side_ignored":0}
    gross_total=fee_total=D(0)
    peak=closed_eq=D(1)
    dd=D(0)
    assert origin>=0 and process_ms in (0,25,100)
    # Start empty and allow the source's first poll to synchronize the modeled
    # account. First other poll is 16 seconds after the whole-second origin.
    last_observed=begin
    for t in range(begin+16*US,LAST-500_000,16*US):
        next_cursor=bisect_right(actual,t)
        if cursor==next_cursor:
            last_observed=t
            continue
        payload=events[next_cursor-1]
        noise=next_cursor-cursor-1
        stage_counts["received_liquidation_messages"]+=noise+1
        stage_counts["consumed_buckets"]+=1
        cursor=next_cursor
        side={"sell":1,"buy":-1}[payload["side"].lower()]
        if side==position:
            stage_counts["same_side_ignored"]+=1
            last_observed=t
            continue
        assert int(payload["local_timestamp"])>last_observed
        last_observed=t
        order_side="buy" if side>0 else "sell"
        cquote,ct=at(quote,t)
        cprice,csize=depth(cquote,order_side)
        ot=t+(process_ms*1000 if position else 0)
        oquote,oq=at(quote,ot)
        oprice,osize=depth(oquote,order_side)
        required=QTY*2 if position and (ct==oq or cprice==oprice) else QTY
        if (position and csize<QTY) or osize<required:
            status_counts["insufficient_displayed_size"]=status_counts.get("insufficient_displayed_size",0)+1
            # Preserve absence of witnessed fills. The closed cohort is unknown;
            # stop at this branch rather than reusing the assumed position.
            break
        print_o=signed(tape,ot,oprice,order_side,required)
        print_c=signed(tape,t,cprice,order_side,QTY) if position else None
        info={"decision_utc":iso(t),"force_order":payload["side"],"packet_arrival_utc":iso(int(payload["local_timestamp"])),
              "force_event_utc":iso(int(payload["timestamp"])),"superseded_packets":noise,"next_side":side,
              "open_order_timestamp_utc":iso(ot),"open_quote_arrival_utc":iso(oq),"open_price":oprice,
              "open_displayed_contracts":osize,"open_required_contracts":required,
              "native_print_confirmation":print_o}
        if position:
            gross=inverse_position_value(entry["px"],cprice,position,QTY,face)
            fees=(D(1)/entry["px"]+D(1)/cprice)*QTY*face*FEE
            # Actual public settlements are included plus the contemporary one-minute
            # posting window. Market data does not attribute private position timing.
            overlap=[r for r in funding if r["fundingTime"]*1000<=t and r["fundingTime"]*1000+60*US>=entry["at"]]
            cash=None if overlap else D(0)
            net=gross-fees+cash if cash is not None else None
            gross_total+=gross
            fee_total+=fees
            if net is not None:
                closed_eq+=net
                peak=max(peak,closed_eq)
                dd=max(dd,(peak-closed_eq)*100/peak)
            closed.append({"entry_ts_utc":iso(entry["at"]),"exit_ts_utc":iso(t),
                           "long_or_short":position,"contracts":QTY,"entry_price":entry["px"],"exit_price":cprice,
                           "entry_margin_at_20x_in_settlement_asset":QTY*face/entry["px"]/LEV,
                           "gross_settlement_asset":gross,"fees_settlement_asset":fees,"funding_settlement_asset":cash,
                           "funding_window_overlap":overlap,"net_settlement_asset":net,
                           "entry_signed_market_witness":entry["market"],
                           "exit_signed_market_witness":print_c})
            info.update(close_quote_arrival_utc=iso(ct),close_price=cprice,close_displayed_contracts=csize)
        position=side
        fills.append(info)
        entry={"px":oprice,"at":ot,"market":print_o}
    final=None
    if entry:
        residual,lastq=at(quote,LAST)
        rprice,rsize=depth(residual,"sell" if position==1 else "buy")
        final={"signed_contract_qty":position*QTY,"opened_utc":iso(entry["at"]),
               "entry_price":entry["px"],"last_opposing_quote_arrival_utc":iso(lastq),
               "last_opposing_quote":rprice,"last_opposing_displayed_contracts":rsize,
               "marked_gross_settlement_asset":inverse_position_value(entry["px"],rprice,position,QTY,face)}
    unknowns=sum(r["net_settlement_asset"] is None for r in closed)
    nets=[r["net_settlement_asset"] for r in closed if r["net_settlement_asset"] is not None]
    return {"origin_utc":iso(begin),"source_loop_seconds":16,"assumed_helper_close_to_open_ms":process_ms,
            **stage_counts,"counterfactual_reversal_count":len(closed),
            "counterfactual_reversals_supported_by_both_signed_market_witnesses":sum(r["entry_signed_market_witness"] is not None and r["exit_signed_market_witness"] is not None for r in closed),
            "counterfactual_aggregate_gross":gross_total,"counterfactual_two_way_fees":fee_total,
            "counterfactual_fee_only_net":gross_total-fee_total,
            "unresolved_funding_overlaps":unknowns,
            "counterfactual_closed_after_fee_funding":sum(nets,D(0)) if not unknowns else None,
            "counterfactual_closed_win_rate_pct":D(sum(n>0 for n in nets))*100/len(nets) if not unknowns and nets else None,
            "counterfactual_closed_dd_pct_of_explicit_1_coin_account":dd if not unknowns and nets else None,
            "final_open_unsettled":final,"market_decisions":fills,"closed_cohorts":closed,"blocked":status_counts}


def route_matrix(source,fmz):
    for t in ('this.currency.replace("_", "").toLowerCase()','eName+"t@forceOrder"','eName+"@forceOrder"',
              'wss://fstream.binance.com/ws/','FindExchange(asset.asset+"_USD")','if(this.walletBalance==0)',
              'this.streamClient.read(-2)','Unix() - lastRunSecond > tickPeriod','var xbt=true;',
              'if(shortPos)','if(longPos)','qtyValueSequence.split(",")'):
        assert t in source
    assert "xbtApi|false" in source and "orderVolume|3" in source
    rows=[]
    for a in ("BTC","ETH"):
        linear=fmz[a+"_USDT.swap"]["detail"]
        inverse=fmz[a+"_USD.swap"]["detail"]
        assert linear["alias"]==a+"USDT" and linear["marginCurrency"]=="USDT" and linear["volumeMultiple"]==1
        assert inverse["alias"]==a+"USD_PERP" and inverse["marginCurrency"]==a
        for applied in (linear,inverse):
            pair=applied["symbol"].split(".")[0]
            for override in (False,True):
                n=pair.replace("_","").lower()+("" if override else "t")
                rows.append({"fmz_currency":pair,"fmz_alias":applied["alias"],
                  "xbtApi":override,"compiled_subscription":'wss://fstream.binance.com/ws/'+n+'@forceOrder',
                  "raw_current_native_wallet_currency":applied["marginCurrency"],
                  "matches_wallet_asset_lookup":pair==a+"_USD",
                  "emits_admissible_USD_M_symbol":n==a.lower()+"usdt",
                  "emits_published_coin_m_subscription":False})
    return rows


def main():
    stage=json.loads((ROOT/"stage4756r96.json").read_bytes())
    prior=json.loads((PRIOR/"archive-manifest.json").read_bytes())
    part=stage["tardis_ETH"]
    funding=json.loads((ROOT/"official-public-funding.json").read_bytes())
    fmz=json.loads((ROOT/"fmz-product-ids.json").read_bytes())
    for sym,v in fmz.items():
        assert digest(ROOT/f"fmz-{sym}.json")==v["sha256"]
    for sym,v in funding.items():
        assert v["http"]==200
        assert [r["fundingTime"] for r in v["body"]]==[1622505600018,1622534400007]
        assert all(r["symbol"]==sym and r["rateType"]=="Regular" for r in v["body"])
    assert all(v["http"]==404 for v in stage["official_snapshot_exact_date"].values())
    source=PRIOR/"4756.md"
    assert digest(source)=="d6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8"
    sibling=ROOT/"same-author-three-ma.md"
    assert digest(sibling)==stage["same_author_source"]["sha256"]
    assert "$.CloseAmount" not in sibling.read_text(encoding="utf8")
    cases={}
    data_counts={}
    for asset,signal_family in product(("BTC","ETH"),("coin","linear")):
        path=feed(asset,signal_family,"liquidations",prior,part)
        data_counts[asset+"_"+signal_family]={"full_day_liquidations":len(path[0]),
                                             "first_four_minute_liquidations":bisect_right(path[1],LAST)}
        cquote=feed(asset,"coin","quotes",prior,part)
        trades=feed(asset,"coin","trades",prior,part)
        face=D(fmz[asset+"_USD.swap"]["detail"]["volumeMultiple"])
        receipts=funding[asset+"USD_PERP"]["body"]
        for start,lag in product((0,61),(0,25,100)):
            k=f"{asset}_{signal_family}_offset_{start}_delay_{lag}"
            cases[k]=build_scope(path,(cquote,trades),receipts,face,start,lag)
    assert any(x["counterfactual_reversal_count"] for x in cases.values())
    assert all(x["unresolved_funding_overlaps"]==0 for k,x in cases.items() if "_offset_61_" in k)
    assert all(x["final_open_unsettled"] is not None for k,x in cases.items() if x["counterfactual_reversal_count"]>0)
    report={"round":96,"strategy_id":"4756","status":"pending","results":[],
            "coverage":[4756,"Pending · Author wallet and stream incompatibility independently verified",
                        "Two instruments and both signal families cross-verified. Genuine depth and signed prints can price some alternate closed cohorts, but no source-supported original route binds COIN-M liquidation to the authored settlement and no exact native CloseAmount helper is released."],
            "pinned_document_sha256":digest(source),"first_party_fmz_contract_metadata_for_authored_dates":fmz,
            "executable_configuration_matrix":route_matrix(source.read_text(encoding="utf8"),fmz),
            "first_party_dated_funding_by_contract":funding,
            "first_party_sources":{
                "author":"https://www.fmz.com/strategy/323894","profile":"https://www.fmz.com/user/f902dd00393078e5e672b900d4ef3fe4",
                "binance_historical_0_05_pct_coin_taker_fee":"https://www.binance.com/en-NG/support/announcement/detail/18a3602534d744e4966673b953b55257",
                "binance_coin_contract_units":"https://www.binance.com/en-AE/support/faq/detail/85eac2bba0b342819122dc9bd4745e9b",
                "binance_dated_btc_eth_contract_listing":"https://www.binance.com/en/support/announcement/detail/74bd9e4fa5c34c7193f41b46b824a75c",
                "binance_funding_clock":"https://www.binance.com/en-AE/support/faq/detail/360033525031",
                "binance_dapi_funding_documentation":"https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/market-data",
                "date_matched_binance_snapshot_probe":stage["official_snapshot_exact_date"],
                "source_author_sibling_not_a_helper_definition":stage["same_author_source"]},
            "archived_capture_inputs":{"BTC":prior,"ETH":part,"counts":data_counts},
            "market_eligibility_diagnostics":{
                "warm_assumption":"Zero initial position, modeled wallet already synchronized by anchor poll and 1 coin available collateral. Published scope uses USDT symbols; neither the changed inverse alias nor any host substitution is claimed as original execution.",
                "clock_scope":"Public capture receipts. Source HTTP/network operations not timed. Latest packet per strictly greater-than-15-second whole-second poll, newest quote at simulated market action, actual later signed prints within 250 ms only as additional evidence. Coin signal routes are sensitivity controls and cannot be produced by the source's fixed fstream URL.",
                "size_and_fees":"Exactly three Binance inverse contracts each, 20x opening margin, official June 2021 regular taker rate 0.05% per modeled entry/exit, end marked on opposing COIN-M BBO. Detect a possible settlement window within 60 seconds of dated funding receipt. Closed equity drawdown is a diagnostic marked on a declared 1-coin seed; final position left open.",
                "models":cases},
            "remaining_dependency":"A published original matching signal and settlement deployment plus the exact CloseAmount helper, market/order response and cash ledger. Direct tests of misconfigured zero-activity and unscored market witnesses do not establish closed strategy trade count, P&L or drawdown."}
    p=ROOT/NAME
    p.write_text(json.dumps(report,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print("report SHA",digest(p),data_counts)
    for k,c in cases.items():
        if k.endswith("_delay_0"):
            print(k,c["counterfactual_reversal_count"],c["counterfactual_reversals_supported_by_both_signed_market_witnesses"],
                  c["counterfactual_closed_after_fee_funding"],c["blocked"])


if __name__=="__main__":
    with localcontext() as ctx:
        ctx.prec=42
        main()
