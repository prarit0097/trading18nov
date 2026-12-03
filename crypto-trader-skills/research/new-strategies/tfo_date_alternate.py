"""Price the single already-registered TrendFlex offer from an alternate archive."""
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from grid_release import load, seal
from holdout_calendar import COINS
from openlot_802_transfer import evaluate
from reversal_price_cap_check import buy_caps


ROOT = Path(__file__).resolve().parent
ARCHIVE = Path("F:/Trade-research-scratch/calendar_impulse")
T = 1795191600


def build():
    original = ROOT / "tfo_date_results.json.gz"
    assert sha256(original.read_bytes()).hexdigest() == "e69244b4fb8fc53d91d0d0573b0d1d25c946f36ce7068abdd0b159e04f0fc28e"
    passed = [row for row in load(original)["blocks"]["november"]["events"] if row["ok"]]
    assert len(passed) == 1 and passed[0]["t"] == T
    assert passed[0]["sides"] == dict.fromkeys(COINS, 1)

    manifest = ROOT / "calendar_impulse_inputs.json.gz"
    digest = sha256(manifest.read_bytes()).hexdigest()
    assert digest == "f5f1024fb32d261a4fb770d32ab806b25062496286fd5ea9d20888fd82c28b93"
    pages = load(manifest)["blocks"]["nov11_20"]["production"]["receipts"]
    required = set(range(T - 60, T + 601, 60))
    targets = set(COINS) | {"MARK:" + s for s in COINS}
    prices = {}
    evidence = {}
    for page in pages:
        symbol = page["symbol"]
        url = urlsplit(page["url"])
        if symbol not in targets:
            continue
        query = parse_qs(url.query)
        if int(query["start"][0]) > min(required) or int(query["end"][0]) < max(required):
            continue
        assert url.scheme == "https" and url.hostname == "api.india.delta.exchange"
        assert query["resolution"] == ["1m"] and query["symbol"] == [symbol]
        file = ARCHIVE / (sha256(page["url"].encode()).hexdigest() + ".gz")
        raw = gzip.decompress(file.read_bytes())
        assert sha256(raw).hexdigest() == page["response_sha256"]
        response = json.loads(raw)
        assert response["success"] and len(response["result"]) == page["source_rows"]
        rows = [row for row in response["result"] if row["time"] in required]
        lookup = {row["time"]: row for row in rows}
        assert lookup.keys() == required and len(rows) == len(required) and symbol not in evidence
        evidence[symbol] = dict(receipt=page, rows=rows)
        prices["production", "1m", symbol] = lookup
    assert evidence.keys() == targets

    archive = ROOT / "openlot_802_market.json.gz"
    terms = load(archive)["products"]["production"]
    arms = {mode: evaluate(passed, terms, prices, "production", mode) for mode in ("candidate", "reversed")}
    long = arms["candidate"]["events"][0]["standalone"]
    caps = {}
    if long["status"] == "modeled":
        limits = buy_caps(T, "production", prices, terms)
        for s, limit in limits.items():
            row = prices["production", "1m", s][T]
            op = D(str(row["open"]))
            low = D(str(row["low"]))
            caps[s] = dict(open_price=str(op), low=str(low), limit=str(limit),
                           open_compatible=op <= limit, entire_minute_above_cap=low > limit)
    return dict(t=T, market_manifest_sha256=digest, terms_sha256=sha256(archive.read_bytes()).hexdigest(),
                protocol_lf_sha256=sha256((ROOT / "tfo_date_alternate_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                input_evidence=evidence, arms=arms, long_buy_cap=caps,
                alternate_repairs_native=False, matching_account_fill=None)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = build()
    path = ROOT / "tfo_date_alternate_results.json.gz"
    if parser.parse_args().write:
        seal(path, result)
    assert load(path) == result
    for mode, arm in result["arms"].items():
        print(mode, arm["standalone"]["statuses"], arm["standalone"]["totals"])
    print("Long buy-cap compatibility", result["long_buy_cap"])
