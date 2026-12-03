"""Audit same-fill closing-fee sensitivity. Only per-symbol aggregates leave the local ledger."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import json
from pathlib import Path
from statistics import median
from openpyxl import load_workbook

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[1]
BOOK=PROJECT/"outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx"
SAVED=HERE/"external_fee_effect_summary.json"
WINDOW={"BTCUSD":30,"ETHUSD":30,"SOLUSD":15,"XRPUSD":15,"DOGEUSD":15}
ECON=("gross","funding","open_fee","exit_fee","eligible_exit_fee","eligible_exit_gst","net","waived_net")


def dec(x):
    return D(str(x))


def workbook_rows(path):
    wb=load_workbook(path,read_only=True,data_only=True)
    try:
        rows=iter(wb["Trades"].values)
        for _ in range(4):
            next(rows)
        headers=next(rows)
        all_rows=[dict(zip(headers,r)) for r in rows if r[0] and r[4]=="Yes"]
        records={str(r["Entry order ID"]):r for r in all_rows}
        assert len(records)==len(all_rows)==209
        return records
    finally:
        wb.close()


def metrics(rows):
    assert rows
    result={k:sum((r[k] for r in rows),D(0)) for k in ECON}
    durations=[r["hold_seconds"] for r in rows]
    result.update(trades=len(rows),fills=2*len(rows),time_qualified=sum(r["time_qualified"] for r in rows),
                  actual_wins=sum(r["net"]>0 for r in rows),waived_wins=sum(r["waived_net"]>0 for r in rows),
                  gross_wins=sum(r["gross"]>0 for r in rows),
                  actual_breakeven=sum(r["net"]==0 for r in rows),waived_breakeven=sum(r["waived_net"]==0 for r in rows),
                  hold_seconds_min=min(durations),hold_seconds_median=median(durations),hold_seconds_max=max(durations),
                  qualifying_loss_to_win=sum(r["net"]<=0<r["waived_net"] for r in rows))
    return {k:str(v) if isinstance(v,D) else v for k,v in result.items()}


def private_aggregate(path,book):
    raw=json.loads(path.read_bytes())
    assert raw["environment"]=="india_testnet"
    records=workbook_rows(book)
    fs=raw["raw"]["fills"]
    fills={f["id"]:f for f in fs}
    payments=[p for p in raw["raw"]["transactions"] if p["transaction_type"]=="commission"]
    posted={p["meta_data"]["fill_uuid"]:p for p in payments}
    assert len(fills)==len(fs)==len(posted)==len(payments)==418
    assert set(fills)==set(posted)
    seen=set()
    groups=defaultdict(list)
    for trade in raw["trades"]:
        assert trade["campaign_verified"] and trade["position"]=="long" and trade["status"]=="closed"
        s=trade["symbol"]
        entry,closing=[fills[ident] for ident in trade["fill_ids"]]
        assert not seen.intersection(trade["fill_ids"])
        seen.update(trade["fill_ids"])
        assert str(entry["order_id"])==str(trade["order_id"]) and str(closing["order_id"]) in {str(x) for x in trade["exit_order_ids"]}
        assert entry["side"]=="buy" and closing["side"]=="sell"
        for f in (entry,closing):
            p=posted[f["id"]]
            base,tax=[-dec(p["meta_data"][k]) for k in ("amount_without_gst","gst")]
            assert f["product_symbol"]==p["meta_data"]["product_symbol"]==s
            assert f["settling_asset_symbol"]==p["asset_symbol"]=="USD"
            assert f["role"]=="taker" and dec(f["credits_used"])==0 and dec(f["size"])==3
            assert dec(f["commission"])==-dec(p["amount"])==base+tax
            assert dec(f["notional"])==dec(f["size"])*dec(f["price"])*dec(trade["contract_value"])
            assert abs(base-dec(f["notional"])*D(".00045"))<=D(".00000002")
            assert abs(tax-base*D(".18"))<=D(".00000002")
        entered,exited=[datetime.fromisoformat(f["created_at"]) for f in (entry,closing)]
        assert entered==datetime.fromisoformat(trade["first_fill_at"]) and exited==datetime.fromisoformat(trade["closed_at"])
        duration=exited-entered
        hold=(D(duration.days*86400+duration.seconds)+D(duration.microseconds)/1_000_000)
        assert hold>=0 and hold!=WINDOW[s]*60
        ok=hold<WINDOW[s]*60
        a,b=[dec(f["commission"]) for f in (entry,closing)]
        gross=(dec(closing["price"])-dec(entry["price"]))*3*dec(trade["contract_value"])
        fund,net=[dec(trade[k]) for k in ("funding","net_pnl")]
        assert a==dec(trade["entry_commission"]) and a+b==dec(trade["actual_commission"])
        assert gross==dec(trade["gross_pnl"]) and gross+fund-a-b==net
        x=records.pop(str(trade["order_id"]))
        assert x["Coin"]==s and x["Side"]=="long" and x["Contracts"]==x["Filled"]==x["Exited"]==3
        assert all(abs(dec(x[k])-v)<=D(".00000001") for k,v in (("Fees $",a+b),("Gross P&L $",gross),("Net P&L $",net),("Funding $",fund)))
        for key,actual in (("First fill UTC",entered),("Last exit fill UTC",exited)):
            assert abs((x[key].replace(tzinfo=timezone.utc)-actual).total_seconds())<.001
        groups[s].append(dict(gross=gross,funding=fund,open_fee=a,exit_fee=b,eligible_exit_fee=b if ok else D(0),
                              eligible_exit_gst=-dec(posted[closing["id"]]["meta_data"]["gst"]) if ok else D(0),
                              net=net,waived_net=net+(b if ok else D(0)),hold_seconds=hold,time_qualified=ok))
    assert not records and seen==set(fills) and set(groups)==set(WINDOW)
    return dict(by_symbol={s:metrics(groups[s]) for s in WINDOW},all=metrics([r for g in groups.values() for r in g]))


def public_check(summary,book):
    groups=defaultdict(list)
    for x in workbook_rows(book).values(): groups[x["Coin"]].append(x)
    for s,out in [*summary["by_symbol"].items(),("all",summary["all"])]:
        rows=[r for group in groups.values() for r in group] if s=="all" else groups[s]
        for k,target in (("Gross P&L $","gross"),("Funding $","funding"),("Net P&L $","net")):
            assert abs(sum(dec(r[k]) for r in rows)-dec(out[target]))<D(".00000002")
        assert abs(sum(dec(r["Fees $"]) for r in rows)-dec(out["open_fee"])-dec(out["exit_fee"]))<D(".00000002")
        assert dec(out["waived_net"])==dec(out["net"])+dec(out["eligible_exit_fee"])
        assert out["trades"]==len(rows) and out["actual_wins"]==sum(r["Net P&L $"]>0 for r in rows)
        assert out["gross_wins"]==sum(r["Gross P&L $"]>0 for r in rows)
        assert out["time_qualified"]==sum((r["Last exit fill UTC"]-r["First fill UTC"]).total_seconds()<60*WINDOW[r["Coin"]] for r in rows)
        assert out["waived_wins"]==out["actual_wins"]+out["qualifying_loss_to_win"]
    for k in (*ECON,"trades","fills","time_qualified","actual_wins","waived_wins","gross_wins","qualifying_loss_to_win"):
        assert dec(summary["all"][k])==sum(dec(x[k]) for x in summary["by_symbol"].values())


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--private-ledger",type=Path)
    parser.add_argument("--workbook",type=Path,default=BOOK)
    parser.add_argument("--write-grouped",action="store_true")
    args=parser.parse_args()
    if args.write_grouped and not args.private_ledger:
        parser.error("--write-grouped requires --private-ledger")
    if args.private_ledger:
        summary=private_aggregate(args.private_ledger,args.workbook)
        public_check(summary,args.workbook)
        if args.write_grouped:
            SAVED.write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
        else:
            assert summary==json.loads(SAVED.read_bytes())
    else:
        summary=json.loads(SAVED.read_bytes())
        public_check(summary,args.workbook)
    print(json.dumps(summary["all"],indent=2))
