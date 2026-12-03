"""Independently recompute low-turnover signal and protected fill accounting."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction as Q
import gzip
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import median

from r6_session_transport_checks import simulation


ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/seasonal-room/production")
ANCHORS = ("BTCUSD", "ETHUSD")
STATUS = {
    "settled": ("modeled",),
    "unknown_exit": ("unresolved_exit",),
    "inactive_prior": ("inactive_planning_minute",),
    "planning_veto": ("planning_veto", "planning_reserve_veto"),
    "reserve_veto": ("opening_reserve_veto",),
    "entry_insufficient": ("missing_entry_volume",),
}


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def market_inputs(block):
    streams = defaultdict(dict)
    for item in block["input_receipts"]:
        symbol = item["symbol"]
        if symbol.removeprefix("MARK:") not in ANCHORS:
            continue
        file = CACHE / (sha256(item["url"].encode()).hexdigest() + ".gz")
        raw = gzip.decompress(file.read_bytes())
        response = json.loads(raw)
        assert sha256(raw).hexdigest() == item["raw_sha256"] and response["success"]
        assert len(response["result"]) == item["rows"]
        for row in response["result"]:
            o, c = (Q(str(row[k])) for k in ("open", "close"))
            v = Q(str(row.get("volume") or 0))
            assert row["time"] not in streams[symbol]
            if o > 0 and c > 0 and (symbol.startswith("MARK:") or v > 0):
                streams[symbol][row["time"]] = (c / o - 1, c * v, o, c)
    return streams


def reconstruct(start, streams):
    counts = Counter()
    offers = {}
    for minute in range(7 * 1440):
        if minute % 60 not in (5, 20, 35):
            continue
        t = start + minute * 60
        clocks = [t - k * 60 for k in range(22, 1, -1)]
        if not all(c in streams[key]
                   for s in ANCHORS for key in (s, f"MARK:{s}") for c in clocks):
            counts["missing"] += 1
            continue
        signals, clearance = [], []
        for symbol in ANCHORS:
            now = clocks[-1]
            move, usd, o, c = streams[symbol][now]
            mark = streams[f"MARK:{symbol}"][now][0]
            previous = [streams[symbol][k] for k in clocks[:-1]]
            quiet = usd < median(row[1] for row in previous)
            large = abs(move) > 2 * median(abs(row[0]) for row in previous)
            confirmed = move * mark >= move * move / 2 and move != 0
            signals.append((1 if move > 0 else -1) if quiet and large and confirmed else 0)
            clearance.append(200000 * abs(o - c) > 267 * (o + c))
        if 0 in signals:
            counts["shock_rejected"] += 1
        elif signals[0] != signals[1]:
            counts["opposed"] += 1
        else:
            passed = all(clearance)
            counts["ready" if passed else "cost_veto"] += 1
            offers[t] = (-signals[0], passed)
    return counts, offers


def check_economics(block, offers, terms):
    prices = defaultdict(lambda: defaultdict(dict))
    for name, digest in block["market_hashes"].items():
        path = ROOT / name
        assert sha256(path.read_bytes()).hexdigest() == digest
        venue = "demo" if "_demo_" in name else "production"
        for page in load(path):
            for row in page["rows"]:
                assert prices[venue][page["symbol"]].setdefault(row[0], row) == row

    legs_verified = 0
    for variant, section in block["results"].items():
        clocks = [t for t, (_, ok) in offers.items() if ok or variant == "no_cost_check"]
        for venue, book in section.items():
            for mode, policy in book["policies"].items():
                assert [r["t"] for r in policy["events"]] == clocks
                for row in policy["events"]:
                    t = row["t"]
                    direction = offers[t][0]
                    if mode == "all_long":
                        direction = 1
                    elif mode == "reversed":
                        direction *= -1
                    signs = dict.fromkeys(ANCHORS + ("SOLUSD", "XRPUSD"), direction)
                    status, legs = simulation(t, signs, prices[venue], terms[venue], Decimal("136.8"), Decimal(0))
                    saved = row["standalone"]
                    assert saved["status"] in STATUS[status]
                    if status != "settled":
                        continue
                    for s, (_, leg) in legs.items():
                        for key in ("entry", "exit", "gross", "fee", "drag", "net", "exit_evidence_clock"):
                            assert isclose(float(leg[key]), float(saved["legs"][s][key]), abs_tol=1e-10)
                        legs_verified += 1
                    gross, fee, drag = (sum(leg[field] for _, leg in legs.values()) for field in ("gross", "fee", "drag"))
                    for k, v in dict(gross=gross, fee=fee, drag=drag, net=gross-fee-drag,
                                     stress=gross-1.5*(fee+drag)).items():
                        assert isclose(v, saved[k], abs_tol=1e-10)
    return legs_verified


if __name__ == "__main__":
    result = load(ROOT / "thin_shock_results.json.gz")
    protocol = (ROOT / "thin_shock_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(protocol).hexdigest() == result["protocol_lf_sha256"]
    product_file = ROOT / "openlot_802_market.json.gz"
    assert sha256(product_file.read_bytes()).hexdigest() == result["market_terms"]
    terms = load(product_file)["products"]
    assert result["orders"] == 0 and result["account_pnl"] is None
    total_clocks = total_legs = 0
    starts = {"july": (7, 14), "november": (11, 25)}
    for label, block in result["blocks"].items():
        start = int(datetime(2026, *starts[label], tzinfo=timezone.utc).timestamp())
        counts, offers = reconstruct(start, market_inputs(block))
        assert counts == block["counts"] and counts.total() == 504
        assert offers == {row["t"]: (row["sides"]["BTCUSD"], row["room"]) for row in block["offers"]}
        assert all(set(row["sides"].values()) == {offers[row["t"]][0]} for row in block["offers"])
        total_clocks += counts.total()
        total_legs += check_economics(block, offers, terms)
    print(f"Independently verified {total_clocks} clocks and {total_legs} protective priced leg occurrences.")
