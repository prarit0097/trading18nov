"""Check the alternate production analysis with a second pricing implementation."""
from decimal import Decimal as D
from fractions import Fraction
import gzip
from hashlib import sha256
import json
from math import ceil, isclose
from pathlib import Path

from r6_session_transport_checks import simulation


ROOT = Path(__file__).resolve().parent
FIELDS = ("time", "open", "high", "low", "close", "volume")
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
ARCHIVE = Path("F:/Trade-research-scratch/calendar_impulse")


def read(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()))


def close(a, b):
    assert isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-10), (a, b)


def main():
    z = read("tfo_date_alternate_results.json.gz")
    t = z["t"]
    assert t == 1795191600 and not z["alternate_repairs_native"] and z["matching_account_fill"] is None
    reg = (ROOT / "tfo_date_alternate_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(reg).hexdigest() == z["protocol_lf_sha256"]
    term_file = "openlot_802_market.json.gz"
    assert sha256((ROOT / term_file).read_bytes()).hexdigest() == z["terms_sha256"]
    terms = read(term_file)["products"]["production"]
    manifest = "calendar_impulse_inputs.json.gz"
    assert sha256((ROOT / manifest).read_bytes()).hexdigest() == z["market_manifest_sha256"]
    receipts = read(manifest)["blocks"]["nov11_20"]["production"]["receipts"]
    clocks = set(range(t - 60, t + 601, 60))
    history = {}
    for k in (*SYMBOLS, *[f"MARK:{s}" for s in SYMBOLS]):
        item = z["input_evidence"][k]
        page = item["receipt"]
        assert page in receipts and page["symbol"] == k
        file = ARCHIVE / (sha256(page["url"].encode()).hexdigest() + ".gz")
        raw = gzip.decompress(file.read_bytes())
        assert sha256(raw).hexdigest() == page["response_sha256"]
        records = [row for row in json.loads(raw)["result"] if row["time"] in clocks]
        assert len(records) == 12 and records == item["rows"]
        history[k] = {row["time"]: [row[field] for field in FIELDS] for row in records}
    for name, side in (("candidate", 1), ("reversed", -1)):
        status, legs = simulation(t, dict.fromkeys(SYMBOLS, side), history, terms, D("136.8"), D(0))
        event = z["arms"][name]["events"][0]["standalone"]
        assert status == "settled" and event["status"] == "modeled" and len(legs) == 4
        for symbol, (_, leg) in legs.items():
            for key in ("entry", "exit", "gross", "fee", "drag", "net", "exit_evidence_clock"):
                close(leg[key], event["legs"][symbol][key])
        g, f, d = (sum(item[field] for _, item in legs.values()) for field in ("gross", "fee", "drag"))
        close(g - f - d, event["net"])
        close(g - 1.5 * (f + d), event["stress"])
    for symbol, compared in z["long_buy_cap"].items():
        prev = Fraction(str(history[symbol][t-60][4]))
        op, _, lo = [Fraction(str(s)) for s in history[symbol][t][1:4]]
        tick = Fraction(str(terms[symbol]["tick_size"]))
        cap = (ceil(prev * Fraction("1.0003") / tick) + 10) * tick
        assert cap == Fraction(compared["limit"])
        assert (op <= cap, lo > cap) == (compared["open_compatible"], compared["entire_minute_above_cap"])
    assert set(z["long_buy_cap"]) == set(SYMBOLS)
    print("Verified 96 source bars, eight protected leg outcomes and four original buy limits.")


if __name__ == "__main__":
    main()
