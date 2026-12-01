from decimal import Decimal
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json, sys

root=Path(__file__).resolve().parent
read=lambda p: json.loads((root/p).read_bytes())
hashfile=lambda p: sha256((root/p).read_bytes()).hexdigest()
data=read("market-job.json")
stage=read("stage-receipt.json")
template=read("template-symbol-scan.json")
catalog=read("pinned-catalog.json")
native=read("expanded-native-first.json")
assert (root/"expanded-native-first.json").read_bytes()==(root/"expanded-native-repeat.json").read_bytes()
assert catalog["pinned_document_sha256"]==stage["pin_sha256"]
assert set(row["asset"] for row in native)=={"BSV","BTC","ETH"}
assert len(stage["archives"])==18 and template["files_examined"]==5807 and not template["matching_template"]
pulse_lookup={(row["asset"],row["asof"]):row for row in data["cases"]}

def independent_ema(values,period):
    d=Decimal
    data=[d(str(x)) for x in values]
    ema=[None]*(period-1)
    avg=sum(data[:period])/period
    ema.append(avg)
    for close in data[period:]:
        avg+=(close-avg)*(d(2)/(period+1))
        ema.append(avg)
    return ema
def check_intents(market):
    expected={}
    for maturity,leg in market["contracts"].items():
        bars=leg["bars"]
        values=[c["Close"] for c in bars]
        short,long=independent_ema(values,7),independent_ema(values,30)
        if short[-2]>long[-2] and short[-3]<=long[-3]:
            expected[maturity]="buy"
        if short[-2]<long[-2] and short[-3]>=long[-3]:
            expected[maturity]="sell"
        assert leg["depth"]["receive_us"]<=market["asof_us"]
        assert bars[-1]["Time"]<market["asof_us"]//1000
    return dict(list(expected.items())[:1])

counts={}
seen_intents=[]
atr_checks=0
for a in ("BSV","BTC","ETH"):
    rows=[row for row in native if row["asset"]==a]
    plain=[row for row in rows if not row["scope_alias_bsv"]]
    alias=[row for row in rows if row["scope_alias_bsv"]]
    for row in rows:
        market=pulse_lookup[(a,row["asof"])]
        if a!="BSV" and not row["scope_alias_bsv"]:
            assert row["rejected"] and "account_rights" in row["rejected"][0] and not row["requests"]
            assert row["statuses"]==0 and not row["writes"]
        else:
            expected=check_intents(market)
            actual={i["leg"]:i["side"] for i in row["requests"]}
            assert expected==actual,(a,row["asof"],expected,actual)
            assert len(row["stop_n"])==3 and row["stop_n"][0]==row["stop_n"][2],(a,row["asof"],row["stop_n"])
            atr_checks+=1
            assert row["statuses"]==1 and len(row["writes"])==3 and not row["rejected"]
            balanced=Decimal(".1")*Decimal("1.25")
            avgprice=sum(Decimal(str(level[0]["Price"])) for d in market["contracts"].values()
                       for level in (d["depth"]["Bids"],d["depth"]["Asks"]))/6
            for i in row["requests"]:
                if a=="BSV":
                    assert abs(Decimal(str(i["qty"]))-avgprice*balanced/10)<Decimal("1e-12")
                else:
                    assert i["missing_deployment_size"] and i["qty"] is None
                seen_intents.append({"asset":a,"asof":row["asof"],"interval_alias_control":row["scope_alias_bsv"],
                                     "market":row["markets"][i["leg"]],**i})
    counts[a]={"valid_market_pulses":len(plain),
               "account_scope_rejections":sum(bool(row["rejected"]) for row in plain),
               "unscored_requests":sum(len(row["requests"]) for row in rows),
               "alias_only_count":len(alias)}
assert sum(x["unscored_requests"] for x in counts.values())==len(seen_intents)
reason=("Published BSV-only contract-sizing and account fields, missing execution helpers, and native archived diagnostics "
        "prevent an original BTC/ETH lifecycle. 2020-06-01 weekly/next-week/quarter market archives are present, "
        "and the unchanged program and contemporaneous FMZ EMA implementation ran offline against that input. "
        "BTC/ETH win rate, P&L and drawdown remain unmeasured.")
report={
    "coverage":[[342,"Pending - published BSV deployment and missing execution template",reason]],
    "results":[],
    "metrics":{key:None for key in ("completedTrades","winRate","grossPnl","netPnl","maxDrawdown")},
    "source":catalog,
    "publisher_url":"https://www.fmz.com/strategy/203272",
    "publisher_public_profile":"https://www.fmz.com/user/2ce5bc56eb9d4182b7db23f6c3c93064",
    "publisher_has_one_public_strategy":True,
    "publisher_public_simulator_comment":"A user reports legacy account.Info.info absence in FMZ simulation.",
    "dated_market_archive_docs":"https://docs.tardis.dev/historical-data-details/okex-futures",
    "fmz_original_indicator":"https://www.fmz.com/bbs-topic/409",
    "observations":{
        "date_utc":"2020-06-01",
        "contract_selection":"200605 this_week, 200612 next_week, 200626 quarter under each BTC, ETH and BSV prefix",
        "pricing_data":"USD quoted inverse futures trades and BBO. Trade aggregation uses exchange timestamps and only messages already received by the decision time.",
        "samples":"Settled 15m history plus an actual in-progress bar at each +3/+30/+90s diagnostic pulse. Require 61 bars on all three legs and latest valid BBO local receive within 3 s. Earlier day data used as warmup.",
        "validation":"Compared native unmodified EMA cross requests to independently computed Decimal EMA7 and EMA30 with seeded averages and matched original limit price choice. The original ordered if/else-if permits only one open or exit per poll, prioritizing this_week ahead of next_week and quarter.",
        "setup":"Source decision code unchanged. Offline diagnostic placeholders implement no order fills or venue mutation. The legacy BSV account values are structural stand-ins for exercising this program.",
        "tests":"Native BTC and ETH accounts expose their own coin. A separate deliberate BSV account alias allows the authored sizing line to execute for non-BSV symbols, and its unresolved coin key is recorded.",
        "strategy_scope":"Hardcoded BSV account target and a single BSV key in all five published configuration tables, zero published argument overrides. BTC/ETH are input diagnostics.",
    },
    "archival_evidence":stage,
    "same_day_native":{
        "primary_and_repeat_sha256":hashfile("expanded-native-first.json"),
        "validated_scope_counts":counts,"captured_unscored_requests":seen_intents,
        "quarter_stop_prints_equal_first_week_reference":atr_checks,
    },
    "template_search":{
        "tested_declared_names": ["set_params","retry_get_account","get_exchange_id","perform_limited_order"],
        "matched_entries":template["defining_candidates"],"upstream_markdown_documents_scanned":template["files_examined"],
        "related_different_template":"https://www.fmz.com/strategy/203258 documents OpenLong under a different publisher, and does not establish these four functions.",
        "previous_recovered_clock_report_sha256":sha256(Path(sys.argv[1]).read_bytes()).hexdigest(),
    },
    "btc_eth_disposition_candidate":{
        "eligible_for_original_public_deployment":False,
        "remaining_for_exact_BSV_scoring":"Recover the author execution template body for the original legacy account host and confirm archived order/settlement rules.",
        "remaining_for_BTC_ETH_scoring":"Find author-supplied BTC/ETH compatibility maps and account target variant or explicitly authorize an adaptation as separate scope.",
    },
    "scripts":{name:hashfile(name) for name in ("stage_market.py","audit.cjs","helpers.py")},
}
out=root/"fmz-native-round66-342-ema-three-expiry-scope.json"
out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
assert read(out.name)["metrics"]["winRate"] is None
print(counts)
print(out.name,hashfile(out.name))
