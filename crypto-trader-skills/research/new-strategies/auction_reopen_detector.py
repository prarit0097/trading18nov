"""One-shot public December 5 collection-state detector. Importing never connects."""
import argparse
import hashlib
import json
import math
import os
import queue
import re
import threading
import time
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from aligned_books_checks import intersection, ntp_interval
from aligned_pair_capture import probe, stamp

DIRECTORY = Path("F:/Trade-research-scratch/auction-reopen-dec05/detector")
PROTOCOL = Path(__file__).with_name("auction_reopen_protocol.md")
PIN = "37e327c178e6508a36966c5b47ab1f1b67e1930f7e9e4645ad49717379bb5307"
EVENT = "1561zfr44xdp"
FIRST, END, SECOND = 1796482800, 1796497200, 10**9
PRODUCTS = ("BTC-USD", "ETH-USD")
URLS = {s: "https://api.exchange.coinbase.com/products/" + s + "/book?level=1" for s in PRODUCTS}
NOTICE = "https://status.exchange.coinbase.com/api/v2/scheduled-maintenances.json"
NOTICE_POST = "89b3fa89340ae308e350f089ad2ef78c270af31f7f7978140f2f1a1cba3c9505"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def seal(path, value):
    """The exclusive hard link exposes the complete durable contents without overwrite."""
    data = value if isinstance(value,bytes) else json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if path.exists():
        raise FileExistsError(str(path))
    pending = path.with_name(path.name + ".part")
    with pending.open("xb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    try:
        os.link(pending,path)
    finally:
        pending.unlink()
    return sha(data)


def stopped(directory):
    return any((folder/"STOP").exists() for folder in (directory,directory.parent))


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url,sent=None):
    """Keep original HTTP status and body, including errors. Reject redirects."""
    require(url in (*URLS.values(),NOTICE),"unregistered endpoint")
    sent=stamp() if sent is None else sent
    try:
        req=Request(url,headers={"User-Agent":"public-auction-pilot/1","Accept":"application/json"})
        try:
            response=build_opener(DirectOnly()).open(req,timeout=4)
        except HTTPError as err:
            response=err
        with response:
            body=response.read(1_048_577)
            received=stamp()
            return dict(sent=sent,received=received,http=response.status,oversize=len(body)>1_048_576),body
    except (OSError,ValueError) as err:
        return dict(sent=sent,received=stamp(),http=None,error=type(err).__name__),b""


def check_notice(body):
    items=json.loads(body)["scheduled_maintenances"]
    event,=[v for v in items if v["id"]==EVENT]
    require(event["status"] in ("scheduled","in_progress","verifying"),"notice not active")
    times=[int(datetime.fromisoformat(event[k]).timestamp()) for k in ("scheduled_for","scheduled_until")]
    require(times==[FIRST,END],"notice window changed")
    original,=[u for u in event["incident_updates"] if u["id"]=="4bxv10f0vqdq"]
    require(sha(original["body"].encode())==NOTICE_POST,"original announcement changed")
    for update in event["incident_updates"]:
        if update["id"]==original["id"]:
            continue
        text=re.sub(r"cancel[- ]only","order-management",update["body"].lower())
        require(not re.search(r"reschedul|postpon|behind schedule|longer than (expected|planned)|maintenance.{0,40}cancel(?:l?ed|lation)|auction.{0,30}(skipped|cancelled|canceled)|without an auction",text),
                "notice reported altered timing or cancellation")


def notice_receipt(directory,name):
    rec,body=fetch(NOTICE)
    rec.update(url=NOTICE,body_sha256=seal(directory/(name+".body"),body))
    seal(directory/(name+".json"),rec)
    check_saved_notice(directory,name)


def check_saved_notice(directory,name):
    r=load(directory/(name+".json"));b=(directory/(name+".body")).read_bytes()
    require(r["url"]==NOTICE and r["http"]==200 and not r.get("oversize") and sha(b)==r["body_sha256"],"unverified status notice")
    require(r["sent"][1]<=r["received"][1],"invalid notice chronology")
    check_notice(b)


def clock_bounds(pair,anchor,local):
    """Conservative UTC nanoseconds at this receipt, from only a completed prior probe."""
    start,end=pair["begin"],pair["finish"]
    require(end[1]<local[1] and start[1]<=end[1] and start[0]<=end[0],"future or inverted probe")
    require({x["server"] for x in pair["samples"]}=={"time.google.com","time.windows.com"} and len(pair["samples"])==2,"two clocks required")
    for point in (start,end,local):
        require(abs((point[0]-anchor[0])-(point[1]-anchor[1]))<=10_000_000,"wall clock discontinuity")
    for sample in pair["samples"]:
        require(start[0]/SECOND-.000001<=sample["sent"]<=sample["received"]<=end[0]/SECOND+.000001,"sample outside probe")
    lo,hi=intersection([ntp_interval(x) for x in pair["samples"]])
    elapsed=max(abs(local[1]-point[1]) for point in (start,end))
    padding=1_000_000+Fraction(elapsed,1999)
    return [math.floor(local[0]+lo*1_000_000-padding),math.ceil(local[0]+hi*1_000_000+padding)]


def classify(directory,grid,receipts,pair,anchor):
    require(set(receipts)==set(PRODUCTS),"missing scheduled inquiry")
    positive=[]
    for symbol in PRODUCTS:
        r=receipts[symbol]
        require(r["url"]==URLS[symbol],"wrong product URL")
        require(r.get("body_sha256") is not None and r.get("received") is not None,"local connection gap")
        body=(directory/f"grid-{grid}-{symbol}.body").read_bytes()
        require(sha(body)==r["body_sha256"],"body hash mismatch")
        require(r.get("http") is not None and not r.get("oversize"),"local connection gap")
        sent=clock_bounds(pair,anchor,r["sent"]); received=clock_bounds(pair,anchor,r["received"])
        require(r["sent"][1]<=r["received"][1] and sent[0]>=grid*SECOND and sent[1]<(grid+5)*SECOND,
                "unscheduled inquiry")
        # A certainly late receipt can never have been the first eligible response.
        if received[0]>(grid+5)*SECOND:
            continue
        if not 200<=r["http"]<300:
            # A documented HTTP unavailability is preserved, never a claim that no auction existed.
            require(r["http"] in (502,503,504),"unexpected HTTP rejection")
            continue
        value=json.loads(body)
        require(isinstance(value,dict) and type(value.get("auction_mode")) is bool,"unexpected public book shape")
        if not value["auction_mode"]:
            continue
        state=value["auction"]["auction_state"]
        require(state in ("collection","opening","complete"),"unrecognized auction state")
        if state=="collection":
            require(received[1]<=(grid+5)*SECOND,"ambiguous five-second cutoff")
            positive.append((received,symbol,r["received"][1]))
    if not positive:
        return None
    positive.sort()
    if len(positive)>1:
        require(positive[0][0][1]<positive[1][0][0],"ambiguous first-receipt ordering")
    bounds,symbol,mono=positive[0]
    t=bounds[1]//SECOND+1
    return dict(version=1,event_id=EVENT,protocol_sha256=PIN,grid_utc_s=grid,symbol=symbol,
                receipt_utc_ns=bounds,observed_monotonic_ns=mono,T=t,D=t+118,E=t+120,X=t+720)


def registration(directory):
    require(sha(PROTOCOL.read_bytes().replace(b"\r\n",b"\n"))==PIN,"protocol changed")
    r=load(directory/"registration.json")
    require(r["protocol_sha256"]==PIN and r["event_id"]==EVENT and r["start"][0]<(FIRST-8)*SECOND,
            "late or invalid enrollment")
    return r["start"]


def verify_handoff(directory=DIRECTORY):
    directory=Path(directory)
    require(not stopped(directory),"owner stop")
    expected=load(directory/"handoff.json")
    anchor=registration(directory)
    for phase in ("notice-start","notice-latch"):
        check_saved_notice(directory,phase)
    g=expected["grid_utc_s"]
    require(type(g) is int and g in range(FIRST,END,30),"off-grid handoff")
    for grid in range(FIRST,g+1,30):
        minute=grid-grid%60
        source=(directory/f"clock-{minute}.json").read_bytes()
        poll=(directory/f"grid-{grid}.json").read_bytes()
        pair=json.loads(source);record=json.loads(poll)
        require(record["grid"]==grid and record["clock_sha256"]==sha(source),"grid linkage")
        require((minute-10)*SECOND<=pair["begin"][0]<minute*SECOND,"wrong clock round")
        selected=classify(directory,grid,record["receipts"],pair,anchor)
        if grid<g:
            require(selected is None,"skipped earlier latch")
        else:
            require(selected is not None,"missing latch")
            selected.update(clock_sha256=sha(source),poll_sha256=sha(poll))
            require(selected==expected,"handoff differs from original source")
    require(not stopped(directory),"owner stop")
    if (directory/"terminal.json").exists():
        require(load(directory/"terminal.json")["status"]=="latched","detector terminal state was not a latch")
    return expected


def wait_host(directory,deadline):
    while time.time()<deadline:
        require(not stopped(directory),"owner stop")
        time.sleep(min(.1,max(0,deadline-time.time())))
    require(not stopped(directory),"owner stop")


def gather(directory,grid):
    q=queue.Queue()
    def worker(symbol):
        sent=stamp()
        q.put(("started",symbol,sent,None))
        q.put(("finished",symbol,*fetch(URLS[symbol],sent)))
    for symbol in PRODUCTS:
        threading.Thread(target=worker,args=(symbol,),daemon=True).start()
    records={};started={}
    limit=time.monotonic()+6
    while len(records)<2 and time.monotonic()<limit and not stopped(directory):
        try:
            kind,symbol,r,body=q.get(timeout=.1)
        except queue.Empty:
            continue
        if kind=="started":
            started[symbol]=r
            continue
        r.update(url=URLS[symbol],body_sha256=seal(directory/f"grid-{grid}-{symbol}.body",body))
        records[symbol]=r
    for symbol in PRODUCTS:
        if symbol not in records:
            records[symbol]=dict(url=URLS[symbol],sent=started.get(symbol),received=None,http=None,
                                 body_sha256=None,error="no_complete_receipt_before_stop_or_local_deadline")
    return records


def run(directory=DIRECTORY):
    directory=Path(directory)
    require(FIRST-300<=time.time()<FIRST-12,"outside one-shot pre-enrollment window")
    directory.mkdir(parents=True,exist_ok=True)
    require(not stopped(directory),"owner stop")
    anchor=stamp()
    seal(directory/"registration.json",dict(event_id=EVENT,protocol_sha256=PIN,start=anchor,pid=os.getpid()))
    status="no_observed_collection";last=None
    try:
        registration(directory);notice_receipt(directory,"notice-start")
        for grid in range(FIRST,END,30):
            minute=grid-grid%60
            if grid==minute:
                wait_host(directory,minute-8)
                require(time.time()<minute-7,"missed clock probe")
                pair=probe();clock_hash=seal(directory/f"clock-{minute}.json",pair)
            require(time.time()<grid,"missed scheduled poll")
            while True:
                require(not stopped(directory),"owner stop")
                earliest,_=clock_bounds(pair,anchor,stamp())
                if earliest>=grid*SECOND:
                    break
                time.sleep(min(.05,(grid*SECOND-earliest)/SECOND))
            receipts=gather(directory,grid)
            poll=seal(directory/f"grid-{grid}.json",dict(grid=grid,clock_sha256=clock_hash,receipts=receipts))
            last=grid
            require(not stopped(directory),"owner stop")
            witness=classify(directory,grid,receipts,pair,anchor)
            if witness is not None:
                notice_receipt(directory,"notice-latch")
                require(not stopped(directory),"owner stop")
                witness.update(clock_sha256=clock_hash,poll_sha256=poll)
                seal(directory/"handoff.json",witness);status="latched";break
    except (ValueError,KeyError,TypeError,OSError,AssertionError) as error:
        status="unknown: "+(str(error) or type(error).__name__)
    finally:
        seal(directory/"terminal.json",dict(status=status,last_grid=last,finished=stamp()))
    return status


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true",help="future supervised public use after live quota check")
    parser.add_argument("--verify",action="store_true",help="verify saved handoff offline")
    args=parser.parse_args()
    if args.run==args.verify:
        parser.error("choose exactly one of --verify or --run")
    print(run() if args.run else verify_handoff())
