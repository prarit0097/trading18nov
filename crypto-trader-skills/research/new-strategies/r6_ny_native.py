"""Single-use public New York R6 market companion. Source and account enrollment stay separate."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import time
import uuid

from aligned_pair_capture import probe, stamp
from r6_london_native import digest, read_decision
from round6_enrollment import registered_directory

ROOT = Path(__file__).resolve().parent
LOCAL = Path("F:/Trade-research-scratch/r6-newyork-native-20261203")
REG = ROOT / "r6_ny_native_registration.json"
FIRST = 1796307900
CLOCKS = tuple(range(FIRST, FIRST + 5400, 300))
TARGETS = sorted(set(CLOCKS) | {t + 600 for t in CLOCKS})
START, END = FIRST - 45, CLOCKS[-1] + 675
CAP = 124
PROGRAMS = ("r6_ny_native.py", "r6_ny_native_audit.py", "r6_ny_observer.py", "r6_ny_native_protocol.md",
            "r6_london_native.py", "r6_london_native_audit.py", "r6_london_native_stop.cjs",
            "r6_london_native_protocol.md", "aligned_pair_capture.py", "observer_clock.py", "round6_enrollment.py")
SCHEDULE = "41abaf800216ac8dd547cfd1871d43091fcd82cc0c2f00648dccba15931a47f9"
RECORDER = "5ba9709713d4c4a05445aa0fa571f52476e0bf88dd99190d9da3e490552e5fe4"


def expected():
    source = ROOT/"positioning_session_newyork.json"
    assert digest(source, True) == SCHEDULE and digest(ROOT/"passive_microtape.mjs", True) == RECORDER
    info = json.loads(source.read_bytes())
    assert [info["first"], info["last"], info["slots"]] == [FIRST, CLOCKS[-1], 18]
    assert all(digest(ROOT/name) == sha for name,sha in info["versions"].items())
    return dict(schedule_sha=SCHEDULE, recorder_sha=RECORDER, tools={f:digest(ROOT/f) for f in PROGRAMS},
                clocks=list(CLOCKS), probes=TARGETS, start=START, end=END, cap_mib=CAP,
                transport="wss://socket-ind-pub.testnet.deltaex.org", orders=0)


def checked():
    r = json.loads(REG.read_bytes())
    at = r.pop("registered")
    assert at < START and r == expected()
    return at


def path(name):
    return LOCAL/name


def read_state():
    return json.loads(path("checkpoint.json").read_bytes())


def checkpoint(s):
    s["heartbeat"] = stamp()
    t = path("checkpoint.tmp")
    t.write_text(json.dumps(s,allow_nan=False,separators=(",",":")),encoding="utf8")
    for attempt in range(8):
        try:
            t.replace(path("checkpoint.json"))
            return
        except PermissionError:
            if attempt == 7:raise
            time.sleep(.025*(attempt+1))


def stopped(token):
    try:return path("stop.request").read_text(encoding="ascii").strip()==token
    except FileNotFoundError:return False


def request_stop(pid):
    s=read_state()
    token=path("once.lock").read_text(encoding="ascii")
    assert s["launcher_pid"]==pid and s["token"]==token and s["program"]==digest(Path(__file__))
    if s["stage"]!="terminal" and not stopped(token):
        with path("stop.request").open("x",encoding="ascii") as f:f.write(token)


def run():
    at=checked()
    LOCAL.mkdir(parents=True,exist_ok=True)
    token=uuid.uuid4().hex
    with path("once.lock").open("x",encoding="ascii") as f:f.write(token)
    state=dict(registered=at, launcher_pid=os.getpid(), recorder_pid=None, program=digest(Path(__file__)),
               token=token, start=stamp(), stage="waiting", terminal=None, decisions={}, probes={})
    checkpoint(state)
    reason="launcher_failure"
    child=None
    log=None
    try:
        while time.time()<START and not stopped(token):
            time.sleep(min(.25,max(0,START-time.time())))
        if stopped(token):
            reason="owner_or_quota_stop_before_start"
            return
        if time.time()>START+5:
            reason="missed_fixed_launch"
            return
        checked()
        if shutil.disk_usage(LOCAL).free < (2*CAP+20)*2**20:
            reason="disk_reserve";return
        log=path("recorder.log").open("xb")
        child=subprocess.Popen([shutil.which("node"),"--require",str(ROOT/"r6_london_native_stop.cjs"),
                                str(ROOT/"passive_microtape.mjs"),str(LOCAL),str(END-START),str(CAP)],
                               stdout=log,stderr=subprocess.STDOUT,
                               env=dict(os.environ,R6_NATIVE_TOKEN=token,R6_NATIVE_LOCAL_ROOT=str(LOCAL)))
        state.update(recorder_pid=child.pid,capture_start=stamp(),stage="recording")
        checkpoint(state)
        pending={}
        with ThreadPoolExecutor(1) as pool:
            while child.poll() is None:
                now=time.time()
                if stopped(token) or now>END+12:
                    reason="owner_or_quota_stop" if stopped(token) else "end_deadline"
                    break
                changed=False
                for target in TARGETS:
                    key=str(target)
                    if key in state["probes"] or key in pending or now<target-12:continue
                    if now>target-7:
                        state["probes"][key]={"error":"missed_preprobe"};changed=True
                    else:pending[key]=pool.submit(probe)
                for key,future in list(pending.items()):
                    if future.done():
                        try:state["probes"][key]=future.result()
                        except (OSError,ValueError,TimeoutError) as err:state["probes"][key]={"error":type(err).__name__}
                        del pending[key];changed=True
                for slot in CLOCKS:
                    key=str(slot)
                    if key in state["decisions"] or now<slot:continue
                    if now>=slot+60:
                        row={"status":"no_original_verified_in_minute"}
                    else:
                        try:row=read_decision(slot)
                        except (OSError,ValueError,KeyError,TypeError,ArithmeticError):row=None
                    if row is not None:
                        state["decisions"][key]=row;changed=True
                if changed or now-state["heartbeat"][0]/1e9>=5:checkpoint(state)
                time.sleep(.12)
            else:
                reports=list(LOCAL.glob("run-*/status.json"))
                reason=(json.loads(reports[0].read_bytes()).get("terminal") if len(reports)==1 else None) or "unexpected_recorder_exit"
    finally:
        if child is not None and child.poll() is None:
            if not path("stop.request").exists():path("stop.request").write_text(token,encoding="ascii")
            try:child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.terminate();child.wait(timeout=8);reason="unclean_stop"
        if log:log.close()
        state.update(stage="terminal",terminal=reason,finish=stamp(),
                     missing_clocks=[t for t in CLOCKS if str(t) not in state["decisions"]],
                     missing_probes=[t for t in TARGETS if str(t) not in state["probes"]])
        checkpoint(state)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("action",choices=["register","check","run","status","stop"])
    ap.add_argument("--launcher-pid",type=int)
    args=ap.parse_args()
    if args.action=="register":
        assert time.time()<START and not list(registered_directory(FIRST).glob("[0-9]*.json"))
        r=expected();r["registered"]=time.time()
        with REG.open("x",encoding="utf8",newline="\n") as f:json.dump(r,f,indent=2);f.write("\n")
    elif args.action=="run":run()
    elif args.action=="check":print("registration OK",checked(),len(CLOCKS),"clocks")
    else:
        if args.action=="stop":request_stop(args.launcher_pid)
        s=read_state();print(json.dumps({k:s.get(k) for k in ("stage","terminal","launcher_pid","recorder_pid","heartbeat")}))
