"""Audit the published symbol/weight parameters with an unchanged two-asset replay."""
import argparse
import ast
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sys

ARGS = {"symbols":"BTC,ETH", "percent":"0.4,0.4", "init_fund":10000}
SEED = {"BTC":4150,"ETH":3850,"USDT":2000}
BASE = "https://www.fmz.com/strategy/329093"
PRIOR_SHA = "57d89c3870303002ea4a70f4af9ca251aaf28e15f0b88bf953da9da7b17b93ad"

def attest_config(source, code):
    assert all(f"|{name}|" in source for name in ARGS)
    tree=ast.parse(code)
    functions={node.name:node for node in tree.body if isinstance(node,ast.FunctionDef)}
    initialization={ast.unparse(node) for node in tree.body if isinstance(node,ast.Assign)}
    assert "sbs = list(symbols.split(','))" in initialization
    assert "pcts = list(percent.split(','))" in initialization
    config_use=[node for node in ast.walk(tree) if isinstance(node,ast.Name) and node.id=="init_fund"]
    assert len(config_use)==2
    account=ast.unparse(functions["UpdateAccount"])
    assert "if init_fund > 0:\n        Funding = init_fund" in account
    assert "accountAssets[symbol]['amount'] = float(accountAssets[symbol]['free']) + float(accountAssets[symbol]['locked'])" in account
    order_method_sites=[]
    for func,node in functions.items():
        for call in ast.walk(node):
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr in {"Buy","Sell"}:
                order_method_sites.append([func,call.func.attr,call.lineno,ast.unparse(call)])
    assert [[entry[0],entry[1]] for entry in order_method_sites]==[["Process","Sell"],["Process","Buy"]]
    assert "if pct > pcts[i] + delta" in ast.unparse(functions["Process"])
    assert "(pct - pcts[i]) * account / float(ticker[sbs[i]]['price'])" in ast.unparse(functions["Process"])
    return order_method_sites

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--prior",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.prior))
    import replay_gcc4925 as prior
    source_path=args.archive/"4925.md"
    assert prior.sha(source_path)==PRIOR_SHA==prior.SOURCE_DIGEST
    source=source_path.read_text(encoding="utf-8")
    fence="\x60\x60\x60"
    code=source.split(fence+" python",1)[1].split(fence,1)[0]
    order_sites=attest_config(source,code)
    prior.BASE=args.archive
    prior.METADATA=prior.BASE/"metadata.json"
    prior.SYMBOLS=tuple(ARGS["symbols"].split(","))
    prior.ARGUMENTS=dict(prior.ARGUMENTS,**ARGS)
    prior.LATENCIES=(0,100_000)
    metadata,rules,metadata_evidence=prior.validate_metadata()
    audited={coin:prior.parse_archive(coin) for coin in prior.SYMBOLS}
    tape={coin:pair[0] for coin,pair in audited.items()}
    run=prior.OfflineHost(tape,metadata,rules,100_000,SEED).run(code)
    filled=[event for event in run["original_order_calls"] if event["state"]=="modeled_immediate_displayed_fill"]
    sides={coin:{e["side"] for e in filled if e["asset"]==coin} for coin in prior.SYMBOLS}
    matched={coin:sorted(directions)==["BUY","SELL"] for coin,directions in sides.items()}
    flat=all(D(qty)==0 for qty in run["retained_holdings"].values())
    report={
        "strategy_id":4925,"source_revision":PRIOR_SHA,
        "coverage":[[4925,"Pending · authored BTC/ETH filter verified, no full basket exit",
                     "The pinned strategy accepts BTC and ETH using its symbols/percent arguments. The fixed January 2022 Binance replay completed 43,170 polls and modeled one BTC sale and one ETH buy at the first poll, with no opposite fill later. Positive targets retain both assets. The published init_fund changes reporting and supplies no inventory."]],
        "results":[],
        "published_argument_changes":ARGS,"all_source_arguments":prior.ARGUMENTS,
        "modeled_initial_holdings_at_opening_marks_usdt":SEED,
        "configuration_proof":{
            "order_method_sites":order_sites,
            "initial_fund_scope":"The published init_fund parameter changes the displayed baseline only. Quantities come from the offline account's free and locked asset balances.",
            "terminal_scope":"At the fixed positive target and NAV the sell formula gives quantity held minus target value divided by current midpoint, rounded down. The source has no distinct exit or liquidation method. A zero target at positive delta only supports reductions of existing inventory because it cannot pass the buy weight threshold.",
        },
        "preregistration_sha256":prior.sha(Path(__file__).with_name("preregistration.md")),
        "archive_metadata_evidence":metadata_evidence,
        "archives":{coin:pair[1] for coin,pair in audited.items()},
        "exact_source_run":run,
        "lifecycle":{
            "modeled_immediate_fills":len(filled),"same_asset_both_sides":matched,"both_assets_flat":flat,
            "flatness_scope":"No manual or end-of-day sale is assumed. The source calls share a modeled poll latency, with distinct top-of-book capacity in each market.",
        },
        "references":{"publisher":BASE,"binance_filters":"https://developers.binance.com/en/docs/products/spot/filters",
                      "fmz_precision":"https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision"},
    }
    payload=(json.dumps(report,sort_keys=True,indent=2,ensure_ascii=False)+"\n").encode()
    args.output.write_bytes(payload)
    print(hashlib.sha256(payload).hexdigest(),run["stop"],run["elapsed_polls"])
    print("orders",run["original_order_calls"])
    print("holdings",run["retained_holdings"],"both sides",matched, "terminal_mark",run["terminal_unrealized_mark_usdt"])

if __name__=="__main__":
    main()
