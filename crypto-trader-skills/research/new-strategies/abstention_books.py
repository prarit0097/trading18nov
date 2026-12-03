"""Capture unconditional three-contract quote controls alongside the fixed residual schedule."""
import argparse
import gzip
import json
import math
import sqlite3
import time
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
from pathlib import Path

from basket_replay import CASH, PRODUCTS, reserve
from depth_replenishment import COST, SYMBOLS, UNITS
from pilot_lifecycle import exclusive
from residual_forward import RUN, filehash, gather, price

ROOT = Path(__file__).resolve().parent
FOLDER = RUN.parent / "abstention-books"
SPEC = ROOT / "abstention_registration.json"
GRID = ROOT / "repricing_forward_registration.json"
ORDERS = [dict(symbol=s, quantity=str(UNITS[s]), leverage=5) for s in SYMBOLS]
SRCS = [GRID, ROOT/"abstention_protocol.md", Path(__file__), ROOT/"residual_forward.py",
        ROOT/"depth_replenishment.py", ROOT/"basket_replay.py", PRODUCTS]


def registration():
    grid = json.loads(GRID.read_bytes())["clocks"]
    return dict(clocks=grid, files={p.name:filehash(p) for p in SRCS})


def enroll():
    spec = registration()
    if not SPEC.exists():
        now=time.time()
        if now>=min(spec["clocks"]):
            raise ValueError("First clock elapsed before registration")
        with SPEC.open("x",encoding="utf8",newline="\n") as f:
            json.dump(dict(registered=now,spec=spec),f,indent=2)
    raw=json.loads(SPEC.read_bytes())
    if spec!=raw["spec"] or raw["registered"]>=min(spec["clocks"]):
        raise ValueError("Study registration does not match")
    return spec["clocks"]


def usable(row, symbol, due, at):
    return (row["symbol"]==symbol and due<=row["requested"]<=row["received"]<=at<=due+3
            and row["updated_at"]<=row["received"] and 0<=at-row["updated_at"]<=3
            and all(math.isfinite(row[k]) for k in ("bid","ask","bid_size","ask_size"))
            and 0<row["bid"]<row["ask"] and min(row["bid_size"],row["ask_size"])>=3)


def capture(due):
    packets,errors=gather({s:(price,("book",s)) for s in SYMBOLS})
    at=time.time()
    return dict(due=due,at=at,packets=packets,errors={s:e.split(":",1)[0] for s,e in errors.items()},
                valid=[s for s,r in packets.items() if usable(r,s,due,at)])


def run():
    clocks=enroll()
    FOLDER.mkdir(parents=True,exist_ok=True)
    with exclusive(FOLDER/"collector"):
        for t in clocks:
            for phase,offset in (("entry",30),("exit",630)):
                due=t+offset
                dest=FOLDER/f"{t}-{phase}.json"
                if dest.exists():
                    continue
                while time.time()<due:
                    time.sleep(min(10,max(0,due-time.time())))
                result=capture(due) if time.time()<=due+3 else dict(due=due,status="missed",valid=[])
                tmp=dest.with_suffix(".tmp")
                tmp.write_text(json.dumps(result,separators=(",",":"),allow_nan=False),encoding="utf8")
                tmp.replace(dest)


def score(entry,exit_,products):
    if sorted(entry["valid"])!=sorted(SYMBOLS) or sorted(exit_["valid"])!=sorted(SYMBOLS):
        return None
    outcomes={}
    for signs in product((1,-1),repeat=4):
        sides=dict(zip(SYMBOLS,signs))
        opening={s:D(str(entry["packets"][s]["ask" if sides[s]>0 else "bid"])) for s in SYMBOLS}
        if reserve(ORDERS,opening,sides,products,CASH,D(0)) is None:
            continue
        gross=cost=D(0)
        for s,d in sides.items():
            closing=D(str(exit_["packets"][s]["bid" if d>0 else "ask"]))
            gross+=d*UNITS[s]*(closing-opening[s])
            cost+=COST*UNITS[s]*(closing+opening[s])
        outcomes["".join("L" if x>0 else "S" for x in signs)]=[str(gross-cost),str(gross-D("1.5")*cost)]
    return outcomes


def readout(inputs):
    products=json.loads(PRODUCTS.read_bytes())["products"]
    rows=[]
    for event in inputs:
        for packet in (event.get("entry"),event.get("exit")):
            if packet and "at" in packet:
                expected=[s for s,r in packet["packets"].items() if usable(r,s,packet["due"],packet["at"])]
                assert sorted(expected)==sorted(packet["valid"])
        outcomes=score(event["entry"],event["exit"],products) if "entry" in event and "exit" in event else None
        rows.append(dict(t=event["t"],decision=event["decision"],entry_legs=len(event["entry"]["valid"]) if "entry" in event else None,
                         exit_legs=len(event["exit"]["valid"]) if "exit" in event else None,net_by_direction=outcomes))
    return dict(rows=rows,orders=0,account_net=None)


def publish(verify):
    archive=ROOT/"abstention_inputs.json.gz"
    result=ROOT/"abstention_results.json"
    clocks=enroll()
    if not verify:
        with closing(sqlite3.connect((RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            labels={t:json.loads(raw)["status"] for t,raw in db.execute("SELECT slot,payload FROM receipt WHERE phase='decision'")}
        inputs=[]
        for t in clocks:
            row=dict(t=t,decision=labels.get(t))
            for phase in ("entry","exit"):
                path=FOLDER/f"{t}-{phase}.json"
                if path.exists():
                    row[phase]=json.loads(path.read_bytes())
            if len(row)>2: inputs.append(row)
        archive.write_bytes(gzip.compress(json.dumps(inputs,separators=(",",":")).encode(),mtime=0))
    buf=archive.read_bytes()
    out=dict(**readout(json.loads(gzip.decompress(buf))),registered=len(clocks),input_sha256=sha256(buf).hexdigest())
    if not verify:
        result.write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    assert json.loads(result.read_bytes())==out
    print(out)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("action",choices=("enroll","run","publish","verify"))
    action=p.parse_args().action
    if action=="enroll": print("Enrolled",len(enroll()),"public controls")
    elif action=="run": run()
    else: publish(action=="verify")
