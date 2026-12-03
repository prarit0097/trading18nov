"""Read only sealed New York market files and the original minute's R6 witness."""
from hashlib import sha256
import gzip
import json
import sys

from r6_london_native_audit import SYMS, bounds, phase
import r6_ny_native as c


def observation():
    files=list(c.LOCAL.glob("run-*/status.json"))
    if not files:return [],None
    assert len(files)==1
    manifest=json.loads(files[0].read_bytes())
    assert manifest["program_sha256"]==c.RECORDER and set(manifest["symbols"])==set(SYMS)
    assert manifest["source"]=="wss://socket-ind-pub.testnet.deltaex.org"
    assert set(manifest["channels"])=={"ob_l1","mark_price","trades"} and manifest["raw_bytes"]<=c.CAP*2**20
    seq=ms=0;series=[]
    for chunk in manifest["chunks"]:
        packed=(files[0].parent/chunk["file"]).read_bytes()
        assert sha256(packed).hexdigest()==chunk["sha256"]
        raw=gzip.decompress(packed)
        assert sha256(raw).hexdigest()==chunk["uncompressed_sha256"]
        lines=raw.splitlines()
        assert len(lines)==chunk["rows"]
        for line in lines:
            row=json.loads(line)
            assert row["observation_seq"]==seq+1 and row["received_ms"]>=ms
            seq=row["observation_seq"];ms=row["received_ms"]
            if row["kind"] in {"book","mark","control"}:series.append(row)
    return series,{k:manifest[k] for k in ("program_sha256","start_ms","nominal_end_ms","raw_bytes","counts","chunks","terminal")}


def audit():
    c.checked();state=c.read_state();series,manifest=observation();slots={}
    for t in c.CLOCKS:
        row=state["decisions"].get(str(t))
        if row is None:
            slots[t]={"status":"unobserved" if state["terminal"] else "pending"}
            continue
        result={"status":row["status"]};slots[t]=result
        if row.get("sha256"):
            raw=(c.registered_directory(t)/f"{t}.json").read_bytes()
            assert sha256(raw).hexdigest()==row["sha256"]
            original=json.loads(raw)
            assert original["observed_at"]==row["original_observed_at"]
            result.update(receipt_sha256=row["sha256"],observed_at=original["observed_at"],
                          original_finding=row.get("family_status"),reasons=row.get("reasons"))
        if row["status"]!="verified_original_public_signal":continue
        at=row["verified"][0]/1e9
        assert t<=row["original_observed_at"]<=row["first_read"][0]/1e9<=at<t+60
        assert set(row["sides"])==set(SYMS) and all(v in (-1,1) for v in row["sides"].values())
        result.update(sides=row["sides"],phases={})
        for key,v,prior in (("producer",row["original_observed_at"],t),("entry",at,t),("exit",at+600,t+600)):
            offset=bounds(state["probes"].get(str(prior)),v,state["capture_start"])
            result["phases"][key]=dict(host_time=v,evidence=phase(v*1000,offset,series))
    return dict(registration_sha256=c.digest(c.REG,True),terminal=state["terminal"],
                recorder=manifest,slots=slots,orders=0,account_pnl=None)


if __name__=="__main__":
    result=audit()
    if "--save" in sys.argv:
        assert result["terminal"]
        path=c.ROOT/"r6_ny_native_results.json.gz"
        raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        if path.exists():assert gzip.decompress(path.read_bytes())==raw
        else:path.write_bytes(gzip.compress(raw,mtime=0))
    print(json.dumps({k:r["status"] for k,r in result["slots"].items()}))
