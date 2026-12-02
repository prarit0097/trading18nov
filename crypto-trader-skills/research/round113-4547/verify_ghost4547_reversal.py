"""Replay the exact #4547 AXS entry, reversal and rotation against displayed native books."""
from argparse import ArgumentParser
import csv
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS

DAY = 1654041600000
SCAN = 15_000
ROUTE = 40
FEE = D("0.0004")
BANK = D(1000)
OLD_REPORT = "e4a18e59b83e60b381d3077c9032103cf90a24c6b242b008da56497064cc897a"
RANKS = "4eb556c56bd733b360a0dc8dfa476c4f0fecc0766c21665c11498ed157de4a3a"
SLICES = "d9d10723dd41a9edd0326022f406b3375c477ea004fd74ab14647772e35d3b2b"
ROTATION = "93baa3e722cc3269fa9d5d963f161e089834e4ff6f93e7f03adc7c4aaf1cf87f"
RULES = "9668cb8fe6f7d12ef684783a48f61aeb1a370f856a2955ae95ac6cb12a82b866"


def checked(path, expected):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected, path.name
    return raw


def native_slices(folder, prior, old):
    new_manifest = json.loads(checked(folder/"axs-continuity-00-01-through-00-29.json", SLICES))
    assert [(r["offset"], r["minutes"]) for r in new_manifest] == [(1,10),(11,10),(21,9)]
    events = old.read_native(prior, 0)
    size_of_mid = 0
    for item in new_manifest:
        blob = checked(folder/item["file"], item["sha256"])
        assert len(blob) == item["bytes"]
        for line in blob.splitlines():
            assert line, "Provider marks capture disconnects with empty rows"
            date, data = line.decode().split(" ", 1)
            packet = json.loads(data)
            market, kind = packet["stream"].split("@", 1)
            assert market == "axsusdt" and kind == "depth@0ms"
            clock = old.milliseconds(date)
            assert (DAY + item["offset"]*60_000)*1000 <= clock < (DAY+(item["offset"]+item["minutes"])*60_000)*1000
            events.append((clock, kind, packet["data"]))
            size_of_mid += 1
    events += old.read_native(prior,30)
    assert all(a[0] <= b[0] for a,b in zip(events,events[1:]))
    checked(prior/"tardis-axsusdt-20220601-minute090.jsonl", ROTATION)
    old.NATIVE_HASH[90] = ROTATION
    return events, old.read_native(prior,90), new_manifest, size_of_mid


def bbo_at(events, minute_anchor, now):
    quotes = [(stamp, payload) for stamp, kind, payload in events if kind == "bookTicker"
              and stamp >= (DAY + 60_000 * minute_anchor)*1000]
    collector = max(((stamp, row) for stamp,row in quotes if stamp<=now*1000 and row["T"]<=now),
                    key=lambda pair:pair[1]["u"])
    native = max(((stamp, row) for stamp,row in quotes if row["T"]<=now),
                 key=lambda pair:pair[1]["u"])
    assert (collector[1]["b"],collector[1]["a"]) == (native[1]["b"],native[1]["a"])
    def digest_fields(receipt):
        stamp, q = receipt
        return {"update_id":q["u"], "received_us":stamp, "exchange_ms":q["T"], "bid": D(q["b"]),
                "bid_size":D(q["B"]), "ask":D(q["a"]), "ask_size":D(q["A"])}
    return {"collector_clock":digest_fields(collector),"exchange_clock":digest_fields(native)}


def mark_drawdown(points):
    peak = points[0][1]
    worst_abs, worst_fraction = D(0), D(0)
    worst_peak, worst_trough = points[0][0], points[0][0]
    peak_clock = points[0][0]
    for clock,equity in points:
        if equity>peak:
            peak,peak_clock = equity,clock
        loss=peak-equity
        if loss>0 and loss/peak>worst_fraction:
            worst_abs,worst_fraction,worst_peak,worst_trough=loss,loss/peak,peak_clock,clock
    return {"sampled_drawdown_usdt":worst_abs,"sampled_drawdown_fraction":worst_fraction,
            "peak_ms":worst_peak,"trough_ms":worst_trough}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--repo",required=True,type=Path)
    parser.add_argument("--research-root",required=True,type=Path)
    args=parser.parse_args()
    folder=Path(__file__).resolve().parent
    prior=args.research_root/"round112/ghost4547"
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(prior))
    sys.path.insert(0,str(args.repo/"research/round75-ghost4547"))
    import verify_ghost4547_native_book as old
    import verify_ghost4547 as exact
    previous=json.loads(checked(prior/"fmz-native-round112-4547-axs-depth-and-june14-access.json",OLD_REPORT))
    ranks=json.loads(checked(prior/"june1-exact-selector.json",RANKS))
    issuer=json.loads(checked(args.research_root/"round112/axs4547-issuer/round112-4547-issuer-math.json", RULES))
    first,second,third,*later,rotation=ranks[:7]
    assert [r["symbol"] for r in (first,second,third,*later)] == ["AXS_USDT"]*6
    assert rotation["symbol"]=="SUSHI_USDT"
    assert [r["close"] for r in (first,second,third)] == [23.69,23.8,23.1]
    assert all(entry["side"]==1 for entry in ranks[:7])
    b0=DAY+SCAN
    r0=DAY+30*60_000+SCAN
    r1=DAY+90*60_000+SCAN
    open_asks,_,open_chain=old.book_at(old.read_native(prior,0),b0)
    events,rotation_feed,manifest,mid= native_slices(folder,prior,old)
    reversal_asks,_,short_chain=old.book_at(events,r0+ROUTE)
    assert short_chain["applied_native_depth_updates"]==46_193
    assert all(x[0] >= 0 for x in open_asks+reversal_asks)
    quotes={
        b0: bbo_at(events,0,b0+ROUTE),
        r0: bbo_at(events,30,r0+ROUTE),
        r0+ROUTE: bbo_at(events,30,r0+2*ROUTE),
        r1: bbo_at(rotation_feed,90,r1+ROUTE),
    }
    rules=issuer["dated_rules"]
    assert len(rules)==2 and rules[0]["filters"]==rules[1]["filters"]
    assert rules[0]["server_time_ms"] < DAY < rules[1]["server_time_ms"]
    market_lot=rules[0]["filters"]["MARKET_LOT_SIZE"]
    tick=D(rules[0]["filters"]["PRICE_FILTER"]["tickSize"])
    min_notional=D(rules[0]["filters"]["MIN_NOTIONAL"]["notional"])
    assert (D(market_lot["minQty"]),D(market_lot["stepSize"]),D(market_lot["maxQty"]),tick,min_notional)==(
        D(1),D(1),D(8000),D("0.01"),D(5))

    base=args.research_root/"round75/ghost4547/reproducibility"
    codes,defaults=exact.validate_source(base)
    modules,_,state,_=exact.runtime(codes,defaults)
    service=modules[4548]
    established=json.loads(checked(base/"binance-archive-manifest.json",exact.ARCHIVE_SHA))
    bars=list(exact.csv_rows(base,"AXSUSDT-15m-2022-06.zip",established["AXSUSDT-15m-2022-06.zip"]["sha256"]))
    long_high=max(D(row[2]) for row in bars if DAY<=int(row[0])<=r0)
    short_low=min(D(row[3]) for row in bars if DAY+30*60_000<=int(row[0])<=r1)
    assert long_high == D("23.88") and short_low == D("22.52")

    class RotationReached(Exception):
        pass

    class Adapter:
        now=b0
        quantity=D(0)
        wallet=BANK
        basis=D(0)
        check_ticker=None

        def __init__(self):
            self.orders=[]
            self.size_polls=[]
            self.candidate=first

        def SetCurrency(self,symbol):
            if symbol=="SUSHI_USDT":
                assert self.quantity==0 and len(self.orders)==4
                raise RotationReached
            assert symbol=="AXS_USDT"

        def SetMarginLevel(self,leverage):
            assert leverage==defaults["leverage"]==1

        def SetDirection(self,direction):
            self.direction=direction

        def GetDepth(self):
            asks=open_asks if self.now==b0 else reversal_asks
            assert self.quantity==0 and self.now in (b0,r0+ROUTE)
            self.size_polls.append({"poll_ms":self.now,"numeric_ask_levels":len(asks),
                                    "wallet_before_order":self.wallet,"best_ask":asks[0]})
            return {"Asks":[{"Price":json.loads(format(px.normalize(),"f")),
                             "Amount":json.loads(format(qty.normalize(),"f"))} for px,qty in asks]}

        def GetTicker(self):
            if self.check_ticker is not None:
                return NS(Last=float(self.check_ticker),Buy=None,Sell=None)
            events_at_clock=events if self.now<r1 else rotation_feed
            observations=[(capture,row) for capture,kind,row in events_at_clock
                          if kind=="trade" and capture<=self.now*1000 and row["T"]<=self.now]
            price=D(observations[-1][1]["p"]) if observations else D(str(self.candidate["close"]))
            return NS(Last=float(price),Buy=None,Sell=None)

        def GetPosition(self):
            if not self.quantity:return []
            direction="LONG" if self.quantity>0 else "SHORT"
            return [NS(Info=NS(entryPrice=str(self.basis),markPrice=str(self.basis),
                              leverage="1",liquidationPrice="0",marginType="cross",positionAmt=str(self.quantity),
                              symbol="AXSUSDT",unRealizedProfit="0",positionSide=direction))]

        def GetAccount(self):
            assert self.quantity==0
            def asset(name,balance):
                return dict(asset=name,walletBalance=str(balance),marginBalance=str(balance),
                            positionInitialMargin="0",openOrderInitialMargin="0",availableBalance=str(balance))
            return NS(Info=NS(assets=[asset("USDT",self.wallet),asset("BUSD",0)]))

        def Buy(self,price,amount,message):
            assert self.direction in ("buy","closesell")
            return self.book_order(price,D(str(amount)))

        def Sell(self,price,amount,message):
            assert self.direction in ("sell","closebuy")
            return self.book_order(price,D(str(amount)))

        def book_order(self,price,amount):
            assert price==-1 and self.now in quotes
            assert D(1)<=amount<=D(8000) and amount%1==0
            expected=("buy","closebuy","sell","closesell")[len(self.orders)]
            assert self.direction==expected
            is_buy=expected in ("buy","closesell")
            side="ask" if is_buy else "bid"
            bbo=quotes[self.now]
            shelf=min(row[side+"_size"] for row in bbo.values())
            price=bbo["exchange_clock"][side]
            assert amount<=shelf and price%tick==0 and price*amount>=min_notional
            realized=D(0)
            if expected.startswith("close"):
                assert amount==abs(self.quantity) and (self.quantity<0)==is_buy
                realized=(price-self.basis)*self.quantity
                self.quantity=D(0)
                self.basis=D(0)
            else:
                assert self.quantity==0 and price*amount<=self.wallet
                self.quantity=amount if is_buy else -amount
                self.basis=price
            fee=price*amount*FEE
            self.wallet+=realized-fee
            self.orders.append({"direction":expected,"submitted_ms":self.now,"arrival_ms":self.now+ROUTE,
                                "conditional_price":price,"conditional_base_quantity":amount,"minimum_displayed_size":shelf,
                                "fee_usdt":fee,"realized_usdt_before_fees":realized,"wallet_after":self.wallet,
                                "position_after_axs":self.quantity,"native_bbo":bbo,
                                "amount_places":state["num"],"price_places":state["num2"]})
            self.now+=ROUTE
            return len(self.orders)

    adapter=Adapter()
    for module in modules.values():
        module.update(exchange=adapter,exchanges=[adapter,adapter],LogProfit=lambda *_:None)
    state.update(defaults,isUpdate=1,totalRevenue=0)

    def run_decision(pick):
        adapter.candidate=pick
        adapter.now=pick["bar_open_ms"]+900_000+SCAN
        state.update(isUpdate=1,symbolRecord=pick)
        service["FirstSignalService"]()

    run_decision(first)
    run_decision(second)
    assert state["initPrice"]==23.69 and state["initSide"]==1 and len(adapter.orders)==1
    adapter.check_ticker=long_high
    service["StopSurplusService"]()
    assert service["FLAGE"]==0 and len(adapter.orders)==1
    adapter.check_ticker=None
    run_decision(third)
    assert state["initPrice"]==23.69 and state["initSide"]==0 and len(adapter.orders)==3
    for item in later:
        run_decision(item)
        assert state["initPrice"]==23.69 and state["initSide"]==0 and len(adapter.orders)==3
    adapter.check_ticker=short_low
    service["StopSurplusService"]()
    assert service["FLAGE"]==0 and len(adapter.orders)==3
    adapter.check_ticker=None
    try:
        run_decision(rotation)
    except RotationReached:
        pass
    else:
        raise AssertionError("Expected source rotation after the AXS short cover")
    long_open,long_close,short_open,short_close=adapter.orders
    assert [x["conditional_base_quantity"] for x in adapter.orders]==[20,20,21,21]
    assert [x["amount_places"] for x in adapter.orders]==[0,0,0,0]
    assert [x["price_places"] for x in adapter.orders]==[2,2,2,2]
    assert [x["conditional_price"] for x in adapter.orders]==list(map(D,("23.86","22.99","22.99","22.76")))
    assert [x["position_after_axs"] for x in adapter.orders]==[20,0,-21,0]
    assert long_close["wallet_after"]==D(previous["conditional_axs_long_close"]["end_equity_usdt"])
    assert short_open["submitted_ms"]==long_close["arrival_ms"]
    assert adapter.size_polls[1]["wallet_before_order"]==long_close["wallet_after"]

    mbase="AXSUSDT-1m-2022-06-01.zip"
    marks,mhash=old.signed_rows(prior,mbase+".mark",mbase+".mark.CHECKSUM",mbase)
    fbase="AXSUSDT-fundingRate-2022-06.zip"
    funding,fhash=old.signed_rows(prior,fbase,fbase+".CHECKSUM",fbase)
    funding_times=sorted(int(row[0]) for row in funding)
    assert not any(long_open["arrival_ms"]<=clock<=short_close["arrival_ms"] for clock in funding_times)
    before_funding=max(clock for clock in funding_times if clock<long_open["arrival_ms"])
    after_funding=min(clock for clock in funding_times if clock>short_close["arrival_ms"])

    def marked(opening,closing):
        selected=[row for row in marks if opening["arrival_ms"]<=int(row[0]) and int(row[6])+1<closing["arrival_ms"]]
        position=opening["position_after_axs"]
        price=opening["conditional_price"]
        timeline=[(opening["arrival_ms"],opening["wallet_after"])]
        timeline+=[(int(row[6])+1,opening["wallet_after"]+(D(row[4])-price)*position) for row in selected]
        timeline.append((closing["arrival_ms"],closing["wallet_after"]))
        return timeline,len(selected)

    long_seq,long_count=marked(long_open,long_close)
    short_seq,short_count=marked(short_open,short_close)
    assert (long_count,short_count)==(29,59)
    short_net=short_close["wallet_after"]-long_close["wallet_after"]
    combined_net=short_close["wallet_after"]-BANK
    assert short_net==D("4.44570") and combined_net==D("-13.32910")
    assert short_close["wallet_after"]==D("986.67090")

    report={
        "strategy_id":4547,
        "coverage":[[4547,"Pending · native June quotes bracket both modeled AXS closes",
                    "Exact source rotated through one AXS long and one short against dated native displayed prices. The AXS position returned to zero in the scenario. Historical FMZ configuration, actual admission and account results remain unverified. All eligible free first-day markets in the exact 51-pair vintage were previously audited without a BTC or ETH selection."]],
        "results":[],
        "source_revision":exact.REV,
        "source_defaults":defaults,
        "prior_long_receipt_sha256":OLD_REPORT,
        "prior_signed_rank_sha256":RANKS,
        "btc_eth_free_cohort_boundary":{
            "full_basket_first_month_days_already_audited":["2022-04-01","2022-05-01","2022-06-01"],
            "qualifying_btc_eth_ranks":0,
            "ape_launch":"https://www.binance.com/lo-LA/support/announcement/detail/bb98f3f2625143fc9d5d98c3aae55b1a",
            "sc_settlement":"https://www.binance.com/en/support/announcement/detail/6ce355dedc5d438abde7b5dc99b3a56d",
            "public_first_day_policy":"https://docs.tardis.dev/api/http-api-reference",
            "round105_report_sha256":"1287d3e4892b89d8fff554fb732a5488235a77eba7321cb4db8d62e492f890ba",
            "scope":"No fresh first-of-month date exists in the documented overlap of the unchanged 51-symbol vintage. No repeated June 14 access probe.",
        },
        "new_depth_slice_manifest_sha256":SLICES,
        "new_depth_slices":manifest,
        "additional_native_depth_updates_in_29_minutes":mid,
        "rotation_minute_reused_receipt_sha256":ROTATION,
        "issuer_historical_filter_receipt_sha256":RULES,
        "issuer_historical_filter_urls":[row["url"] for row in rules],
        "independent_filter_check":"20 and 21 AXS are within the bracketed integer market lot, and each displayed crossing price and notional satisfy the quoted precision and threshold.",
        "clock":{"candle_interval_ms":900_000,"scan_after_candle_completion_ms":SCAN,"route_ms":ROUTE,
                 "local_order_simulated_ack":"The simulated state updates at venue arrival, with no extra return delay. The short sizing poll and submit occur after the previous close is processed by the fixture and the short market arrival 40 ms later.",
                 "scope":"Causal same prices on observer and exchange clocks. Each order uses the smaller displayed size on those clocks. A positive size is a conditional marketability check."},
        "selector_decisions":ranks[:7],
        "initial_and_reversal_depth_polls":adapter.size_polls,
        "initial_depth_continuity":open_chain,
        "reversal_depth_continuity":short_chain,
        "take_profit_filter":{"long_upper_bound":long_high,"short_lower_bound":short_low,
                              "profit_threshold_fraction":D(str(defaults["stopSurplus"]))/100,
                              "long_take_profit_trigger_at_or_above":D("23.86")*D("1.03"),
                              "short_take_profit_trigger_at_or_below":D("22.99")*D("0.97"),
                              "scope":"Signed 15-minute trade highs and lows enclose every held minute. Exact callback did not trigger at the most favorable bound for each position."},
        "marketable_order_witnesses":adapter.orders,
        "conditional_short":{"position_at_exit_axs":0,"gross_usdt":short_close["realized_usdt_before_fees"],
                             "fees_usdt":short_open["fee_usdt"]+short_close["fee_usdt"],
                             "funding_usdt":0,"net_usdt":short_net,"complete_marks":short_count,
                             **mark_drawdown([(short_open["submitted_ms"],long_close["wallet_after"]),*short_seq])},
        "conditional_combined":{"starting_usdt":BANK,"closing_usdt":short_close["wallet_after"],"net_usdt":combined_net,
                                "terminal_axs_quantity":adapter.quantity,"whole_strategy_ends_here":False,
                                "complete_marks":long_count+short_count,
                                **mark_drawdown([(long_open["submitted_ms"],BANK),*long_seq,*short_seq])},
        "signed_independent_sources":{"mark_sha256":mhash,"funding_sha256":fhash,
                                     "funding_event_before_ms":before_funding,"funding_event_after_ms":after_funding,
                                     "market_archive":"https://github.com/binance/binance-public-data",
                                     "native_docs":"https://docs.tardis.dev/historical-data-details/binance-futures",
                                     "fee_table":"https://www.binance.com/en/support/announcement/detail/88ee9834fef947de96e01b77e888414e"},
        "limits":["Past books show marketability under modeled times and full fill at the displayed level. No strategy/account/order identifier or actual fills are attributed.",
                  "The explicit starting 1,000 USDT wallet, zero BUSD, retained swap, observed-book normalization, 4bp standard taker fee and latency remain modeling inputs. Sampled drawdown uses completed minute marks and fee-adjusted equity, with intraminute path unmeasured.",
                  "The fixture stops at the exact attempted SUSHI switch after covering AXS, so the terminal strategy portfolio is unknown. The BTC/ETH June 14 path and original FMZ deploy remain pending."],
    }
    payload=(json.dumps(report,indent=2,ensure_ascii=False,default=str)+"\n").encode()
    output=folder/"fmz-native-round113-4547-axs-reversal-close.json"
    output.write_bytes(payload)
    print(output.name,sha256(payload).hexdigest())
    print(json.dumps({"short":report["conditional_short"],"combined":report["conditional_combined"],
                      "short_sizing":adapter.size_polls[1],"gross":short_close["realized_usdt_before_fees"]},
                     indent=2,default=str))


if __name__=="__main__":
    main()
