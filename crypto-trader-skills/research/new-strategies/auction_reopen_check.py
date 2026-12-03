"""Verify dated event provenance and exercise the registered directional price gate."""
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

BASE = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/auction-reopen")
EVIDENCE = BASE / "auction_reopen_source.json"
SIZES = {"BTC": D("0.003"), "ETH": D("0.03")}
HURDLE = D("0.00267")


def digest(raw):
    return sha256(raw).hexdigest()


def utc(s):
    return datetime.fromisoformat(s).astimezone(timezone.utc).isoformat()


def project():
    subsets = {}
    for file in ("scheduled-maintenances", "scheduled-maintenances_upcoming"):
        raw = (CACHE / (file + ".json")).read_bytes()
        doc = json.loads(raw)
        rows = []
        for item in doc["scheduled_maintenances"]:
            if item["name"] != "Scheduled Maintenance: Coinbase Exchange":
                continue
            updates = [{
                "posted_utc": utc(u["created_at"]),
                "status": u["status"],
                "mentions_auction": "auction" in u["body"].lower(),
                "mentions_minimum_ten_minutes": "at least 10 minutes" in u["body"].lower(),
            } for u in item["incident_updates"]]
            rows.append(dict(id=item["id"], begin=utc(item["scheduled_for"]),
                             end=utc(item["scheduled_until"]), updates=updates))
        subsets[file] = dict(url="https://status.exchange.coinbase.com/api/v2/" +
                             file.replace("_", "/") + ".json", raw_sha256=digest(raw),
                             scheduled_records=len(doc["scheduled_maintenances"]), matching=rows)
    registry = json.loads(gzip.decompress((BASE / "dual_venue_quote_sources.json.gz").read_bytes()))
    historical = registry["registries"]["coinbase"]
    return dict(sources=subsets, normalized_coinbase_channels=historical["channels"],
                original_channel_registry_sha256=historical["source_sha256"],
                signal=None, evaluated_events=0, returns=None, orders=0)


def orientation(witness):
    """Inputs are all causal latest frames at D; the caller must verify the capture clocks."""
    room = {1: [], -1: []}
    for asset, size in SIZES.items():
        data = witness.get(asset)
        if not data or not data.get("auction") or not data.get("kraken"):
            return "unknown"
        for state, can_open, indicative, crossed_quantity in data["auction"]:
            if state is None or can_open is None or indicative is None or crossed_quantity is None:
                return "unknown"
            if state != "collection" or can_open != "yes" or D(crossed_quantity) < size:
                return "veto"
            for bid, ask, bid_size, ask_size in data["kraken"]:
                if any(v is None for v in (bid, ask, bid_size, ask_size)):
                    return "unknown"
                if not 0 < D(bid) < D(ask) or min(D(bid_size),D(ask_size),D(indicative))<=0:
                    return "unknown"
                room[1].append(D(indicative)/D(ask)-1 if D(ask_size)>=size else -1)
                room[-1].append(D(bid)/D(indicative)-1 if D(bid_size)>=size else -1)
    return next((side for side in (1,-1) if min(room[side]) > HURDLE), "veto")


def verify(raw):
    snapshot = json.loads(EVIDENCE.read_bytes())
    if raw:
        assert snapshot == project()
    upcoming = snapshot["sources"]["scheduled-maintenances_upcoming"]
    event, = upcoming["matching"]
    assert event["id"]=="1561zfr44xdp" and event["begin"]=="2026-12-05T15:00:00+00:00"
    assert event["end"]=="2026-12-05T19:00:00+00:00"
    post, = event["updates"]
    assert post["posted_utc"]=="2026-11-24T23:26:23.395000+00:00"
    assert post["mentions_auction"] and post["mentions_minimum_ten_minutes"]
    history = snapshot["sources"]["scheduled-maintenances"]["matching"]
    earlier = {row["begin"][:10] for row in history if row["begin"] < event["begin"]
               and any(u["status"] != "scheduled" and u["mentions_auction"] for u in row["updates"])}
    assert earlier == {"2024-10-26","2025-10-25"}
    assert not any("auction" in k for k in snapshot["normalized_coinbase_channels"])
    assert snapshot["signal"] is None and snapshot["returns"] is None
    assert snapshot["orders"] == snapshot["evaluated_events"] == 0
    def fixture(a):
        return {k: {"auction":[["collection","yes",a,"1"]],
                    "kraken":[["99.99","100","0.1","0.1"]]} for k in SIZES}
    assert orientation(fixture("100.267"))=="veto"
    assert orientation(fixture("100.268"))==1 and orientation(fixture("99"))==-1
    mixed=fixture("101"); mixed["BTC"]["auction"][0][2]="99"
    assert orientation(mixed)=="veto"
    shallow=fixture("101");shallow["ETH"]["kraken"][0][3]="0.029"
    assert orientation(shallow)=="veto"
    ambiguous=fixture("101");ambiguous["BTC"]["auction"].append(["collection","yes","100.1","1"])
    assert orientation(ambiguous)=="veto" and orientation({})=="unknown"
    print("1 announced future event; 2 distinct previous dates with auction updates; "
          "0 evaluated returns; source, time zone, same-side/size/ambiguity checks passed.")


if __name__=="__main__":
    if "--build" in sys.argv and not EVIDENCE.exists():
        EVIDENCE.write_text(json.dumps(project(),indent=2,sort_keys=True)+"\n",encoding="utf-8")
    verify("--raw" in sys.argv)
