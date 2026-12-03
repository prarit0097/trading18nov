"""Score independently verified terminal session reports against the registered schedule.

With no reports, all 16 arms remain on their denominators as missing. Registration
checks identify the intended cohort; the producer verifies the actual capture.
"""
import argparse
import csv
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = "701273e25767437e59d9cef16d5f1f04bcd97e92378c8a34aacceaf9038e998a"
PROTOCOL = "3dfdf00b0aa95dc1e69469172280c5dfc1ed15f62ff50a445f6c8ec46804f6ed"
PROTOCOL_LF = "4eb828663a9ae75d2d79ba9c9c500395e3b6c341f1f6dae63c7ccffcdf2185c4"
DAYS = (4, 5, 7, 8)
HOURS = (7, 18)
ARMS = ("phase3", "phase1")
ROSTERS = ("flexible", "fixed")
STAGES = ("selection", "witness", "entry", "exit")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_manifest(protocol_bytes, schedule_bytes):
    # Git checkouts may give either file CRLF or LF. Report identity remains
    # bound to PROTOCOL, the identifier written on the original registration.
    protocol = protocol_bytes.replace(b"\r\n", b"\n")
    manifest = schedule_bytes.replace(b"\r\n", b"\n")
    require(sha256(protocol).hexdigest() == PROTOCOL_LF, "Registered protocol differs")
    require(sha256(manifest).hexdigest() == MANIFEST and MANIFEST.encode() in protocol, "Manifest digest differs")
    return manifest


def schedule():
    manifest = verified_manifest((ROOT / "multiday_quotes_protocol.md").read_bytes(),
                                 (ROOT / "multiday_quotes_schedule.csv").read_bytes())
    schedule = {}
    hours, dates, weekend, phases, clocks = Counter(), Counter(), set(), Counter(), set()
    for row in csv.DictReader(manifest.decode().splitlines()):
        session, arm = int(row["session"]), row["arm"]
        require(session in range(1, 9) and arm in ARMS and (session, arm) not in schedule, "Duplicate or invalid manifest arm")
        def stamp(field):
            dt = datetime.strptime(row[field], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            return int(dt.timestamp())
        entry = stamp("entry")
        day, hour = DAYS[(session-1)//2], HOURS[(session-1)%2]
        expected = datetime(2026, 12, day, hour, 35, 33, tzinfo=timezone.utc)
        date_txt = expected.date().isoformat()
        delta = entry-int(expected.timestamp())
        require(delta == 0 if arm == "phase3" else delta in (-32,28), "Unexpected phase or hour")
        require(entry % 5 == (3 if arm == "phase3" else 1), "Unexpected second modulo five")
        require(stamp("decision") == entry-10 and stamp("exit") == entry+600, "Changed ten-minute span")
        require((entry-10)//28800 == (entry+600)//28800, "Scheduled funding intersection")
        for name in ("decision", "entry", "exit"):
            target = stamp(name)
            require(stamp(name+"_probe") == target-8 and target not in clocks, "Wrong probe timing or duplicate clock")
            clocks.add(target)
        schedule[session,arm] = dict(session=session, date=date_txt, hour=hour, entry=entry)
        if arm == "phase1":
            hours[hour,delta] += 1
            dates[day,delta] += 1
            phases[delta] += 1
        if expected.weekday()>=5:
            weekend.add(day)
    require(len(schedule)==16 and len(clocks)==48 and weekend=={5}, "Incomplete schedule")
    require(phases=={-32:4, 28:4}, "Unbalanced controls")
    require(all(hours[h,d]==2 for h in HOURS for d in phases), "Controls unbalanced by hour")
    require(all(dates[day,offset]==1 for day in DAYS for offset in phases), "Controls unbalanced by date")
    return schedule


def readiness(successes, measured, successful_dates, successful_hours):
    if measured < 6:
        return "indeterminate"
    if successes >= 6 and len(successful_dates)>=3 and all(successful_hours[h]>=2 for h in HOURS):
        return "public_dry_run_readiness_pass"
    return "unqualified"


def preference(pairs):
    measured = sum(pairs[x] for x in ("both_success", "both_veto", "primary_only", "control_only"))
    if measured < 6:
        return "indeterminate"
    if pairs["primary_only"]-pairs["control_only"]>=2:
        return "prefer_primary_phase"
    return "preference_unproved"


def state(raw):
    if raw is None:
        return dict(status="missing",stage="selection",reason="report_not_supplied",measured=False,success=False)
    fields=("status","stage","reason","measured","success")
    require(isinstance(raw,dict) and set(fields)<=raw.keys(), "Incomplete observation status")
    row={name:raw[name] for name in fields}
    require(row["status"] in ("success","veto","missing") and row["stage"] in STAGES,"Unrecognized disposition or stage")
    require(type(row["measured"]) is bool and row["measured"]==(row["status"]!="missing"),"Measured flag inconsistent with disposition")
    require(type(row["success"]) is bool and row["success"]==(row["status"]=="success"),"Success flag inconsistent with disposition")
    require(not row["success"] or row["stage"]=="exit","Success requires a verified exit")
    require(isinstance(row["reason"],str) and row["reason"].strip(),"Missing provenance/reason")
    return row


def assess(reports):
    sched=schedule()
    rows={}
    capture={}
    for report in reports:
        session=report["session"]
        require(type(session) is int and 1<=session<=8 and session not in capture,"Unknown or duplicate session")
        require(report["protocol_sha256"]==PROTOCOL and report["schedule_sha256"]==MANIFEST, "Input is from a different registration")
        capture[session]=report["capture_state"]
        require(isinstance(report["arms"],dict) and not (report["arms"].keys()-set(ARMS)),"Invalid phase name")
        for arm, observation in report["arms"].items():
            require(type(observation["entry"]) is int and observation["entry"]==sched[session,arm]["entry"],"Unregistered entry time")
            # A supplied phase needs explicit labels for both rosters. Omitted phases
            # remain missing on their own registered denominator.
            rows[session,arm]={r:state(observation[r]) for r in ROSTERS}
    pairs={name:0 for name in ("both_success","both_veto","primary_only","control_only","missing_primary","missing_control","missing_both")}
    by_session=[]
    diagnostics={}
    for arm,roster in product(ARMS,ROSTERS):
        diagnostics[arm+"_"+roster]=dict(scheduled=8,measured=0,success=0,missing=0,veto=0,
            completed={s:0 for s in STAGES},first_failure_reason=Counter())
    dates=set(); hours=Counter()
    for session in range(1,9):
        meta=sched[session,"phase3"]
        pair=dict(session=session,date=meta["date"],hour_utc=meta["hour"],capture_state=capture.get(session,"not_supplied"))
        for arm in ARMS:
            obs=rows.get((session,arm),{r:state(None) for r in ROSTERS})
            pair[arm]=dict(entry=sched[session,arm]["entry"],**obs)
            for roster,x in obs.items():
                counts=diagnostics[arm+"_"+roster]
                for key in ("measured","success"):counts[key]+=int(x[key])
                if x["status"]!="success":
                    counts[x["status"]]+=1
                    counts["first_failure_reason"][x["stage"]+"/"+x["reason"]]+=1
                for stage in STAGES[:4 if x["success"] else STAGES.index(x["stage"])]:
                    counts["completed"][stage]+=1
            if arm=="phase3" and obs["flexible"]["success"]:
                dates.add(meta["date"]);hours[meta["hour"]]+=1
        a,b=(pair[arm]["flexible"] for arm in ARMS)
        if not a["measured"] or not b["measured"]:
            key="missing_both" if not (a["measured"] or b["measured"]) else "missing_control" if a["measured"] else "missing_primary"
        else:
            key={ (True,True):"both_success",(False,False):"both_veto",(True,False):"primary_only",(False,True):"control_only"}[a["success"],b["success"]]
        pairs[key]+=1;pair["comparison"]=key;by_session.append(pair)
    primary=diagnostics["phase3_flexible"]
    return dict(scheduled_sessions=8,supplied_session_reports=len(capture),readiness=readiness(primary["success"],primary["measured"],dates,hours),
        primary_measured=primary["measured"],primary_success=primary["success"],successful_dates=sorted(dates),successful_session_counts={h:hours[h] for h in HOURS},
        measurable_pairs=sum(pairs[k] for k in ("both_success","both_veto","primary_only","control_only")),
        phase_preference=preference(pairs),pairs=pairs,stages=diagnostics,sessions=by_session)


def fixtures():
    import copy
    reg=(ROOT/"multiday_quotes_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    manifest=(ROOT/"multiday_quotes_schedule.csv").read_bytes().replace(b"\r\n", b"\n")
    for pe,me in product((b"\n",b"\r\n"),repeat=2):
        assert verified_manifest(reg.replace(b"\n",pe),manifest.replace(b"\n",me))==manifest
    for bad_reg,bad_csv in ((reg+b"X",manifest),(reg,manifest+b"X")):
        try:verified_manifest(bad_reg,bad_csv)
        except ValueError:continue
        raise AssertionError("Altered source text passed the normalization check")
    sched=schedule()
    def build(primary,control,selected=None):
        reports=[]
        for i,(a,b) in enumerate(zip(primary,control),1):
            v=dict(session=i,protocol_sha256=PROTOCOL,schedule_sha256=MANIFEST,capture_state="fixture",arms={})
            for arm,x in zip(ARMS,(a,b)):
                if x=="-":continue
                lab={"s":("success","exit"),"v":("veto","entry"),"m":("missing","exit")}[x]
                obs=dict(status=lab[0],stage=lab[1],reason="fixture",success=x=="s",measured=x!="m")
                v["arms"][arm]=dict(entry=sched[i,arm]["entry"],flexible=obs,fixed=dict(obs))
            if selected is None or i in selected:reports.append(v)
        return reports
    def checked(a,b):
        val=assess(build(a,b));assert sum(val["pairs"].values())==8
        return val
    empty=assess([]);assert empty["primary_measured"]==0 and empty["pairs"]["missing_both"]==8
    assert checked("sssssmmm","ssssssss")["readiness"]=="indeterminate"
    six=checked("ssssss--","ssvvvv--")
    assert six["readiness"]=="public_dry_run_readiness_pass" and len(six["successful_dates"])==3
    assert six["primary_measured"]==6 and six["successful_session_counts"]=={7:3,18:3}
    assert checked("sssssv--","ssvvvv--")["readiness"]=="unqualified"
    assert checked("sssss---","vvvvs---")["phase_preference"]=="indeterminate"
    exact=checked("ssssvv--","ssvvvv--")
    assert exact["phase_preference"]=="prefer_primary_phase" and exact["pairs"]["primary_only"]==2
    one=checked("ssssvv--","ssvsvv--");assert one["phase_preference"]=="preference_unproved"
    mixed=checked("ssssvv--","svvvsv--")
    assert mixed["pairs"]["primary_only"]==3 and mixed["pairs"]["control_only"]==1 and mixed["phase_preference"]=="prefer_primary_phase"
    assert mixed["readiness"]=="unqualified"
    tie=checked("ssssssss","ssssssss");assert tie["phase_preference"]=="preference_unproved" and tie["readiness"]=="public_dry_run_readiness_pass"
    control=checked("svvvvvvv","vsssssss")
    assert control["pairs"]["control_only"]==7 and control["phase_preference"]=="preference_unproved"
    stages=checked("svm-----","vms-----")
    assert stages["pairs"]["missing_control"]==1 and stages["pairs"]["missing_primary"]==1 and stages["pairs"]["missing_both"]==5
    assert stages["stages"]["phase3_flexible"]["completed"]=={"selection":3,"witness":3,"entry":2,"exit":1}
    # The date/hour requirements are also exercised in isolation; given the
    # registered eight unique slots six actual successes already imply both minima.
    assert readiness(6,8,{"d1","d2"},Counter({7:3,18:3}))=="unqualified"
    assert readiness(6,8,{"d1","d2","d3"},Counter({7:5,18:1}))=="unqualified"
    for mask in product((False,True),repeat=8):
        yes=[i+1 for i,z in enumerate(mask) if z]
        nd={sched[i,"phase3"]["date"] for i in yes}
        by=Counter(sched[i,"phase3"]["hour"] for i in yes)
        assert (readiness(len(yes),8,nd,by)=="public_dry_run_readiness_pass")==(len(yes)>=6)
    valid=build("s-------","v-------",selected=[1]);malformed=[]
    for mutation in ("entry","hash","status","dupe","early_success"):
        bad=copy.deepcopy(valid);m=bad[0]["arms"]["phase3"]
        if mutation=="entry":m["entry"]+=1
        elif mutation=="hash":bad[0]["schedule_sha256"]="incorrect"
        elif mutation=="status":m["flexible"]["measured"]=False
        elif mutation=="dupe":bad.append(bad[0])
        else:m["flexible"]["stage"]="entry"
        malformed.append(bad)
    fixed_diff=copy.deepcopy(valid)
    fixed_diff[0]["arms"]["phase3"]["fixed"]=dict(status="veto",stage="selection",reason="margin",measured=True,success=False)
    fixed_score=assess(fixed_diff)
    assert fixed_score["stages"]["phase3_fixed"]["success"]==0 and fixed_score["primary_success"]==1
    for bad in malformed:
        try:assess(bad)
        except ValueError:continue
        raise AssertionError("malformed observation accepted")
    print("Schedule, all 256 primary masks, phase thresholds, missing-session and stage fixtures passed.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("reports",nargs="*",type=Path);cli.add_argument("--self-test",action="store_true")
    args=cli.parse_args()
    if args.self_test:fixtures()
    else:
        streams=[]
        for name in args.reports:
            raw=name.read_bytes();streams.append(json.loads(gzip.decompress(raw) if name.suffix==".gz" else raw))
        print(json.dumps(assess(streams),indent=2))
