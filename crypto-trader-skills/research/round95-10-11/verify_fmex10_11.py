from pathlib import Path
from hashlib import sha256
from decimal import Decimal as D
from datetime import UTC, datetime
from collections import Counter
import json
import re

from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
DOC_URL="https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html"
ARTICLE="https://cppalliance.org/newsmedia/news/richards-september-update/"
NAME="fmz-native-round96-10-11-fmex-ticker-and-settlement.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(n):
    return json.loads((ROOT/n).read_bytes())


def api_docs():
    p=ROOT/"official-fmex-doc-2020.html"
    h=digest(p)
    assert h=="f2b82fad3eb9f0d40811008d6d72d37efcafd92eaa48f8388cb1329d631510ca"
    soup=BeautifulSoup(p.read_bytes(),"html.parser")
    text=soup.get_text(" ",strip=True)
    assert soup.title.get_text()=="FMex API Documentation"
    volume_keys=("最新成交价","最近一笔成交的成交量","最大买一价","最大买一量","最小卖一价","最小卖一量",
                 "24小时前成交价","24小时内最高价","24小时内最低价","24小时合约成交张数","24小时合约成交BTC数量")
    start=text.index("ticker 列表对应字段含义说明")
    end=text.index("获取 所有交易对的ticker 数据",start)
    section=text[start:end]
    assert sorted(volume_keys,key=section.index)==list(volume_keys)
    assert "公开部分只能获取最近一段时间的行情" in text and "如果有需要获取全量或者历史行情" in text
    assert "GET /v3/broker/auth/contracts/positions" in text
    assert "/v3/broker/auth/contracts/trade_volumes" in text
    assert "/v3/broker/auth/contracts/user_fees" in text
    start=text.index("/v3/contracts/orders/<order_id>/matches")
    end=text.index("分页查询合约每日交易量",start)
    snippet=text[start:end]
    for x in ("'taker': False","'price': 13403.0","'quantity': 994.0","'fee': -1.8540625233156e-05",
              "'created_at': 1566275534853"):
        assert x in snippet
    maker=D("-.00025")
    fee=D("-1.8540625233156e-05")
    m=D("994")
    px=D("13403")
    ratio=fee*px/m
    expected=m/px*maker
    assert abs(expected-fee)<D("1e-18")
    return {"issuer_document_archive":DOC_URL,"sha256":h,"title":soup.title.get_text(),
            "documented_public_history":"The public API delivers recent market data. The documentation refers customers to venue support for a full series or historical data.",
            "ticker_field_mapping":{"0":"last trade price","1":"last trade contracts","2":"best bid","3":"best bid quantity",
                                    "4":"best ask","5":"best ask quantity","9":"rolling 24-hour contracts","10":"rolling 24-hour BTC amount"},
            "exchange_order_matching":"/v3/contracts/orders/<order_id>/matches",
            "positions":"/v3/broker/auth/contracts/positions",
            "daily_volume":"/v3/broker/auth/contracts/trade_volumes","daily_fee":"/v3/broker/auth/contracts/user_fees",
            "official_documentation_example_unattributed":{
                "observed_taker_false":True,"sample_qty_contracts":m,"sample_inverse_price":px,
                "posted_fee_btc":fee,"inverse_rate_recomputed_ratio":ratio,"example_signed_maker_rate_ratio":maker,
                "apparent_utc_timestamp":datetime.fromtimestamp(1566275534.853,UTC).isoformat(),
                "evidentiary_boundary":"The example demonstrates fee units and sign. It does not attest general rates, live production fills or eligibility for either strategy."}}


def market_controls(fixture,results):
    traces={}
    for i,rows in enumerate(fixture["sessions"]):
        q=[tuple(map(D,row)) for row in rows]
        prices=[x[0] for x in q]
        checkpoints=[]
        for a,b in zip(q,q[1:]):
            dq=b[9]-a[9]
            db=b[10]-a[10]
            expected=dq/b[0]
            err=db-expected
            assert dq>=b[1] and abs(err)<D("8e-12")
            checkpoints.append({"last_price_usd":b[0],"last_published_contract_qty":b[1],
                                "rolling_contracts_delta":dq,"rolling_btc_delta":db,
                                "same_price_fit_btc":expected,"rounding_residual_btc":err})
        trace={}
        for ident in ("10","11"):
            model=results[ident]["observed_market_inputs"][i]
            assert model["records"]==len(q)
            m=model["seeded_order_intents"]
            for order in m:
                # No posted level is crossed by any displayed last trade in its clip.
                assert order["type"]=="LIMIT" and order["post_only"]
                assert (D(order["price"])<min(prices) if order["direction"]=="LONG" else D(order["price"])>max(prices))
                quote=q[order["sample"]-1]
                assert (D(order["price"])<quote[2] if order["direction"]=="LONG" else D(order["price"])>quote[4])
            trace[ident]={"seeded_near_and_imbalance_limit_count":len(m),
                          "flat_imbalance_limit_count":len(model["flat_order_intents"]),
                          "all_order_calls":["POST /v3/contracts/orders"],
                          "seeded_post_only_contracts_by_direction":dict(Counter(
                              {d:sum(o["quantity"] for o in m if o["direction"]==d) for d in ("LONG","SHORT")})),
                          "recorded_last_price_at_a_posted_level":0,
                          "seeded_intent_price_spans":{d:[min(o["price"] for o in m if o["direction"]==d),
                                                           max(o["price"] for o in m if o["direction"]==d)] for d in ("LONG","SHORT")}}
        traces[i+1]={"rows":len(q),"printed_last_price_range_usd":[min(prices),max(prices)],
                     "rolling_volume_changes":checkpoints,
                     "public_source_last_prices":prices,
                     "checked_posted_limit_intent":trace}
    assert sum(len(v["rolling_volume_changes"]) for v in traces.values())==8
    return traces


def main():
    docs=api_docs()
    fixture=load("fixtures10-11.json")
    runtime=load("runtime10-11.json")
    prospects={}
    for id,d in fixture["docs"].items():
        source=(ROOT/(id+"-exact.js")).read_text(encoding="utf8")
        assert len(re.findall(r"\bgetMatches\s*\(",source))==1
        assert len(re.findall(r"\bgetAccounts\s*\(",source))==1
        assert not re.search(r"\bLogProfit\s*\(",source)
        assert source.rsplit("function onexit",1)[-1].count("cancelAllOrder()")==1
        assert "https://www.fmz.com/strategy/" + ("178417" if id=="10" else "178347") in (ROOT/(id+".md")).read_text(encoding="utf8")
        prospects[id]=d|{
            "publisher":"https://www.fmz.com/strategy/" + ("178417" if id=="10" else "178347"),
            "startup_position_rule":"Author describes manual predecessor position 1–1000 USD face, directional; recorded actual position and entry price absent.",
            "ranking_vs_near_book":"Normal near-book ladder operates inside a position loop; source retains separate top-size imbalance ladder when flat.",
            "shutdown":"Cancels working orders. The code does not flatten positions at shutdown.",
            "matches_reader_defined_but_unused":True,
            "accounts_reader_defined_but_unused":True,
            "does_not_emit_log_profit_or_reward_credit":True,
            "controls":runtime[id]["source_boundary_control_separate_hypothetical_data"]}
    r={"round":96,"status":"pending","strategy_ids":[10,11],
      "coverage":[[n,"Pending · archived official FMEX API and representative ladder intents verified",
                   "Venue-authored schemas and 11 genuine BTCUSD_P top-of-book snapshots support observed price and order-intent checks. Manual seed price, precise poll timestamps, order execution, cost/funding and creditor credit remain unverified."] for n in (10,11)],
      "results":[],"metrics":{"win_rate":"Unmeasured","gross_pnl":"Unmeasured","net_pnl":"Unmeasured","drawdown":"Unmeasured"},
      "strategies":prospects,"dated_issuer_api_and_fee_evidence":docs,
      "public_history_checks":load("fmex-public-history-probes.json"),
      "sources":{"observed_FMEX_ticker_capture":ARTICLE,"capture_publication_date":"2020-09-30",
                 "archive_replayed_rows_sha256":fixture["article_sha256"],"mirror_sha256":fixture["mirror_sha256"],
                 "FMEX_sustainable_mining_2019":"https://medium.com/@FCoinOfficial/zhang-jians-comprehensive-interpretation-about-the-first-appearance-of-fmex-contract-exchange-by-9cd633d760b4",
                 "debt_release_2020":"https://www.fmz.com/digest-topic/5834"},
      "frozen_artifact_reproduction_sha256":{n:digest(ROOT/n) for n in
            ("fixtures10-11.json","runtime10-11.json","replay_fmex10_11.cjs","stage_fmex10_11.py")},
      "observed_market_clips":{"clock":"11 public ticker rows, 3 separately reported sessions; no raw time or request IDs. The replay uses fixed 3-second synthetic polls and isolated single-symbol state. The modeled position does not establish a historical bot submission.",
                                "clip_results":market_controls(fixture,runtime),
                                "precision":"Rolling volume deltas agree with the documented 1 USD face inverse convention at the displayed last price. One rolling volume transition is 2 contracts with last trade only 1, so ticker samples are not complete prints.",
                                "causal_scope":"All intent prices are away from every public last price in their respective clip. The wider unseen path can differ. No accepted order or strategy fill is inferred."},
      "debt_release_caveat":"2019 sustainable-mining FMEX token terms and later creditor debt credits use separate rules, with neither wallet payout attributable here.",
      "required_next_evidence":"Exact BTCUSD_P timestamped ticker/depth and signed fills including manual starting inventory, native maker/taker and funding amounts, FMEX creditor rank/credit timestamps and effective cohort eligibility and realized BTC posting. Need attributable orders/cancels and a completed inventory cohort before scoring."}
    p=ROOT/NAME
    p.write_text(json.dumps(r,indent=2,default=str)+"\n",encoding="utf8",newline="\n")
    print(digest(p))
    for k,v in r["observed_market_clips"]["clip_results"].items():
        print(k,v["rows"],[(a,x["seeded_near_and_imbalance_limit_count"],x["flat_imbalance_limit_count"]) for a,x in v["checked_posted_limit_intent"].items()])
    print(docs["official_documentation_example_unattributed"])


if __name__=="__main__":
    main()
