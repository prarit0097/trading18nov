"""Compare the exact four published FMZ programs and verify pre-order or close failures."""

import argparse
import ast
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
PUBLISHERS = {1389: 410114, 1391: 410112, 1850: 88472, 4416: 322060}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def extract(raw, lang):
    delim = chr(96) * 3
    return raw.replace("\r\n", "\n").split(f"{delim} {lang}\n", 1)[1].split(f"\n{delim}", 1)[0].strip()


def source(sid, pinned):
    path = ROOT / f"{sid}.md"
    h = digest(path)
    assert h == pinned["pinned_document_sha256"]
    code = extract(path.read_text(encoding="utf-8"), "javascript" if sid == 1850 else "python")
    htmlfile = ROOT / f"publisher-{sid}.html"
    marker = "window.__reactRouterContext.streamController.enqueue("
    chunks = htmlfile.read_text(encoding="utf-8").split(marker)[1:]
    records = [json.loads(json.JSONDecoder().raw_decode(chunk)[0]) for chunk in chunks]
    [key] = [r for r in records if isinstance(r, list) and "source" in r and "args" in r]
    assert key[key.index("source") + 1].replace("\r\n", "\n").strip() == code
    arguments = {row[0].split("@", 1)[0]: row[3] for row in json.loads(key[key.index("args") + 1])}
    return code, arguments, {
        "pinned_url": pinned["source"], "document_sha256": h,
        "body_sha256": sha256(code.encode()).hexdigest(),
        "publisher_url": f"https://www.fmz.com/strategy/{PUBLISHERS[sid]}",
        "publisher_sha256": digest(htmlfile), "parameters": arguments,
    }


def start_htx(code, constructor_control):
    module = ast.parse(code)
    reads = [n for n in ast.walk(module) if isinstance(n, ast.Name) and n.id == "Exchange"]
    assert len(reads) == 1 and isinstance(reads[0].ctx, ast.Load)
    imports = {x.name for n in module.body if isinstance(n, ast.Import) for x in n.names}
    calls = []

    def stub_import(name, *args, **kwargs):
        assert name in imports
        return SimpleNamespace()

    def set_contract(value):
        assert value == "huobip/btc_usdt"
        calls.append(["set contract", value])

    host = SimpleNamespace(SetContractType=set_contract)
    bound = {"__builtins__": {"__import__": stub_import}, "exchange": host}
    if constructor_control:
        bound["Exchange"] = lambda: host
    try:
        exec(compile(module, "published HTX FMZ source", "exec"), bound)
    except (NameError, AttributeError) as error:
        expected = AttributeError if constructor_control else NameError
        assert isinstance(error, expected)
        assert ("SetPeriod" if constructor_control else "Exchange") in str(error)
        return {"failure_type": type(error).__name__, "cause": str(error), "calls": calls}
    raise AssertionError("Original unbound publication unexpectedly ran")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("research", type=Path)
    parser.add_argument("prior_grid_receipts", type=Path)
    opts = parser.parse_args()
    research = opts.research
    previous = read(research / "remaining-backtest-round66-coverage.json")
    cases = {row["id"]: row for row in previous["disposition"]}
    proof = {"coverage": [], "results": [], "sources": {}, "checks": {}}

    for sid in (1389, 1391):
        code, defaults, witness = source(sid, cases[sid])
        assert defaults == {}
        pair = [start_htx(code, with_constructor) for with_constructor in (False, True)]
        assert pair[0]["calls"] == [] and len(pair[1]["calls"]) == 1
        proof["sources"][sid] = witness
        proof["checks"][sid] = {
            "default": pair[0], "constructor_alias_diagnostic": pair[1],
            "prior_contract_unit_evidence_sha256": digest(research / "fmz-native-htx-binding-round16.json"),
        }
        proof["coverage"].append([
            sid, "Excluded · published FMZ program has no Huobi adapter binding",
            "The exact pinned and current versions have no Exchange constructor or adapter import and fail before reading market data. "
            "A separate constructor alias still fails at the missing period setter. Testing a corrected exchange and contract binding would require changes to this published edition.",
        ])

    code, defaults, witness = source(1850, cases[1850])
    old_file = research / "fmz-native-round59-1850-postfill-diagnostic.json"
    prior = read(old_file)
    receipt = prior["configured_start_control"]
    assert prior["source"]["document_sha256"] == witness["document_sha256"]
    assert prior["source"]["body_sha256"] == witness["body_sha256"]
    assert defaults == prior["source"]["parameters"]
    job = {"code": code, "parameters": defaults, "bestBid": receipt["fill_price_USDT"] - .01,
           "bestAsk": receipt["fill_price_USDT"], "observedAskAmount": receipt["depth_at_touch_BTC"],
           "start": float(receipt["startpricex_USDT"]), "executed": receipt["fill_quantity_BTC"]}
    inputs = ROOT / "postfill-job.json"
    outputs = [ROOT / "postfill-first.json", ROOT / "postfill-repeat.json"]
    inputs.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    for path in outputs:
        subprocess.run(["node", str(ROOT / "scope1850.cjs"), str(inputs), str(path)], check=True)
    assert digest(outputs[0]) == digest(outputs[1])
    proof["sources"][1850] = witness
    proof["checks"][1850] = {"recorded_witness_report": old_file.name,
        "recorded_witness_sha256": digest(old_file), "receipt_sha256": digest(outputs[0]),
        "checks": read(outputs[0]), "bid_in_this_fixture": "Best ask minus one tick, unused by explicit start-price route."}
    proof["coverage"].append([
        1850, "Excluded · published sell branch fails after a filled buy",
        "The unchanged source fails before placing a sell when its recorded buy is marked filled. A diagnostic initial balance "
        "only exposes a second undefined variable. The original default no-fill run and the recorded positive-fill control have no closed performance.",
    ])

    code, defaults, witness = source(4416, cases[4416])
    host = opts.prior_grid_receipts
    sys.path.insert(0, str(host))
    from qualification4415 import audit_transport, document_4416
    prior_grid = document_4416()
    original_run = audit_transport()
    assert defaults == prior_grid["args"]
    assert prior_grid["published_source_sha256"] == witness["body_sha256"]
    assert sorted(x["name"] for x in prior_grid["unbound_reads"]) == ["target", "target_price"]
    assert original_run["authored_4416_bootstrap_events"] == ["orders", "public_fixture", "account", "position", "ticker"]
    proof["sources"][4416] = witness
    proof["checks"][4416] = {
        "prior_publisher_and_archive_reconciliation": prior_grid,
        "last_verified_source_callbacks": original_run["authored_4416_bootstrap_events"],
        "receipt_sha256": original_run["repeat_journal_sha256"],
        "prior_scope_report_sha256": digest(research / "fmz-native-round62-4415-4416-pending.json"),
    }
    proof["coverage"].append([
        4416, "Excluded · published grid has two unbound entry parameters",
        "Two old exports and the current pinned author code lack target and target_price in both source and parameter defaults. "
        "The native strategy stops at the first market check. The separately published #4415 parameters do not apply to this version.",
    ])
    proof["reference"] = [
        "https://www.fmz.com/user-guide/writing-strategies/programming-languages/python",
        "https://www.fmz.com/user-guide/strategy-parameters",
        "https://www.fmz.com/syntax-guide/exchanges/cex/htx",
    ]
    proof["scope"] = "Exact public editions only. No missing parameters, adapter or execution code was supplied in a scored run."
    report = ROOT / "fmz-native-round67-exact-source-terminal.json"
    report.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Verified", [x[0] for x in proof["coverage"]], digest(report))


if __name__ == "__main__":
    main()
