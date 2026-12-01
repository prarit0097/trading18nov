"""Verify a one-expression timestamp compatibility repair for the exact FMZ #4415 source."""

import argparse
import ast
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl


sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
REPORT = "fmz-native-round76-4415-source-timestamp.json"
WORKBOOK = "fmz-native-round76-4415-source-timestamp-workbook.json"
BODY_SHA = "ff0d068df84d1187ce8eea7e24796a2db36a968f06009aca16231374359228da"
DOC_SHA = "a4cc7058f39841bbba51d81686def72ef01862034575c1ec6830a9231f14e101"
GIT_BLOB = "519428460293351d675321e7cffb3d7497bf8d00"
INPUT_SHA = "5020bc0f39392aa4cfab485ff782cd9cb6ba2f8fb235480f703b9722c3ccf3c6"
RECEIPT_SHA = "97b08a41d883f8b932353e11d08d03ae7e7751a6d645052b56e0ffe851755c04"
HELPERS = {
    "stage4415": "6ac05387e212f3231315edecc517a7221932ff9582c2ba498ffd63adfcd35d3a",
    "replay4415": "ba304a15f27b905891a43fd4782f69dc259f6aa0899562c13ab1a147a73833fe",
    "verify4415": "ef1cdee3974683082b4fa05072586dfefb2c7152e1f4b285e2ea869bbe01fe5a",
}
OLD = 'str(time.time() * 1000)'
NEW = 'str(int(time.time() * 1000))'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path, digest):
    raw = path.read_bytes()
    assert sha(raw) == digest, path
    return raw


def module(base, name):
    path = base / f"{name}.py"
    load(path, HELPERS[name])
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def function(tree, name):
    return next(node for node in tree if isinstance(node, ast.FunctionDef) and node.name == name)


def compile_function(function_def, globals_, source):
    space = dict(globals_)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[function_def], type_ignores=[])), source, "exec"), space)
    return space[function_def.name]


def literal_adapter(prior, r62):
    tree = ast.parse((r62 / "replay4415.py").read_bytes())
    model = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Futures")
    submit = function(model.body, "submit")
    wire_i = next(i for i, node in enumerate(submit.body) if isinstance(node, ast.Assign)
                  and ast.unparse(node.targets[0]) == "repaired_timestamp")
    adapter_guard = next(node for node in submit.body if isinstance(node, ast.Assert)
                         and ast.unparse(node.test) == "self.transport == 'integer_signed_timestamp'")
    adapter_guard.test = ast.parse("self.transport == 'literal_timestamp'", mode="eval").body
    assert ast.unparse(submit.body[wire_i].value) == "posted // 1000"
    submit.body[wire_i].value = ast.parse("int(params['timestamp'])", mode="eval").body
    submit.body.insert(wire_i + 1, ast.parse("assert repaired_timestamp == posted // 1000").body[0])
    prior.Futures.submit = compile_function(submit, vars(prior), "round62-broker-literal-timestamp.py")


def literal_auditor(prior, r62):
    tree = ast.parse((r62 / "verify4415.py").read_bytes())
    audit = function(tree.body, "audit")
    tests = [node for node in ast.walk(audit) if isinstance(node, ast.UnaryOp)
             and ast.unparse(node) == "not saved['timestamp'].isdigit()"]
    assert len(tests) == 1
    replacement = ast.parse("saved['timestamp'] == str(stamp)", mode="eval").body
    conditions = [node for node in ast.walk(audit) if isinstance(node, ast.BoolOp) and tests[0] in node.values]
    assert len(conditions) == 1
    idx = conditions[0].values.index(tests[0])
    conditions[0].values[idx] = replacement
    return compile_function(audit, vars(prior), "round62-auditor-literal-timestamp.py")


def clean_json(value):
    return json.loads(json.dumps(value, default=str, sort_keys=True))


def verify_identical_requests(direct, baseline):
    assert len(direct["events"]) == len(baseline["events"])
    requests = 0
    first = None
    for current, older in zip(direct["events"], baseline["events"]):
        if current[0] != "request":
            assert current == older
            continue
        assert current[:2] == older[:2]
        new = dict(parse_qsl(current[2], strict_parsing=True))
        old = dict(parse_qsl(older[2], strict_parsing=True))
        stamp, previous = new.pop("timestamp"), old.pop("timestamp")
        assert stamp.isascii() and stamp.isdigit() and new == old
        assert stamp == str(current[1] // 1000)
        assert previous == stamp + ".0"
        if first is None:
            first = {"original": previous, "literal_repair": stamp}
        requests += 1
    assert {k: v for k, v in direct.items() if k not in ("events", "transport")} == {
        k: v for k, v in baseline.items() if k not in ("events", "transport")}
    return {"identical_decision_api_and_fill_events_except_request_timestamp": True,
            "direct_integer_sends": requests, "first_timestamp_control": first}


def workbook_row(metrics):
    gross = Decimal(metrics["closed_gross_usdt"])
    fees = Decimal(metrics["closed_fees_usdt"])
    net = Decimal(metrics["closed_net_usdt"])
    closed = metrics["flat_position_ledger"]

    def drawdown(values):
        equity = peak = largest = Decimal(0)
        for value in values:
            equity += value
            peak = max(peak, equity)
            largest = max(largest, peak - equity)
        return largest

    before = [Decimal(row["gross"]) for row in closed]
    after = [Decimal(row["gross"]) - Decimal(row["fees"]) for row in closed]
    net_dd = drawdown(after)
    return {"id": 4415, "group": "FMZ grid with explicit integer timestamp compatibility",
            "market": "Binance USD-M BTCUSDT perpetual", "period": "2022-05-01 16:15–23:55 UTC",
            "quote_currency": "USDT", "exit": "Opposing grid fills return inventory to flat",
            "interval": "2 s strategy sleep, 50 ms modeled API latency",
            "trades": len(closed), "unsettled": 0, "gross_wins": metrics["gross_wins"],
            "fee_wins": metrics["net_wins"], "net_wins": metrics["net_wins"],
            "gross": float(gross), "fees": float(fees), "after_fees": float(net), "net": float(net),
            "execution": 0, "funding": 0, "gross_dd": float(drawdown(before)), "fee_dd": float(net_dd),
            "net_dd": float(net_dd), "net_dd_pct": float(net_dd / 10000),
            "realized_gross": float(gross), "realized_after_fees": float(net), "realized_net": float(net)}


def validate_raw(data, worker, audit, baseline):
    trial = clean_json(worker.execute(data, 4415, 50_000, "literal_timestamp"))
    assert trial == baseline
    events = Counter(e[0] for e in trial["events"])
    assert events["request"] == events["reject"] == 27679 and events["order"] == events["fill"] == 0
    assert all(e[5] == "timestamp_not_integer" for e in trial["events"] if e[0] == "reject")
    output = clean_json(audit(data, trial))
    assert not output["flat_position_round_trips"]
    return {"identical_to_round62_raw_control": True, "rejected_requests": events["reject"],
            "orders": 0, "fills": 0, "flat_position_round_trips": 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--round62", type=Path, required=True)
    p.add_argument("--artifacts", type=Path, required=True)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    doc = load(args.folder / "4415.md", DOC_SHA)
    assert hashlib.sha1(f"blob {len(doc)}\x00".encode() + doc).hexdigest() == GIT_BLOB
    body = doc.decode().split("``` python\n", 1)[1].split("\n```", 1)[0].strip()
    assert sha(body.encode()) == BODY_SHA
    assert body.count(OLD) == 1 and body.count(NEW) == 0
    compatible = body.replace(OLD, NEW, 1)
    assert compatible.replace(NEW, OLD, 1) == body
    market = json.loads(gzip.decompress(load(args.artifacts / "input4415.json.gz", INPUT_SHA)))
    receipt = json.loads(gzip.decompress(load(args.artifacts / "receipt4415.json.gz", RECEIPT_SHA)))
    assert receipt["input_sha256"] == INPUT_SHA and receipt["worker_sha256"] == HELPERS["replay4415"]
    assert market["scripts"]["4415"]["body"] == body
    assert market["scripts"]["4415"]["args"] == {"value":150, "pct":.01, "Show":True, "Interval":2,
                                                  "LogInterval":600, "target":False, "target_price":1000}
    module(args.round62, "stage4415")
    worker = module(args.round62, "replay4415")
    auditor = module(args.round62, "verify4415")
    literal_adapter(worker, args.round62)
    audited = literal_auditor(auditor, args.round62)
    native = next(r for r in receipt["results"] if r["transport"] == "literal_timestamp")
    raw_status = validate_raw(market, worker, auditor.audit, native)
    market["scripts"]["4415"].update(body=compatible, body_sha256=sha(compatible.encode()))

    compatibility = []
    for delay in (50_000, 100_000, 200_000):
        reference = next(r for r in receipt["results"] if r["delay"] == delay and r["termination"] == "historical_cutoff"
                         and r["transport"] == "integer_signed_timestamp" and r["strategy_id"] == 4415)
        direct = clean_json(worker.execute(market, 4415, delay, "literal_timestamp"))
        same = verify_identical_requests(direct, reference)
        direct["transport"] = "source_integer_literal"
        metrics = clean_json(audited(market, direct))
        assert metrics["terminal_position"] is None and metrics["flat_position_round_trips"] > 0
        compatibility.append({**metrics, **same, "journal_sha256":sha(json.dumps(direct, sort_keys=True).encode())})
        print(f"#4415 {delay // 1000} ms direct wire: {metrics['flat_position_round_trips']} closed", flush=True)
    coverage = [[4415, "Tested · explicit integer timestamp compatibility",
                 "The unchanged published code fails strict literal timestamp validation. A one-expression repair sends valid integer milliseconds at the source and closes four BTCUSDT rounds in the May 2022 archive replay. All non-timestamp strategy parameters and order/fill receipts match the independently checked benchmark. Historic FMZ signing precedence remains unverified."]]
    report = {"strategy_id":4415, "source_bytes_sha256":DOC_SHA, "raw_body_sha256":BODY_SHA,
              "compatibility_body_sha256":sha(compatible.encode()), "git_blob_sha1":GIT_BLOB,
              "changes": {"before":OLD, "after":NEW}, "round62_helpers":HELPERS,
              "benchmark_normalized_input_sha256": INPUT_SHA, "benchmark_audited_journal_sha256": RECEIPT_SHA,
              "benchmark_provenance":market["provenance"], "unmodified_source_strict_wire":raw_status,
              "compatibility_replay":compatibility,
              "scope": "Explicit compatibility expression in an otherwise exact published strategy, with strict preservation of the submitted integer by a locally modeled wire. Historical tick/size filters, 10,000 USDT starting balance, 10× leverage, source 2-second sleeps, maker 0.02% and taker 0.05% benchmark are inherited from the dated round62 fixture. The movement-screened window did not cross an exchange funding boundary. All fills are modeled.",
              "drawdown_basis": "Canonical workbook uses cumulative closed net P&L. Marked intratrade drawdown is included inside the benchmark and direct compatibility metrics.",
              "sources": {"publisher":"https://www.fmz.com/strategy/322284", "fmz_integer_timestamp_example":"https://www.fmz.com/strategy/261634",
                          "fmz_current_time_serialization":"https://www.fmz.com/syntax-guide/fun/network",
                          "binance_integer_order_timestamp":"https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-order-trade"}}
    workbook = {"coverage":coverage, "results":[workbook_row(compatibility[0])], "detailed_report":REPORT}
    for name, payload in ((REPORT, report), (WORKBOOK, workbook)):
        raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
        path = args.folder / name
        if args.write:
            path.write_bytes(raw)
        else:
            assert path.read_bytes() == raw, path
        print(name, sha(raw))


if __name__ == "__main__":
    main()
