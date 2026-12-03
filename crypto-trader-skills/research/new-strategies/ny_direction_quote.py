"""Join two original live R6 directions to fixed future native quote endpoints."""
import json
import sys
import time
from hashlib import sha256

from aligned_pair import calibrated, scenarios
from aligned_pair_capture import stamp, wait_until
from mark_convergence import PRODUCTS, ROOT, SCRATCH, SYMBOLS, filehash, save_json
from mark_frontier_forward import PIN as NATIVE_PROTOCOL, SLOTS, persist
from quote_queue import project_capture, quote_snapshot
from round6_enrollment import registered_directory
from round6_live import propose

PROTOCOL = "df94989d86fad8a60224b0e3fa4e758fae740b2d5f8ad3dccf0fa5273b46d32e"
FAMILY = "large_trader_divergence"
TRANSPORT = {"incomplete_or_stale_delta_books", "missing_current_product_metadata"}


def signed(source, slot):
    ext,hist = source["features"],source["history"]
    reasons = set(source["reasons"])
    if reasons-TRANSPORT or source["revisions"] or set(hist)!=set(SYMBOLS) or set(ext)!=set(SYMBOLS):
        return None
    if not slot-60<=source["external_start"]<=source["external_end"]<=slot<=source["observed"]<slot+35:
        return None
    for s in SYMBOLS:
        if [v["time"] for v in ext[s]]!=list(range(slot-2400,slot-300,300)):
            return None
        if [v["time"] for v in hist[s]]!=list(range(slot-7200,slot,300)) or hist[s][-1]["volume"]<=0:
            return None
    sides = propose(ext,{s:hist[s][-1]["close"] for s in SYMBOLS})[FAMILY]
    if sides != source["original"].get("sides"):
        raise ValueError("Original sides disagree with frozen rule")
    if not sides or set(sides)!=set(SYMBOLS) or any(d not in (-1,1) for d in sides.values()):
        return None
    return sides


def witness(slot):
    path=registered_directory(slot)/f"{slot}.json"
    folder=SCRATCH/str(slot)
    folder.mkdir(exist_ok=True,parents=True)
    meta=folder/"ny-direction-registration.json"
    assert time.time()<slot-25
    persist(meta,dict(slot=slot,protocol=PROTOCOL,registered=stamp()))
    wait_until(slot+18)
    while not path.exists() and time.time()<slot+32:
        time.sleep(.15)
    before=stamp()
    record=dict(slot=slot,registration=json.loads(meta.read_bytes()),begin=before,source=None,receipt_sha256=None,sides=None)
    if path.exists():
        raw=path.read_bytes()
        doc=json.loads(raw)
        ext=doc.get("external")
        if ext and doc.get("findings",{}).get(FAMILY):
            source=dict(features=ext["features"],external_start=ext["started"],external_end=ext["finished"],
                        history=doc["history"],reasons=doc["reasons"],revisions=doc["revisions"],
                        observed=doc["observed_at"],original=doc["findings"][FAMILY])
            record.update(source=source,receipt_sha256=sha256(raw).hexdigest(),sides=signed(source,slot))
    persist(folder/"ny-direction-receipt.json",record)
    persist(folder/"ny-direction-saved.json",dict(saved=stamp()))
    print(slot,record["sides"],flush=True)


def seal(slot):
    folder=SCRATCH/str(slot)
    cap=json.loads((folder/"capture.json").read_bytes())
    assert cap["slot"]==slot and cap["protocol"]==NATIVE_PROTOCOL and cap["returncode"]==0
    tape=project_capture(slot,NATIVE_PROTOCOL)
    src=json.loads((folder/"ny-direction-receipt.json").read_bytes())
    when=json.loads((folder/"ny-direction-saved.json").read_bytes())["saved"]
    assert src["registration"]["protocol"]==PROTOCOL and src["registration"]["registered"][0]/1e9<slot-25
    source=src["source"]
    if source:
        raw=(registered_directory(slot)/f"{slot}.json").read_bytes()
        assert src["receipt_sha256"]==sha256(raw).hexdigest() and signed(source,slot)==src["sides"]
    bounds=calibrated(cap["probes"]["entry"],cap["start"],slot+45,True)["range_ms"]
    stamps=[src["begin"],when]
    stable=all(abs((w-cap["start"][0])-(m-cap["start"][1]))<=10_000_000 for w,m in stamps)
    witnessed=bool(bounds and stable and src["begin"][0]/1e9+bounds[0]/1000>=slot
                   and when[0]/1e9+bounds[1]/1000<slot+35)
    rows=tape["books_and_controls"];by_seq={r["observation_seq"]:r for r in rows}
    entry,ending=[quote_snapshot(slot+off,k,cap["probes"],cap,rows,by_seq) for off,k in ((45,"entry"),(645,"exit"))]
    sides=src["sides"] if witnessed else None
    comparisons=None
    if sides and entry["usable"] and ending["usable"]:
        arms=scenarios(entry,ending,tape["products"],dict(status="signal",directions=sides))
        comparisons={k:arms[k] for k in ("candidate","reverse","always_long")}
    result=dict(protocol=PROTOCOL,slot=slot,receipt=src,saved=when,bounds=bounds,witnessed=witnessed,
                entry=entry,exit=ending,comparisons=comparisons,orders=0,account_net=None)
    save_json(ROOT/f"ny_direction_quote_{slot}.json",result)
    print(slot,witnessed,sides,entry["usable"],ending["usable"],comparisons)


if __name__=="__main__":
    action,epoch=sys.argv[1:];slot=int(epoch)
    assert slot in SLOTS and filehash(ROOT/"ny_direction_quote_protocol.md")==PROTOCOL
    {"witness":witness,"seal":seal}[action](slot)
