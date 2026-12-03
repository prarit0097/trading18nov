"""Independently replayable experiment on displayed four-coin entry and exit prices."""
import argparse
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

from aligned_pair import PACK, PRODUCTS, SYMBOLS, calibrated, phase, scenarios
from quote_queue_capture import ROOT, PROTOCOL, SCRATCH, SLOTS
from residual_forward import filehash

PROTOCOL_SHA = "134b0d9e25f6042c799b3c5774ac2a4bee0099c6b7c98e7ae1d1f14c17b2ce27"
DEVELOPMENT = 1796276100
SOURCES = {DEVELOPMENT: PACK, **{slot: ROOT / f"quote_queue_{slot}.json.gz" for slot in SLOTS}}


def digest(data):
    return sha256(data).hexdigest()


def project_capture(slot,protocol_sha=PROTOCOL_SHA):
    directory = SCRATCH / str(slot)
    cap = json.loads((directory/"capture.json").read_bytes())
    assert cap["returncode"] == 0 and cap["protocol"] == protocol_sha
    assert cap["slot"] == slot and cap["registered"][0]/1e9 < slot-35
    run, = directory.glob("run-*")
    rec = json.loads((run/"status.json").read_bytes())
    assert rec["source"] == "wss://socket-ind-pub.testnet.deltaex.org"
    assert rec["program_sha256"] == digest((ROOT/"passive_microtape.mjs").read_bytes())
    assert rec["terminal"] == "duration_reached" and rec["nominal_end_ms"]-rec["start_ms"] == 690000
    assert slot-35 <= rec["start_ms"]/1000 < slot-30
    assert cap["finish"][0]/1e6 >= rec["nominal_end_ms"]
    sequence, last_received = 0, 0
    rows = []
    for chunk in rec["chunks"]:
        body = (run/chunk["file"]).read_bytes()
        raw = gzip.decompress(body)
        assert digest(body) == chunk["sha256"] and digest(raw) == chunk["uncompressed_sha256"]
        lines = raw.splitlines()
        assert len(lines) == chunk["rows"]
        for line in lines:
            msg = json.loads(line)
            sequence += 1
            assert msg["observation_seq"] == sequence and msg["received_ms"] >= last_received
            last_received = msg["received_ms"]
            if msg["kind"] in ("control","book"):
                rows.append(msg)
    selected = ("source","program_sha256","start_ms","nominal_end_ms","terminal","counts","chunks")
    run_info = {k: cap[k] for k in ("slot","protocol","registered","start","probes","finish")}
    return dict(run=run_info, recorder={k:rec[k] for k in selected}, books_and_controls=rows,
                total_rows=sequence,products=json.loads(PRODUCTS.read_bytes())["products"],
                product_sha256=digest(PRODUCTS.read_bytes()))


def seal(slot, path=None, protocol_sha=PROTOCOL_SHA):
    evidence = project_capture(slot,protocol_sha)
    raw = json.dumps(evidence,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    path = path or SOURCES[slot]
    if path.exists():
        assert gzip.decompress(path.read_bytes()) == raw
    else:
        with path.open("xb") as out:
            out.write(gzip.compress(raw,mtime=0))


def quote_snapshot(t, name, probes, run, rows, by_seq):
    bounds = calibrated(probes[name],run["start"],t,True)["range_ms"]
    snap = phase(t,rows,bounds)
    for item in snap.get("symbols",{}).values():
        quotes = [by_seq[key] for key in item["sequences"]]
        for side in ("ask","bid"):
            item[side+"_values"] = sorted({q[side] for q in quotes},key=Decimal)
    return snap

def direction(before, now, by_seq):
    if not (before["usable"] and now["usable"]):
        return None
    signs = {}
    for symbol in SYMBOLS:
        sequences = before["symbols"][symbol]["sequences"] + now["symbols"][symbol]["sequences"]
        delta = [Decimal(by_seq[i]["bid_contracts"])-Decimal(by_seq[i]["ask_contracts"]) for i in sequences]
        if all(x>0 for x in delta):
            signs[symbol] = 1
        elif all(x<0 for x in delta):
            signs[symbol] = -1
        else:
            return None
    return signs

def score(evidence,slot,source_path=None):
    rows = evidence["books_and_controls"]
    by_seq = {r["observation_seq"]:r for r in rows}
    run = evidence["run"]
    assert run["slot"] == slot and len(by_seq) == len(rows)
    probes = run["probes"] if "probes" in run else {k:v["before"] for k,v in run["phases"].items()}

    def snapshot(t,name):
        return quote_snapshot(t,name,probes,run,rows,by_seq)

    checks = []
    result = dict(slot=slot, source_sha256=digest((source_path or SOURCES[slot]).read_bytes()), record_count=evidence["total_rows"],
                  fixed_entry=snapshot(slot+30,"entry"),fixed_exit=snapshot(slot+630,"exit"),
                  search=checks,decision=None,directions=None,attempt=None,exit=None,outcomes=None)
    for t in range(slot+30,slot+41):
        at = snapshot(t,"entry")
        checks.append(dict(t=t,quote=at))
        if not at["usable"]:
            continue
        prior = snapshot(t-2,"entry")
        signs = direction(prior,at,by_seq)
        attempt = snapshot(t+1,"entry")
        exit_ = snapshot(t+601,"exit")
        assert (t+1)//3600 == (t+601)//3600
        label = dict(status="signal",directions=signs) if signs else None
        result.update(decision=t,prior=prior,directions=signs,attempt=attempt,exit=exit_,
                      outcomes=scenarios(attempt,exit_,evidence["products"],label))
        break
    return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("slots",type=int,choices=list(SOURCES),nargs="+")
    cli.add_argument("--seal",action="store_true")
    args = cli.parse_args()
    assert filehash(PROTOCOL) == PROTOCOL_SHA
    for slot in args.slots:
        if args.seal and slot in SLOTS:
            seal(slot)
        evidence = json.loads(gzip.decompress(SOURCES[slot].read_bytes()))
        result = score(evidence,slot)
        result.update(protocol_sha256=PROTOCOL_SHA, account_pnl=None,orders=0)
        path = ROOT/f"quote_queue_{slot}_results.json"
        if path.exists():
            assert json.loads(path.read_bytes()) == result
        else:
            path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print(slot,"observations",result["record_count"],"delay",result["decision"]-slot if result["decision"] else None,
              "direction",result["directions"],"attempt", (result["attempt"] or {}).get("usable"),
              "exit",(result["exit"] or {}).get("usable"),"controls",(result["outcomes"] or {}).get("always_long"))


if __name__ == "__main__":
    main()
