"""Verify the published BotVS rebar example and its exact SHFE contract scope."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from pypdf import PdfReader

IDENT = 1354
SOURCE_HASH = "6c3619ff04fcdcee31b9e47cf3e6990136b2655c533929aa17c8b9a20ce2f3f4"
PDF_HASH = "a1ca33df1e74ab82a9df0d2085e108393e0bdf5333ccc8f354af38e9f06e64c6"
SHFE = "https://www.shfe.com.cn/upload/20181108/1541637087633.pdf#page=41"
NODE_PROBE = """
const vm = require('node:vm');
const fs = require('node:fs');
const calls = [];
const handlers = {
  IO(action) { calls.push(['IO', action]); return action === 'status'; },
  GetRecords() { calls.push(['GetRecords']); return [{Time: 500}]; },
  GetTicker() { calls.push(['GetTicker']); return {Last: 3700}; },
  SetContractType(type) { calls.push(['SetContractType', type]); return {}; }
};
const context = {
  exchange: new Proxy(handlers, {
    get(target, name) {
      if (Object.hasOwn(target, name)) return target[name];
      throw new Error('Unexpected host method ' + name);
    }
  }),
  Sleep() { throw new Error('The main-loop probe has reached its bound'); }
};
vm.createContext(context, {codeGeneration: {strings: false, wasm: false}});
const text = fs.readFileSync(0, 'utf8');
let message;
let error;
try {
  vm.runInContext(text + '\\nmain();', context, {timeout: 1000});
} catch (exc) {
  message = exc.message;
  error = exc.name;
}
console.log(JSON.stringify({calls, error, message}));
"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def strategy_source(baseline, archive):
    checkpoint = json.loads(baseline.read_bytes())
    row = next(row for row in checkpoint["disposition"] if row["id"] == IDENT)
    commit, filename = row["source"].split("/blob/", 1)[1].split("/", 1)
    assert row["pinned_document_sha256"] == SOURCE_HASH
    with ZipFile(archive) as zipped:
        pinned = zipped.read(f"strategies-{commit}/{unquote(filename)}")
    assert sha(pinned) == SOURCE_HASH
    (script,) = re.findall(rb"\x60{3} javascript\n(.*?)\n\x60{3}", pinned, re.DOTALL)
    return row, script


def publisher_contract(path):
    assert sha(path.read_bytes()) == PDF_HASH
    page = PdfReader(path).pages[40].extract_text()
    assert "2017 年度螺纹钢期货合约交易统计" in page
    row = re.search(
        r"(?m)^\s*(rb1710\s+2,840\s+20170103\s+4,260\s+20170904\s+"
        r"2,775\s+20170420\s+3,815\s+20171016)\s*$",
        page,
    )
    assert row is not None
    return row.group(1).split()


def source_audit(script):
    source = script.decode()
    code = re.sub(r"(?m)//.*$", "", source)
    assert re.findall(r'\bvar ContractType\s*=\s*"([^"]+)"', code) == ["rb1710"]
    assert "Controller.symbol = ContractType" in code
    assert "exchange.SetContractType(Controller.symbol)" in code
    assert re.findall(r"\binit\s*\(", code) == ["init("]
    assert re.search(r"var perBar\s*=\s*null", code) and "perBar.Time" in code
    host_calls = sorted(set(re.findall(r"(?:exchange|\$)\.[\w]+", code)))
    assert host_calls == [
        "$.PlotHLine",
        "$.PlotRecords",
        "exchange.GetRecords",
        "exchange.GetTicker",
        "exchange.IO",
        "exchange.SetContractType",
    ]
    assert re.findall(r'exchange\.IO\("([^"]+)"\)', code) == ["status", "status"]
    assert not re.search(
        r"\b(?:Buy|Sell|Trade|PlaceOrder|CreateOrder|CancelOrder)\s*\(", code
    )
    completed = subprocess.run(
        ["node", "-e", NODE_PROBE],
        check=True,
        input=source,
        capture_output=True,
        encoding="utf-8",
        timeout=5,
    )
    trace = json.loads(completed.stdout)
    assert trace == {
        "calls": [["IO", "status"], ["GetRecords"], ["GetTicker"]],
        "error": "TypeError",
        "message": "Cannot read properties of null (reading 'Time')",
    }
    return host_calls, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("shfe_report", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    row, script = strategy_source(options.baseline, options.archive)
    contract = publisher_contract(options.shfe_report)
    host_calls, probe = source_audit(script)
    result = {
        "coverage": [
            [
                IDENT,
                "Excluded · fixed SHFE rebar display example with no orders",
                "Pinned BotVS source hardcodes October 2017 SHFE steel rebar rb1710 and contains only market reads and grid display calls. It has no BTC/ETH order path or authored alternate.",
            ]
        ],
        "results": [],
        "source": {
            "pinned_url": row["source"],
            "publisher": "https://www.fmz.com/strategy/40357",
            "document_sha256": SOURCE_HASH,
            "javascript_sha256": sha(script),
            "contract_expression": "SetContractType(Controller.symbol) in the uncalled init()",
            "configured_contract": "rb1710",
            "host_calls": host_calls,
        },
        "official_contract": {
            "source": SHFE,
            "pdf_sha256": PDF_HASH,
            "pdf_page": 41,
            "printed_page": 39,
            "section": "2017 steel rebar futures contract trading statistics",
            "contract": contract[0],
            "closing_trade_date": contract[-1],
        },
        "fixture_probe": {
            "scenario": "Local isolated JavaScript VM with a connected host and one populated bar. This checks control flow, and provides no historical market replay or result.",
            **probe,
        },
        "proof": {
            "baseline_sha256": sha(options.baseline.read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
        },
    }
    options.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        f"Verified #1354 exclusion. Report SHA-256 {sha(options.output.read_bytes())}"
    )


if __name__ == "__main__":
    main()
