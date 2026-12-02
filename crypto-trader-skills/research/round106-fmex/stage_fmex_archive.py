"""Verify and extract public FMEX responses and pinned FMZ source for one offline diagnostic."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
from urllib.parse import quote
from urllib.request import urlopen

import yaml

ROOT = Path(__file__).resolve().parent
COINGECKO_COMMIT = "24ebe3d290b6083da481911282f3cfb11b78d5de"
CASSETTE_BASE = f"https://raw.githubusercontent.com/coingecko/cryptoexchange/{COINGECKO_COMMIT}/spec/cassettes/vcr_cassettes/Fmex/"
CASSETTES = {
    "integration_specs_fetch_contract_stat_fetch_contract_stat.yml": "7c90ebbac26ee505177c3559b962f619d3dbf58ff7bd8bf8b1e849893b6e06ad",
    "integration_specs_fetch_order_book.yml": "2ec26a02fa7c6ab1e9d8f936a63ccbbb8cb75feeb1ddf9d54f2c44f845c4a460",
    "integration_specs_fetch_pairs.yml": "6e493273d4ed6910a3399a91bd92fa5e9f12f0e086b61881eea94843fb1cc93a",
    "integration_specs_fetch_ticker.yml": "011500c155958d2d4ec6f883ef369c9df29b53ed8e47039657e3719d08cf990e",
}
PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
EARLY = "276639d2f093ece1c8d933c9368b87985cbf2fdb"
SOURCES = {
    "10": (PIN, "1btc起Fmex空头解锁策略后市看空", "abac7a99790b413272b26cfbe0fb3dfcca1eff3aad1b2b906666b66cafd89794"),
    "11": (PIN, "1btc起fmex多头解锁策略后市看多", "7d37eee202cf679f50fd7d01263b494808a01ef53ceeb7e13b23d24aa36ddfc6"),
    "358-pinned": (PIN, "FMEX简单交易挖矿机器人", "bdaffc6f2dbb3fba2ebfd9877a4ef80fa3310c550d4b17e7881f3b0470932ae4"),
    "358-legacy": (EARLY, "FMEX简单交易挖矿机器人", "6c6ffe6dfcf7624a18226e0756e3e10ac66d64d202cfe979f64beeb59ccad43f"),
    "359-pinned": (PIN, "FMEX简单排序挖矿机器人", "6e92795ff56562500264bd6af470875280c947f5646db37cdcf87d54a6fc3fa5"),
    "359-legacy": (EARLY, "FMEX简单排序挖矿机器人", "5093c0f0c4d158bf34680c875b9fb25e75ca5f6714129e228c4b8bf4ac8d34d2"),
}
EXPECTED_PORTABLE_NAMES = {
    "/api/contracts/web/v3/public/statistics": "open_interest",
    "/v2/market/indexes": "indexes",
    "/v2/market/depth/L150/btcusd_p": "depth",
    "/v2/public/contracts/symbols": "symbols",
    "/v2/market/ticker/btcusd_p": "ticker",
}


def checked_bytes(name, url, expected):
    path = ROOT / name
    if not path.exists():
        with urlopen(url, timeout=20) as response:
            path.write_bytes(response.read())
    body = path.read_bytes()
    assert sha256(body).hexdigest() == expected, name
    return body


def numeric_or_string(value):
    if value in {"true", "false"}:
        return value == "true"
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def utc_ms(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat(timespec="milliseconds")


def main():
    responses = {}
    receipts = {}
    for name, digest in CASSETTES.items():
        url = CASSETTE_BASE + name
        raw = checked_bytes(name, url, digest)
        receipts[name] = {"url": url, "sha256": digest}
        for interaction in yaml.safe_load(raw)["http_interactions"]:
            request = interaction["request"]
            reply = interaction["response"]
            host = request["headers"]["Host"][0]
            endpoint = request["uri"].removeprefix("https://" + host)
            body = json.loads(reply["body"]["string"])
            assert host in {"api.fmex.com", "fmex.com"}
            assert request["method"] == "get"
            assert reply["status"]["code"] == 200
            assert body["status"] == 0
            assert int(reply["headers"]["Content-Length"][0]) == len(reply["body"]["string"].encode("ascii"))
            label = EXPECTED_PORTABLE_NAMES[endpoint]
            assert label not in responses
            responses[label] = {
                "issuer_url": request["uri"],
                "recorder_timestamp": interaction["recorded_at"],
                "http_date": reply["headers"]["Date"][0],
                "cassette": name,
                "data": body["data"],
            }
    assert set(responses) == set(EXPECTED_PORTABLE_NAMES.values())
    book = responses["depth"]["data"]
    assert book["type"] == "depth.l150.btcusd_p"
    for side, reverse in (("asks", False), ("bids", True)):
        values = book[side]
        prices = values[::2]
        assert len(values) == 300 and len(set(prices)) == 150
        assert all(price > 0 and (price * 2).is_integer() for price in map(float, prices))
        assert all(amount > 0 and amount.is_integer() for amount in map(float, values[1::2]))
        assert prices == sorted(prices, reverse=reverse)
    ticker = responses["ticker"]["data"]["ticker"]
    assert (ticker[2], ticker[4]) == (book["bids"][0], book["asks"][0])
    assert (ticker[3], book["bids"][1]) == (40, 42)
    instrument = responses["symbols"]["data"][0]
    assert instrument["name"] == "btcusd_p" and instrument["inverse"] and instrument["multiplier"] == 1
    assert instrument["type"] == "perpetual" and instrument["minimum_price_increment"] == 0.5
    indexes = responses["indexes"]["data"]
    assert utc_ms(book["ts"]) == "2019-11-30T07:47:27.920+00:00"
    assert indexes[".btcusdfr8h"] == [1575115200000, -0.000055]
    assert indexes[".btcusdfr"] == [1575100020000, 0.000059]
    cases = {}
    for label, (revision, name, document_hash) in SOURCES.items():
        url = f"https://raw.githubusercontent.com/fmzquant/strategies/{revision}/" + quote(name + ".md")
        raw = checked_bytes(label + ".md", url, document_hash)
        text = raw.decode("utf-8")
        source = text.split(chr(96) * 3 + " javascript", 1)[1].split(chr(96) * 3, 1)[0].lstrip("\r\n")
        program = source.encode("utf-8")
        (ROOT / (label + ".js")).write_bytes(program)
        settings = {key: numeric_or_string(value) for key, value in re.findall(r"^\|([A-Za-z_]+)\|([^|]+)\|[^|]+\|$", text, re.M)}
        cases[label] = {"url": url, "document_sha256": document_hash, "source_sha256": sha256(program).hexdigest(), "settings": settings}
    assert cases["10"]["source_sha256"] == "b9c5e73c73499e321a80a10c991f6b24861621f3ac66b9a819d468c51aa6075a"
    assert cases["11"]["source_sha256"] == "4b24630339d8234b71be805fbbb2696801cc933f57e0604a0a95afcd673f7bb3"
    assert cases["358-pinned"]["source_sha256"] == "55a898d77daaf0ea41f7cc80643dce24fbcd37ec798a064dcc2c5ec6df3494c3"
    assert cases["358-legacy"]["source_sha256"] == "9daec036d2cf298ad92e8168813d3af264424ae1f8ddf51d3bb420f0da1fbee6"
    (ROOT / "fmex-archive-fixture.json").write_text(
        json.dumps({"archive_receipts": receipts, "venue_responses": responses, "strategy_sources": cases}, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    print("Verified five issuer HTTP responses, 300 depth levels, and all six byte-pinned FMZ strategy variants.")


if __name__ == "__main__":
    main()

