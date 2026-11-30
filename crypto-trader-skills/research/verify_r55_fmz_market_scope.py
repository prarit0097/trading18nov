"""Verify the published market and API scopes of FMZ #4763 and #4756."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from pypdf import PdfReader

SOURCE_HASHES = {
    4756: "d6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8",
    4763: "a76259903ba5d248d18698cdb12ce5a38a119d86f4fbd85baf45175bba7711ad",
}
FIXTURES = {
    "czce-apple-spec.pdf": "c26ff8df7db410f6008fa45bb94565e8b17e24ad263a53fcb8581085aa9b19d1",
    "czce.pdf": "d452c93c7411fa1ece5646d985a70e8e99054aac5153120345f23bc8b38e4966",
    "fmz-4756.html": "be492acf1e0b167d60fea45e22bff630aa5c62257db060434459ddeb2a3e11d6",
    "fmz-4763.html": "ccaa9c89fc896effc1af82355ccfb026a533d33be0035b460f178b17c3cae4a6",
    "cm-20210601.csv.gz": "f534d92e8b89d3ec2a1ee20a4555f233daf74ed5ce32c7a1efdb835c49d3195d",
    "um-20210601.csv.gz": "7b1b6640e163f7b7cf2ebae4a7624bd246147a4b6cd4cf90c993f8cb439224cf",
}
PUBLISHERS = {
    4756: "https://www.fmz.com/strategy/323894",
    4763: "https://www.fmz.com/strategy/237682",
}
CZCE_STATS = "https://www.czce.com.cn/cn/rootfiles/2023/02/16/1655836155004585-1655836155023704.pdf#page=21"
CZCE_SPEC = "https://www.czce.com.cn/cn/rootfiles/2021/09/09/1605597612939463-1605597612959828.pdf#page=4"
STREAMS = {
    "cm": ("binance-delivery", "BTCUSD_PERP", 581),
    "um": ("binance-futures", "BTCUSDT", 3487),
}
TARDIS = (
    "https://datasets.tardis.dev/v1/{exchange}/liquidations/2021/06/01/{symbol}.csv.gz"
)
ROUTES = {
    "coin": "https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/websocket-market-streams/Connect",
    "stablecoin": "https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Connect",
}
NODE_PROBE = """
const vm = require('node:vm');
const fs = require('node:fs');
const { codes, day } = JSON.parse(fs.readFileSync(0,'utf8'));
function evaluate(source, query, globals) {
    const context = vm.createContext(globals, { codeGeneration: { strings: false, wasm: false } });
    vm.runInContext(source, context, { timeout: 1000 });
    return vm.runInContext(query, context, { timeout: 1000 });
}
function commodity() {
    const stop = {};
    const trace = [];
    const globals = {
        contract: 'AP101',
        $: {
            Strategy: {SingleTradeStrategy: class {}},
            Engine: class { constructor() { trace.push(['Engine']); } },
            Contract: class {
                constructor(config) { trace.push(['Contract', config.contract]); throw stop; }
            }
        }
    };
    try { evaluate(codes[4763], 'main()', globals); }
    catch (error) { if (error !== stop) throw error; }
    return trace;
}
function liquidation(currency, xbtApi, tape) {
    const trace = [];
    const retained = {};
    const stop = {};
    let passes = 0;
    const venue = {
        GetCurrency() {return currency;},
        SetContractType() {},
        SetMarginLevel() {},
        SetMaxBarLen() {},
        GetOrders() {return [];},
        GetAccount() {return {Info: {assets: [{asset: 'BTC', walletBalance: '1'}]}};},
        GetTicker() {return {Last: Number(tape.price)};},
        SetDirection(direction) {trace.push(['SetDirection', direction]);},
        Buy(price, amount) {trace.push(['BuyIntent', price, amount]);},
        Sell(price, amount) {trace.push(['SellIntent', price, amount]);},
    };
    const globals = {
        exchange: venue,
        exchanges: [venue],
        margin: 20,
        contractType: 'swap',
        xbtApi,
        qtyValueSequence: '0.4626,',
        orderType: 0,
        orderVolume: 3,
        openDistance: 0,
        cancelOrderTime: 15,
        tickPeriod: 15,
        buyMinute: -1,
        sellMinute: -1,
        PD_LONG: 0,
        PD_SHORT: 1,
        $: {
            GetPrecision() {},
            GetPricePrecision(){return 1;},
            GetAmountPrecision(){return 0;},
            GetPosByDirection(){return null;},
            CancelAllOrder() {}
        },
        _G(name, value){if(value !== undefined) retained[name] = value; return retained[name];},
        _C(fn) {return fn();},
        Log() {},
        LogProfit() {},
        LogStatus() {},
        Unix() {return day + passes * 16;},
        Date: class {getMinutes(){return 0;} getMilliseconds(){return 0;}},
        Sleep() {passes++; if (passes === 2) throw stop;},
        Dial(route) {
            trace.push(['Dial', route]);
            return {read(mode) {
                trace.push(['Read', mode]);
                if (route.includes('/ws/btcusdt@') && passes === 1)
                    return JSON.stringify({o:{S:tape.side.toUpperCase()}});
                return '';
            }};
        }
    };
    try { evaluate(codes[4756], 'main()', globals); }
    catch (error) { if (error !== stop) throw error; }
    return trace;
}
const args = JSON.parse(process.argv[1]);
console.log(JSON.stringify({
    commodity: commodity(),
    embedded: liquidation('BTC_USDT', false, args),
    embedded_switch: liquidation('BTC_USDT', true, args),
    documented_coin_wallet: liquidation('BTC_USD', false, args),
    coin_switch: liquidation('BTC_USD', true, args)
}));
"""


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def get_pinned(checkpoint, zip_path, ident):
    row = next(r for r in checkpoint["disposition"] if r["id"] == ident)
    commit, name = row["source"].split("/blob/", 1)[1].split("/", 1)
    with ZipFile(zip_path) as archive:
        raw = archive.read(f"strategies-{commit}/{unquote(name)}")
    assert hash_bytes(raw) == SOURCE_HASHES[ident] == row["pinned_document_sha256"]
    (code,) = re.findall(rb"\x60{3} javascript\n(.*?)\n\x60{3}", raw, re.DOTALL)
    return (
        raw.decode(),
        code.decode(),
        {
            "publisher": PUBLISHERS[ident],
            "pinned_url": row["source"],
            "document_sha256": hash_bytes(raw),
            "javascript_sha256": hash_bytes(code),
        },
    )


def extract_scope(document, code, publisher):
    assert re.search(r"(?m)^\|contract\|AP101\|", document)
    match = re.search(
        r'for="scriptArgList_contract".{0,4500}?<input[^>]+value="(.*?)"', publisher
    )
    assert match and match[1] == "AP101"
    for required in (
        "new $.Contract({\n      contract: contract",
        "$.Strategy.SingleTradeStrategy",
        "new $.Engine()",
        "$.Commission.query(detail.ProductID)",
        "new $.YuQueService",
    ):
        assert required in code
    assert not re.search(r"(?i)\b(?:BTC|ETH)(?:[/-_](?:USD|USDT))?\b", document)


def liquidation_scope(document, code, publisher):
    meta = re.search(r"(?ms)/\*backtest\s*(.*?)\*/", code)
    assert meta
    assert (
        "start: 2021-05-07 00:00:00" in meta[1]
        and "end: 2021-08-04 00:00:00" in meta[1]
    )
    (embedded,) = re.findall(r"(?m)^exchanges: (.+)$", meta[1])
    contracts = [row["currency"] for row in json.loads(embedded)]
    assert contracts == ["LTC_USDT", "BTC_USDT", "ETH_USDT", "EOS_USDT", "BCH_USDT"]
    assert "|xbtApi|false|" in document
    switch = re.search(
        r'for="scriptArgList_xbtApi".{0,2400}?<button[^>]+aria-checked="(.*?)"',
        publisher,
    )
    assert switch and switch[1] == "false"
    for required in (
        'let symbol=eName+"t@forceOrder";',
        'symbol=eName+"@forceOrder";',
        '"wss://fstream.binance.com/ws/"',
        'FindExchange(asset.asset+"_USD")',
        "socketRs = JSON.parse(this.streamClient.read(-2))",
        'if(o.S=="SELL")',
        'if(o.S=="BUY")',
        "$.CloseAmount(PD_SHORT",
        "$.CloseAmount(PD_LONG",
        "var xbt=true;",
    ):
        assert required in code
    return contracts


def market_fixture(kind, data):
    exchange, symbol, expected = STREAMS[kind]
    with io.StringIO(gzip.decompress(data).decode()) as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == expected
    assert {r["exchange"] for r in rows} == {exchange}
    assert {r["symbol"] for r in rows} == {symbol}
    assert {r["side"] for r in rows} == {"buy", "sell"}
    assert all(int(r["timestamp"]) <= int(r["local_timestamp"]) for r in rows)
    stamps = [int(r["local_timestamp"]) for r in rows]
    assert sorted(stamps) == stamps
    assert 1622505600000000 <= min(stamps) < max(stamps) < 1622592000000000
    return rows[0], {
        "url": TARDIS.format(exchange=exchange, symbol=symbol),
        "sha256": hash_bytes(data),
        "rows": len(rows),
        "first_observed_us": stamps[0],
        "last_observed_us": stamps[-1],
        "first_message": rows[0],
    }


def probe(codes, row):
    finished = subprocess.run(
        ["node", "-e", NODE_PROBE, json.dumps(row)],
        check=True,
        input=json.dumps({"codes": codes, "day": 1622505600}),
        capture_output=True,
        encoding="utf-8",
        timeout=8,
    )
    flow = json.loads(finished.stdout)
    assert flow["commodity"] == [["Engine"], ["Contract", "AP101"]]
    routes = {
        "embedded": "btcusdtt",
        "embedded_switch": "btcusdt",
        "documented_coin_wallet": "btcusdt",
        "coin_switch": "btcusd",
    }
    for scenario, symbol in routes.items():
        assert flow[scenario][:3] == [
            [
                "Dial",
                f"wss://fstream.binance.com/ws/{symbol}@forceOrder|reconnect=true",
            ],
            ["Read", -2],
            ["Read", -2],
        ]
        assert flow[scenario][3:] == (
            [["SetDirection", "buy"], ["BuyIntent", -1, 3]]
            if scenario == "documented_coin_wallet"
            else []
        )
    return flow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    base = args.baseline.read_bytes()
    checkpoint = json.loads(base)
    cases = {
        ident: get_pinned(checkpoint, args.archive, ident) for ident in SOURCE_HASHES
    }
    files = {name: (args.fixtures / name).read_bytes() for name in FIXTURES}
    assert all(hash_bytes(content) == FIXTURES[name] for name, content in files.items())
    a, b = cases[4763], cases[4756]
    extract_scope(*a[:2], files["fmz-4763.html"].decode())
    currencies = liquidation_scope(*b[:2], files["fmz-4756.html"].decode())

    reader = PdfReader(io.BytesIO(files["czce.pdf"]))
    assert re.search(r"2021\s*年第\s*1\s*期", reader.pages[0].extract_text())
    stats = reader.pages[20].extract_text()
    assert re.search(
        r"AP101\s+5,850\.00\s+5,950\.00\s+0\.00\s+5,700\.00\s+0\s+-768\s+5,700\s+744\s+0\.426",
        stats,
    )
    spec = PdfReader(io.BytesIO(files["czce-apple-spec.pdf"])).pages[3].extract_text()
    assert "鲜苹果" in spec and re.search(r"交易代码\s+AP", spec)
    _, coin = market_fixture("cm", files["cm-20210601.csv.gz"])
    row, stablecoin = market_fixture("um", files["um-20210601.csv.gz"])
    assert row["side"] == "sell" and int(row["local_timestamp"]) < 1622505616000000
    flow = probe({ident: v[1] for ident, v in cases.items()}, row)
    result = {
        "coverage": [
            [
                4763,
                "Excluded · published AP101 apple-futures scope",
                "The sole verified author preset routes AP101 into the external FMZ Contract and Strategy templates. Official CZCE sources identify the exact contract as fresh apple futures. No BTC/ETH preset is published in the checked source or publisher form.",
            ],
            [
                4756,
                "Pending · liquidation route and settlement binding",
                "The embedded BTC_USDT preset and publisher's false xbtApi concatenate an extra t in the liquidation symbol and do not bind BTC coin collateral. The matching-day archive has separate BTCUSD_PERP and BTCUSDT signals. The original template, an author-confirmed signal-family and settlement configuration, plus causal order-state execution are needed.",
            ],
        ],
        "results": [],
        "commodity_4763": {
            "source": a[2],
            "publisher_html_sha256": FIXTURES["fmz-4763.html"],
            "parameter": {"contract": "AP101", "configurable": True},
            "official_venue": {
                "venue": "Zhengzhou Commodity Exchange",
                "monthly_ap101_report": CZCE_STATS,
                "pdf_sha256": FIXTURES["czce.pdf"],
                "ap_product_contract_spec": CZCE_SPEC,
                "ap_specification_sha256": FIXTURES["czce-apple-spec.pdf"],
                "study_identity": "2021 January CZCE AP101 fresh apple futures, 744 contracts traded",
            },
            "external_template_requirements": [
                "$.Contract",
                "$.Strategy.SingleTradeStrategy",
                "$.Engine",
                "$.Commission",
                "$.YuQueService",
            ],
            "fixture_scope": "Execution was stopped just as the unchanged source forwarded AP101 into a stub Contract. No external order engine or messaging service was connected.",
            "trace": flow.pop("commodity"),
        },
        "liquidation_4756": {
            "source": b[2],
            "publisher_html_sha256": FIXTURES["fmz-4756.html"],
            "embedded_window": ["2021-05-07 00:00:00", "2021-08-04 00:00:00"],
            "embedded_currencies": currencies,
            "published_xbtApi": False,
            "sample_utc_day": "2021-06-01",
            "official_route_references": ROUTES,
            "sample_captured_liquidations": {"coin": coin, "stablecoin": stablecoin},
            "fixture_scope": "No network or exchange orders. The exact constructor resolved the route while a synthetic BTC-collateral response tested wallet binding. The BTC_USD alias control injects the side from a real USD-M archive row during a later poll and captures a stub buy intent. The delivered source has no such authored saved configuration. The control proves logical feasibility, not any historical performance.",
            "observed_control_paths": flow,
            "next_evidence": [
                "Author-confirmed exact trade contract and either matching COIN-M feed or intentionally cross-product USD-M feed in this archived deployment.",
                "Exact active FMZ precision, position lookup, close, and cancel library contracts with the matching historical account state.",
                "Causally observed depth, complete order-ack/fill lifecycle, funding and costs under the confirmed binding.",
            ],
        },
        "proof": {
            "baseline_sha256": hash_bytes(base),
            "verifier_sha256": hash_bytes(Path(__file__).read_bytes()),
        },
    }
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(hash_bytes(args.output.read_bytes()))


if __name__ == "__main__":
    main()
