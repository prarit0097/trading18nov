"""Finite, single-use public companion to the original London R6 observer; no broker or private API."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

from aligned_pair_capture import probe,stamp
from ioc_pilot import RULE,registration
from round6_enrollment import registered_directory,unpack

ROOT=Path(__file__).resolve().parent
LOCAL=Path("F:/Trade-research-scratch/r6-london-native-20261203")
REG=ROOT/"r6_london_native_registration.json"
PROTO="b00b86f4d2435d0a262450f1ad90dbe625d8ddd95085c711fed9caecf4897ab0"
SCHED="9d07c40152aff8a96b2b6e7d1732fefe1f0f4b40de5cad91a075e6618dffdb04"
REC="5ba9709713d4c4a05445aa0fa571f52476e0bf88dd99190d9da3e490552e5fe4"
FIRST=1796284500;LAST=FIRST+17*300;CLOCKS=tuple(range(FIRST,LAST+1,300))
BEFORE=FIRST-45;END=LAST+675;CAP=124;STATE=LOCAL/"checkpoint.json";STOP=LOCAL/"stop.request"
NAMES=("r6_london_native.py","r6_london_native_stop.cjs","aligned_pair_capture.py","observer_clock.py","round6_enrollment.py")


def digest(p,binary=False):
    content=p.read_bytes()
    return sha256(content if binary else content.replace(b"\r\n",b"\n")).hexdigest()


def public_registration():
    sched=ROOT/"positioning_session_london.json"
    assert digest(sched,True)==SCHED and digest(ROOT/"passive_microtape.mjs",True)==REC
    assert digest(ROOT/"r6_london_native_protocol.md")==PROTO
    src=json.loads(sched.read_bytes())
    assert (src["first"],src["last"],src["slots"])==(FIRST,LAST,18)
    assert all(digest(ROOT/k)==v for k,v in src["versions"].items())
    return dict(protocol_sha256=PROTO,original_schedule_sha256=SCHED,source_sha256=REC,
                tools={p:digest(ROOT/p) for p in NAMES},slots=CLOCKS,probe_utc=sorted(set(CLOCKS)|{t+600 for t in CLOCKS}),
                record_start_utc=BEFORE,record_end_utc=END,duration_seconds=END-BEFORE,cap_uncompressed_mib=CAP,
                source="wss://socket-ind-pub.testnet.deltaex.org",symbols=["BTCUSD","ETHUSD","SOLUSD","XRPUSD"],
                subscriptions=["ob_l1","mark_price","trades"],orders=0)


def checked():
    expected=public_registration();actual=json.loads(REG.read_bytes())
    value=actual.pop("registered_host_utc")
    assert value<BEFORE and json.loads(json.dumps(expected))==actual
    return value


def write_state(cap):
    tmp=STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cap,sort_keys=True,allow_nan=False,separators=(",",":")),encoding="utf8")
    tmp.replace(STATE)


def stop_requested(token):
    try:return STOP.read_text(encoding="ascii").strip()==token
    except FileNotFoundError:return False


def read_decision(slot):
    directory=registered_directory(slot)
    path=directory/f"{slot}.json"
    if not path.is_file():return None
    raw=path.read_bytes();visible=stamp()
    row=json.loads(raw)
    out=dict(sha256=sha256(raw).hexdigest(),original_observed_at=row.get("observed_at"),first_read=visible,
             original_status=row.get("status"),market_input_sha256=row.get("market_input_sha256"),
             family_status=row.get("findings",{}).get(RULE,{}).get("status"),reasons=row.get("reasons",[]))
    if slot%3600==0 or slot//3600!=(slot+600)//3600:out["status"]="original_funding_exclusion"
    elif not slot<=visible[0]/1e9<slot+60:out["status"]="source_late_or_not_yet_observed"
    else:
        try:
            evidence=unpack(registration("delta-demo-public-inspection",slot),time.time())
            verified=stamp()
            if path.read_bytes()!=raw or verified[0]/1e9>=slot+60:
                out["status"]="original_changed_or_expired"
            else:out.update(status="verified_original_public_signal",sides=evidence["sides"],verified=verified)
        except (ValueError,KeyError,TypeError,OSError,ArithmeticError,AssertionError):
            out["status"]="original_ineligible_or_incomplete"
    return out


def record():
    registered=checked();LOCAL.mkdir(exist_ok=True,parents=True);token=uuid.uuid4().hex
    now=stamp()
    with (LOCAL/"once.lock").open("x",encoding="ascii") as f:f.write(token)
    cap=dict(token=token,launcher_pid=os.getpid(),registered=registered,program=digest(Path(__file__)),started=now,
             stage="waiting",recorder_pid=None,probes={},decisions={},terminal=None,expected_end=END)
    write_state(cap);child=None;log=None;reason=None
    deadlines=sorted(set(CLOCKS)|{t+600 for t in CLOCKS})
    def heartbeat():
        cap["heartbeat"]=stamp();write_state(cap)
    try:
        last_beat=time.monotonic()
        while time.time()<BEFORE and not stop_requested(token):
            if time.monotonic()-last_beat>=5:
                heartbeat();last_beat=time.monotonic()
            time.sleep(min(.3,max(0,BEFORE-time.time())))
        if stop_requested(token):reason="quota_or_owner_stop_before_start";return
        if time.time()>BEFORE+5:reason="missed_fixed_start";return
        checked()
        if shutil.disk_usage(LOCAL).free<(2*CAP+20)*1024**2:reason="insufficient_disk_at_start";return
        log=(LOCAL/"recorder.log").open("xb")
        cmd=[shutil.which("node"),"--require",str(ROOT/"r6_london_native_stop.cjs"),str(ROOT/"passive_microtape.mjs"),
             str(LOCAL),str(END-BEFORE),str(CAP)]
        child=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,R6_NATIVE_LOCAL_ROOT=str(LOCAL),R6_NATIVE_TOKEN=token))
        cap.update(recorder_pid=child.pid,capture_start=stamp(),stage="recording");heartbeat()
        done={};last_beat=time.monotonic()
        with ThreadPoolExecutor(1) as pool:
            while child.poll() is None:
                if stop_requested(token):reason="quota_or_owner_stop";break
                ts=time.time();dirty=False
                for target in deadlines:
                    if target in done or str(target) in cap["probes"] or ts<target-12:continue
                    if ts>target-7:
                        cap["probes"][str(target)]=dict(error="missed_preprobe");dirty=True
                    else:done[target]=pool.submit(probe)
                for target in list(done):
                    if done[target].done():
                        cap["probes"][str(target)]=done.pop(target).result();dirty=True
                for slot in CLOCKS:
                    if ts<slot or str(slot) in cap["decisions"]:continue
                    if ts>=slot+60:
                        cap["decisions"][str(slot)]=dict(status="no_original_verified_in_minute");dirty=True;continue
                    try:receipt=read_decision(slot)
                    except (OSError,ValueError,KeyError,TypeError):receipt=None
                    if receipt is not None:cap["decisions"][str(slot)]=receipt;dirty=True
                if dirty or time.monotonic()-last_beat>=4:
                    heartbeat();last_beat=time.monotonic()
                if ts>END+12:reason="fixed_deadline";break
                time.sleep(.13)
        if reason is None:
            manifests=list(LOCAL.glob("run-*/status.json"))
            reason=json.loads(manifests[0].read_bytes()).get("terminal") if len(manifests)==1 else "missing_recorder_manifest"
            reason=reason or "unexpected_recorder_exit"
    finally:
        if child is not None and child.poll() is None:
            if not STOP.exists():STOP.write_text(token,encoding="ascii")
            try:child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.terminate();child.wait(timeout=8);reason="unclean_stop_retained_prefix"
        if log is not None:log.close()
        cap.update(stage="terminal",terminal=reason or "launcher_error",finish=stamp(),recorder_returncode=None if child is None else child.returncode)
        cap["missing_clocks"]=[t for t in CLOCKS if str(t) not in cap["decisions"]]
        cap["missing_probe_targets"]=[t for t in deadlines if str(t) not in cap["probes"]]
        heartbeat()


def control(action,identity):
    info=json.loads(STATE.read_bytes())
    if action=="stop":
        token=(LOCAL/"once.lock").read_text(encoding="ascii")
        assert info["launcher_pid"]==identity and info["token"]==token and info["program"]==digest(Path(__file__))
        if info["stage"]!="terminal" and not STOP.exists():
            with STOP.open("x",encoding="ascii") as out:out.write(token)
    print(json.dumps({k:info.get(k) for k in ("stage","terminal","launcher_pid","recorder_pid","expected_end","heartbeat","missing_clocks")}))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("command",choices=("register","check","run","status","stop"))
    ap.add_argument("--launcher-pid",type=int);args=ap.parse_args()
    if args.command=="register":
        obj=public_registration();now=time.time();assert now<BEFORE
        with REG.open("x",encoding="utf8",newline="\n") as f:json.dump(dict(obj,registered_host_utc=now),f,indent=2);f.write("\n")
    elif args.command=="check":print("Verified public registration",checked(),len(CLOCKS),"clocks")
    elif args.command=="run":record()
    else:control(args.command,args.launcher_pid)
