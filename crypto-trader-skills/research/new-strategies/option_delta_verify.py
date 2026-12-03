"""Offline verification from original public response bytes and all event clocks."""
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json

ROOT=Path(__file__).resolve().parent
def packed(name):
    return json.loads(gzip.decompress((ROOT/name).read_bytes()))

def main():
    registry=(ROOT/"option_census_signals.json").read_bytes()
    census=json.loads(registry)
    result=json.loads((ROOT/"option_delta_results.json").read_bytes())
    assert sha256(registry).hexdigest()==result["signal_registry_sha256"]
    assert sum(map(lambda d:sum(d.values()),census["monthly"].values()))==result["registered_scheduled"]==7296
    events=[(v["t"],v["month"],v["side"]) for v in census["events"]]
    assert len(events)==len(set(t for t,m,d in events))==result["directed_signals"]==10
    days={datetime.fromtimestamp(t,timezone.utc).date().isoformat() for t,m,s in events}
    assert days=={"2026-02-05","2026-02-06","2026-03-08"}
    assert Counter((m,s) for _,m,s in events)=={("2026-02",1):5,("2026-02",-1):4,("2026-03",-1):1}
    raw=packed("option_delta_raw.json.gz")
    data=packed("option_delta_evidence.json.gz")
    assert all(sha256(v.encode()).hexdigest()==k for k,v in raw.items())
    stream_names={s+p for s in ("","MARK:") for p in ("BTCUSD","ETHUSD","SOLUSD","XRPUSD")}
    for day in days:
        a=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
        daily=[r for r in data["receipts"] if r["start"]==a and r["end"]==a+86400 and not r["control"]]
        assert len(daily)==8 and {r["symbol"] for r in daily}==stream_names
        for r in daily:
            payload=json.loads(raw[r["raw_sha256"]])
            assert payload["success"] is True and payload["result"]==[] and r["rows"]==r["kept"]==0
    control,=[r for r in data["receipts"] if r["control"]]
    bars=json.loads(raw[control["raw_sha256"]])["result"]
    assert {b["time"] for b in bars}==set(range(control["start"],control["end"],60)) and len(bars)==60
    diagnostic=packed("option_delta_gap_receipts.json.gz")
    assert Counter(v["resolution"] for v in diagnostic)=={"1m":10,"5m":24,"5s":20}
    assert all(v["rows"]==0 and v["payload"]["success"] is True and not v["payload"]["result"] for v in diagnostic)
    assert {(v["start"]+60,v["symbol"]) for v in diagnostic if v["resolution"]=="5s"}=={(t,s) for t,m,d in events for s in ("BTCUSD","ETHUSD")}
    for t,m,d in events:
        row,=[r for r in result["blocks"][m]["events"] if r["t"]==t]
        for mode in ("original","three_contract_volume"):
            assert all(row[mode][alt]["status"]=="missing_active_prior" for alt in ("candidate","long","mirror"))
        assert all(v is None for v in row["marks"].values())
    n=0
    for month,b in result["blocks"].items():
        for mode in ("original","three_contract_volume"):
            for alt in ("candidate","long","mirror"):
                v=b[mode][alt]
                assert v["priced"]==0 and v["win_rate"] is None and v["full_pnl"] is None
                assert all(v["settled"][key] is None for key in ("gross","fee","drag","net","stress"))
            assert all(v["count"]==0 for v in b[mode]["matched"].values())
        n+=len(b["events"])
    assert n==10 and not result["orders"] and not result["account_fills"]
    print("Verified 7,296 scheduled hours, 10 directions, 24 daily receipts, 54 gap probes, 60 positive-control minutes and all independent model outcomes.")

if __name__=="__main__": main()
