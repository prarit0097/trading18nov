"""Export the independently reconciled complete venue-clock test in workbook format."""

import argparse
import json
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path


def main(model_path, audit_path, verifier_path, target):
    model = json.loads(model_path.read_bytes())
    audit = json.loads(audit_path.read_bytes())
    model_hash = sha256(model_path.read_bytes()).hexdigest()
    assert audit["continuation_sha256"] == model_hash
    assert audit["complete_day"] and audit["verified_decisions"] == 96
    assert model["next_gap"] is None and model["cumulative_selector_decisions"] == 96
    m = audit["metrics"]
    unresolved = int(D(m["final_qty"]) != 0)
    drawdown = [float(v) for v in m["closed_drawdowns_usdt"]]
    row = {
        "id":4547,
        "group":"FMZ / original-source futures basket",
        "period":"2022-06-01 00:00–24:00 UTC",
        "market":"Binance USD-M · AXS, SUSHI, KSM, ENS, PEOPLE",
        "quote_currency":"USDT",
        "exit":"Source rotations, reversals and partial reductions",
        "interval":"15m selector / 3s polls / 40ms modeled route",
        "archive_interval":"Native event tape and 1m marks",
        "order_family":"Market orders with partial reductions",
        "trades":m["closed_cycles"],
        "unsettled":unresolved,
        "gross_wins":m["gross_wins"],
        "fee_wins":m["after_fee_wins"],
        "net_wins":m["net_wins"],
        "gross":float(m["closed_gross_usdt"]),
        "fees":float(m["closed_fees_usdt"]),
        "after_fees":float(m["closed_after_fees_usdt"]),
        "funding":float(m["closed_funding_usdt"]),
        "execution":0,
        "net":float(m["closed_net_usdt"]),
        "gross_dd":drawdown[0],
        "fee_dd":drawdown[1],
        "net_dd":drawdown[2],
        "net_dd_pct":float(m["closed_net_drawdown_fraction"]),
        "realized_gross":float(m["gross_realized_usdt"]),
        "realized_after_fees":float(D(m["gross_realized_usdt"])-D(m["fees_usdt"])),
        "realized_net":float(m["realized_net_usdt"]),
        "events":{"partial exit fill":m["partial_exits"]},
        "repairs":"Received-time inputs, venue-time fills, 4bp fee, public funding proxy. Costs embedded in fill prices.",
    }
    value = D(m["terminal_equity_usdt"])-D(1000)
    status = "Tested · complete source replay with venue-time execution"
    explanation = (
        f"Evaluated all 96 original basket decisions in the June 1 UTC session. "
        f"{m['closed_cycles']} closed cycles, {unresolved} open at midnight. "
        f"Closed-cycle net {D(m['closed_net_usdt']):+.6f} USDT. "
        f"Marked session P&L {value:+.6f} USDT. No BTC or ETH position was selected on this date."
    )
    payload = {
        "strategy_id":4547,
        "coverage":[[4547,status,explanation]],
        "results":[row],
        "terminal_equity_usdt":m["terminal_equity_usdt"],
        "sampled_net_drawdown_usdt":m["sampled_drawdowns_usdt"][-1],
        "sampled_net_drawdown_fraction":m["sampled_net_drawdown_fraction"],
        "verified_evidence_sha256":{
            p.name:sha256(p.read_bytes()).hexdigest() for p in (model_path,audit_path,verifier_path)
        },
        "scope":"The results row reports closed cycles. Realized columns include all realized activity including active-position entry costs. The report contains separate midnight marked equity."
    }
    target.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(explanation)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("model","audit","verifier","output"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    main(args.model,args.audit,args.verifier,args.output)
