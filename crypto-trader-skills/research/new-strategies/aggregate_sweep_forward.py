"""Conditional, public-only forward observation of the frozen aggregate sweep."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import subprocess
import gzip
import json
import os
import time

from aggregate_sweep import endpoint, select
from aligned_pair_capture import probe, stamp
from aligned_pair_checks import provider_bounds
from paired_clock import OUT as BENCHMARK, T as BENCHMARK_TIMES
from paired_clock_checks import run as verify_benchmark
from roster_books import ROOT, blob, read, save
import roster_books_capture
from sweep_depletion import FIVE, at, decide, tape, top
from sweep_depletion_replay import markout

F = Path("F:/Trade-research-scratch/aggregate-sweep-forward-dec03")
REG = ROOT / "aggregate_sweep_forward_protocol.md"
SOCKET = ROOT / "sweep_depletion_socket.mjs"
SOCKET_PIN = "bdee698e3481ec4ee8b6d38c4734bfda43e0fb34897272c3bbd1d244b43f53bf"


def utc(hour, minute, second):
    return int(datetime(2026,12,3,hour,minute,second,tzinfo=timezone.utc).timestamp())


SLOTS = (utc(20,0,33), utc(20,18,33))
START_LIMIT = SLOTS[0] - 84
END = SLOTS[-1] + 613


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def from_benchmark(data):
    times = tuple(case["t"] for case in data["cases"])
    if times != tuple(BENCHMARK_TIMES) or data.get("orders") != 0:
        raise ValueError("Incomplete or inconsistent paired sample")
    return data["within_session_benchmark"] is True


def prove_benchmark():
    if not BENCHMARK.is_file():
        raise ValueError("Full paired benchmark has not been published")
    raw = BENCHMARK.read_bytes()
    record = json.loads(gzip.decompress(raw))
    if not from_benchmark(record):
        raise ValueError("The full paired benchmark did not pass")
    counts = verify_benchmark()
    if (counts.get("checked_coin_channel_arm", 0) < 1
            or BENCHMARK.read_bytes() != raw):
        raise ValueError("Independent paired verification did not complete")
    return sha256(raw).hexdigest()


def socket_source():
    original = SOCKET.read_bytes()
    assert sha256(original).hexdigest() == SOCKET_PIN
    iso = lambda t: datetime.fromtimestamp(t,timezone.utc).strftime("%H:%M:%SZ").encode()
    old = (b"19:30:43Z", b"19:07:04Z")
    assert all(original.count(x)==1 for x in old)
    return original.replace(old[0], iso(END)).replace(old[1],iso(START_LIMIT))


def wait(t, proc):
    while time.time() < t:
        if (F/"STOP").exists() or proc.poll() is not None:
            return False
        time.sleep(min(.2,max(0,t-time.time())))
    return not (F/"STOP").exists() and proc.poll() is None


def witness(t, frames, ref, terms):
    earlier, current = frames[t-70], frames[t-10]
    if not (earlier["bounds"] and current["bounds"]):
        choices = None
    else:
        strict = decide(earlier["phase"],current["phase"],terms)
        choices = dict(strict=strict, aggregate=select(strict,terms))
    proposal = dict(entry=t, frames=[t-70,t-10], status="scored" if choices else "missing_timing_proof",
                    choices=choices)
    payload = blob(proposal)
    path = F / f"witness-{t}.json"
    with path.open("xb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    saved = stamp()
    try:
        _, upper = provider_bounds(current["probe"],ref,t,True)
        early_by = t-saved[0]/1e9-float(upper)/1000
    except (AssertionError, ValueError, KeyError):
        early_by = None
    time_consistent = abs((saved[0]-ref[0])-(saved[1]-ref[1])) <= 10**7
    save(F / f"seal-{t}.json",dict(saved=saved,sha256=digest(path),lead_s=early_by,
         valid=bool(time_consistent and early_by is not None and early_by > 0)))


def capture_slot(t, ref, terms, proc):
    frames = {}
    for u in (t-70,t-10,t,t+600):
        if not wait(u-8,proc):
            return
        utc_probe = probe()
        try:
            bounds = list(map(float,provider_bounds(utc_probe,ref,u,True)))
        except (AssertionError, ValueError, KeyError):
            bounds = None
        if not wait(u+1.1,proc):
            return
        data = dict(bounds=bounds,probe=utc_probe,phase=at(u,tape(F/"native.jsonl"),FIVE,bounds))
        save(F / f"frame-{u}.json",data)
        frames[u] = data
        if u == t-10:
            witness(t,frames,ref,terms)


def capture(benchmark_sha):
    F.mkdir(parents=True,exist_ok=True)
    if (F/"STOP").exists() or time.time() >= START_LIMIT:
        raise ValueError("Observation canceled or original enrollment elapsed")
    (F/"once.lock").open("x").close()
    ref = stamp()
    roster_books_capture.SCRATCH=F
    catalog = roster_books_capture.public_catalog()
    save(F/"products.json",catalog)
    script = F/"socket.mjs"
    script.write_bytes(socket_source())
    with (F/"socket.log").open("x") as log:
        proc = subprocess.Popen(["node",str(script),str(F)],stdout=log,stderr=log,
                     creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
        try:
            save(F/"registration.json",dict(slots=SLOTS, reference=ref, registered=stamp(),
                 protocol_sha256=digest(REG),socket_sha256=digest(script),benchmark_sha256=benchmark_sha,
                 launcher_pid=os.getpid(),node_pid=proc.pid))
            with ThreadPoolExecutor(max_workers=2) as pool:
                work = {slot:pool.submit(capture_slot,slot,ref,catalog["products"],proc) for slot in SLOTS}
                for slot, task in work.items():
                    try:
                        task.result()
                    except (AssertionError, OSError, ValueError) as failure:
                        save(F/f"error-{slot}.json",dict(kind=type(failure).__name__,detail=str(failure)))
            wait(END+2,proc)
            proc.wait(timeout=5)
        except BaseException:
            (F/"STOP").touch()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)
            raise
        finally:
            save(F/"launcher-end.json",dict(stamp=stamp(),code=proc.poll()))


def report():
    source = read(F/"registration.json")
    end = read(F/"terminal.json")
    rows = tape(F/"native.jsonl")
    assert source["slots"]==list(SLOTS) and source["protocol_sha256"]==digest(REG)
    assert source["benchmark_sha256"]==digest(BENCHMARK)
    assert end["reason"]=="deadline" and len(rows)==end["records"]
    assert all(x["sequence"]==i for i,x in enumerate(rows))
    assert all(x["wall_ms"]<=y["wall_ms"] and x["mono_us"]<=y["mono_us"] for x,y in zip(rows,rows[1:]))
    terms=read(F/"products.json")["products"]
    result={}
    for t in SLOTS:
        path=F/f"witness-{t}.json"
        if not (path.exists() and (F/f"seal-{t}.json").exists()):
            result[t]=dict(status="missing_preentry_witness")
            continue
        proposal=read(path)
        seal=read(F/f"seal-{t}.json")
        assert seal["sha256"]==digest(path)
        if not seal["valid"] or not proposal["choices"]:
            result[t]=dict(status="unverified_preentry_witness",proposal=proposal,seal=seal)
            continue
        if not all((F/f"frame-{u}.json").exists() for u in (t-70,t-10,t,t+600)):
            result[t]=dict(status="missing_required_frame",proposal=proposal,seal=seal)
            continue
        frames={}
        for u in (t-70,t-10,t,t+600):
            f=read(F/f"frame-{u}.json")
            assert f["phase"]==at(u,rows,FIVE,f["bounds"])
            if f["bounds"]:
                actual=provider_bounds(f["probe"],source["reference"],u,True)
                assert max(abs(float(x)-y) for x,y in zip(actual,f["bounds"]))<.001
            frames[u]=f
        wall, mono = seal["saved"]
        anchor_wall, anchor_mono = source["reference"]
        _, upper = provider_bounds(frames[t-10]["probe"],source["reference"],t,True)
        lead = t-wall/1e9-float(upper)/1000
        assert lead == seal["lead_s"] and lead > 0
        assert abs(wall-anchor_wall-mono+anchor_mono) <= 10**7
        phase={u:f["phase"] for u,f in frames.items()}
        strict=decide(phase[t-70],phase[t-10],terms)
        offers=select(strict,terms)
        assert blob(proposal["choices"])==blob(dict(strict=strict,aggregate=offers))
        outcomes={}
        for label,offer in (("aggregate",offers["flexible"]),("strict",strict["selected"])):
            score=endpoint(t,phase,offer,strict,terms)
            if score["status"]=="public_quote_diagnostic":
                roster=offer["roster"]
                directions=offer["sides"]
                before={s:top(phase[t][s]) for s in roster}
                after={s:top(phase[t+600][s]) for s in roster}
                score["matched_reverse"]=markout(roster,{s:-d for s,d in directions.items()},before,after,terms)
                score["matched_all_long"]=markout(roster,dict.fromkeys(roster,1),before,after,terms)
            outcomes[label]=score
        result[t]=dict(status="verified_public_window",probes_and_frames=frames,
                       proposal=proposal,seal=seal,comparison=outcomes)
    return dict(registration_sha256=digest(REG),public_feed_sha256=digest(F/"native.jsonl"),
                benchmark_sha256=source["benchmark_sha256"],windows=result,orders=0,account_pnl=None)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("action",choices=("capture","report"))
    args=cli.parse_args()
    if args.action=="capture":
        capture(prove_benchmark())
    else:
        data=report()
        dest=ROOT/"aggregate_sweep_forward_results.json.gz"
        packed=gzip.compress(blob(data),mtime=0)
        if dest.exists():
            assert dest.read_bytes()==packed
        else:
            with dest.open("xb") as f:f.write(packed)
        print(dest.name,digest(dest),{t:r["status"] for t,r in data["windows"].items()})
