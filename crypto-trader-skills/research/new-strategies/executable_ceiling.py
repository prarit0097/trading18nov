"""Public four-coin L1 audit on fixed UTC clocks. No credentials or exchange calls.

At entry and precisely 600 seconds later, use only displayed size already
received, with exchange, publication (where present), and receipt clocks no
older than three seconds. Enumerate all sign patterns on the same endpoints.
The best ex-post pattern is an opportunity ceiling, never a predictive rule.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sqlite3

from basket_replay import CASH, FEE, PRODUCTS, SYMBOLS, reserve
from passive_print_audit import Archive

US=1_000_000
AGE=3*US
HOLD=600*US
TESTNET="https://cdn-ind.testnet.deltaex.org/v2"
MASKS=["".join(m) for m in product("LS",repeat=4)]


def utc(t):
    return datetime.fromtimestamp(t/US,timezone.utc).isoformat()


def micros(t):
    return int(D(str(t))*US)


class Tape:
    def __init__(self):
        self.books=defaultdict(dict)
        self.clocks={}
        self.receipts=Counter()
        self.sources={}
        self.signals={}

    def add(self,s,r,e,p,bid,ask,bs,az,source,end=None):
        if s not in SYMBOLS:
            return
        z=(e,p,D(str(bid)),D(str(ask)),D(str(bs)),D(str(az)))
        self.receipts[source]+=1
        existing=self.books[s].get(r)
        if existing and existing[:6]!=z:
            # Competing events with identical local timestamps have no public
            # sub-millisecond receipt ordering across collectors.
            self.books[s][r]=(0,0,D(0),D(0),D(0),D(0),r)
        else:
            self.books[s][r]=(*z,min(e+AGE,p+AGE,r+AGE,end if end is not None else r+AGE))

    def seal(self):
        self.clocks={s:sorted(self.books[s]) for s in SYMBOLS}

    def at(self,t):
        basket={}
        for s in SYMBOLS:
            seq=self.clocks[s]
            i=bisect_right(seq,t)-1
            if i<0: return None
            r=seq[i]
            e,p,b,a,bs,az,until=self.books[s][r]
            if not (e<=p<=r<=t<=until and b>0 and a>=b and min(bs,az)>=3):
                return None
            basket[s]=(b,a)
        return basket

    def evidence(self,t):
        if self.at(t) is None:
            raise ValueError("Missing full quote evidence")
        out={}
        for s in SYMBOLS:
            r=self.clocks[s][bisect_right(self.clocks[s],t)-1]
            e,p,b,a,bs,az,_=self.books[s][r]
            out[s]=dict(exchange_us=e,publication_or_exchange_us=p,receipt_us=r,
                        bid=str(b),ask=str(a),bid_contracts=str(bs),ask_contracts=str(az))
        return out

    def legacy(self,s,row,label):
        book=row.get("book") or {}
        if row.get("status")!="valid" or not book or book.get("symbol")!=s:
            return
        bs,az=book["buy"][0],book["sell"][0]
        e=book["last_updated_at"]
        self.add(s,micros(row["book_observed_at"]),e,e,bs["price"],az["price"],bs["size"],az["size"],label)

    def rest(self,books,label):
        for s,v in books.items():
            if not v or v.get("exchange_at") is None or v.get("received_at") is None: continue
            e,r=micros(v["exchange_at"]),micros(v["received_at"])
            self.add(s,r,e,e,v["bid"],v["ask"],v["bid_contracts"],v["ask_contracts"],label)


def load(public,legacy):
    tape=Tape()
    for status in sorted((public/"microtape").glob("run-*/status.json")):
        h=json.loads(status.read_bytes())
        if h["source"]!="wss://socket-ind-pub.testnet.deltaex.org":raise ValueError("Unexpected WebSocket venue")
        ar=Archive(status.parent)
        tape.sources[status.parent.name]=ar.chunks
        for s in SYMBOLS:
            sessions=ar.sessions["ob_l1",s]
            for r,e,p,_,b,bs,a,az in ar.books[s]:
                until=next((end for start,end in sessions if start<=r<=end),r-1)
                tape.add(s,r,e,p,b,a,bs,az,"websocket",until)
    for f in sorted(public.rglob("*forward*.sqlite")):
        with closing(sqlite3.connect(f.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("BEGIN")
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not ("metadata" in tables and "observations" in tables):continue
            meta=json.loads(db.execute("SELECT identity FROM metadata").fetchone()[0])
            if meta.get("venue",meta.get("endpoint"))!=TESTNET:continue
            for t in sorted(tables&{"observations","placements"}):
                name=f.relative_to(public).as_posix()+"/"+t
                dig=sha256()
                for _,raw in db.execute("SELECT slot,payload FROM "+t+" ORDER BY slot"):
                    dig.update(raw.encode());row=json.loads(raw)
                    tape.rest(row.get("books",{}),name)
                    decisions=row.get("signals") or {}
                    if isinstance(decisions,dict):
                        when=row.get("observed_at")
                        if when:
                            for rule,dirs in decisions.items():
                                if isinstance(dirs,dict) and set(dirs)==set(SYMBOLS) and all(dirs[s] in (-1,1) for s in SYMBOLS):
                                    tape.signals[rule,micros(when)]="".join("L" if dirs[s]==1 else "S" for s in SYMBOLS)
                tape.sources[name]=dig.hexdigest()
    dbfile=legacy/"four-ready-quotes.sqlite3"
    if dbfile.is_file():
        with closing(sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("BEGIN")
            meta=json.loads(db.execute("SELECT identity FROM metadata").fetchone()[0])
            if meta["environment"]!="india_testnet":raise ValueError("Unexpected legacy venue")
            for t,col in [("observations","slot"),("deadline_books","entry_slot")]:
                name=dbfile.name+"/"+t
                dig=sha256()
                for _,raw in db.execute("SELECT "+col+",payload FROM "+t+" ORDER BY "+col):
                    dig.update(raw.encode());row=json.loads(raw)
                    for s,r in row["coins"].items(): tape.legacy(s,r,name)
                tape.sources[name]=dig.hexdigest()
    files=sorted(legacy.glob("shadow-books-demo-*.json"))+sorted(legacy.glob("review*-deadline-books.json"))
    dig=sha256()
    for f in files:
        raw=f.read_bytes();dig.update(f.name.encode()+b"\0"+sha256(raw).digest());data=json.loads(raw)
        if data["environment"]!="india_testnet":raise ValueError("Unexpected archived venue")
        for r in data["comparisons"]:tape.legacy(r["symbol"],r["capture"],"archived_depth")
    tape.sources["archived_depth"]=dict(files=len(files),sha256=dig.hexdigest())
    tape.seal()
    return tape


def score(entry,exit_,products):
    legs={}
    for s in SYMBOLS:
        b,a=entry[s];x,y=exit_[s]
        qty=3*D(products[s]["contract_value"])
        for k,px,tail,direction in [("L",a,x,1),("S",b,y,-1)]:
            gross=qty*direction*(tail-px)
            fee=qty*(px+tail)*FEE
            midgross=qty*direction*((x+y)-(b+a))/2
            legs[s,k]=(gross-fee,fee,midgross-gross,px)
    metrics={}
    orders=[dict(symbol=s,quantity=str(3*D(products[s]["contract_value"])),leverage=5) for s in SYMBOLS]
    for mask in MASKS:
        z=[legs[s,k] for s,k in zip(SYMBOLS,mask)]
        dirs={s:(1 if k=="L" else -1) for s,k in zip(SYMBOLS,mask)}
        prices={s:v[3] for s,v in zip(SYMBOLS,z)}
        affordable=reserve(orders,prices,dirs,products,CASH,D(0)) is not None
        net,fee,spread=(sum(v[i] for v in z) for i in range(3))
        metrics[mask]=(net,fee,spread,affordable)
    return metrics


def grid(tape,step):
    # Include only clocks close enough to an actual receipt to be a possible
    # four-symbol decision; this also skips large calendar gaps without imputation.
    return sorted({t for r in tape.clocks[SYMBOLS[0]] for t in range(((r+step-1)//step)*step,r+AGE+1,step)})


def summarize(tape,times,products,details=False):
    counts=Counter(dict.fromkeys(("entry_four_books","ten_minute_pairs","exclude_funding_hour_crossing",
        "funding_clear_pairs","any_direction_passes_margin_and_risk","all_directions_nonpositive"),0))
    stats={m:Counter() for m in MASKS+["oracle"]}
    paired=Counter(); dates=Counter()
    eligible=[]
    rows=[]
    for t in times:
        left=tape.at(t)
        if left is None: continue
        counts["entry_four_books"]+=1
        right=tape.at(t+HOLD)
        if right is None:continue
        counts["ten_minute_pairs"]+=1
        if t//(3600*US)!=(t+HOLD)//(3600*US) or t%(3600*US)==0:
            counts["exclude_funding_hour_crossing"]+=1
            continue
        counts["funding_clear_pairs"]+=1
        scored=score(left,right,products)
        best=max(MASKS,key=lambda m:scored[m][0])
        eligible.append(t);dates[utc(t)[:10]]+=1
        past=tape.at(t-HOLD)
        if past:
            changes=[sum(left[s])-sum(past[s]) for s in SYMBOLS]
            if all(changes):
                chosen="".join("L" if change>0 else "S" for change in changes)
                paired["same_clocks"]+=1
                for strategy,mask in (("trailing_10m_momentum",chosen),("always_long","LLLL"),("always_short","SSSS")):
                    paired[strategy+"_positive"]+=int(scored[mask][0]>0)
                    paired[strategy+"_sum_net_usd"]+=scored[mask][0]
        if any(v[3] for v in scored.values()): counts["any_direction_passes_margin_and_risk"]+=1
        if all(v[0]<=0 for v in scored.values()):counts["all_directions_nonpositive"]+=1
        for mask in stats:
            net,fee,spread,allowed=scored[best if mask=="oracle" else mask]
            st=stats[mask]
            st["positive_net"]+=int(net>0)
            st["positive_before_fee"]+=int(net+fee>0)
            st["positive_before_spread_and_fee"]+=int(net+fee+spread>0)
            st["sum_net_usd"]+=net;st["sum_fees_usd"]+=fee;st["sum_spread_cost_usd"]+=spread
            st["margin_and_risk_pass"]+=int(allowed)
            st["positive_net_and_pass"]+=int(allowed and net>0)
        if details:
            rows.append(dict(entry_utc=utc(t),end_utc=utc(t+HOLD),best_ex_post_pattern=best,
                             best_net_usd=float(scored[best][0]),all_long_net_usd=float(scored["LLLL"][0]),
                             all_short_net_usd=float(scored["SSSS"][0]),entry_books=tape.evidence(t),
                             exit_books=tape.evidence(t+HOLD)))
    disjoint=[]
    for t in eligible:
        if not disjoint or t>=disjoint[-1]+HOLD:
            disjoint.append(t)
    return dict(counts=dict(counts),patterns={k:{n:float(v) if isinstance(v,D) else v for n,v in st.items()}
                for k,st in stats.items()} if counts["funding_clear_pairs"] else {},slots=rows,
                dates=dict(dates),max_disjoint_intervals=len(disjoint),
                matched_momentum={k:float(v) if isinstance(v,D) else v for k,v in paired.items()}
                if paired else {"same_clocks":0})


def audit(public,legacy):
    tape=load(public,legacy);terms=json.loads(PRODUCTS.read_bytes())
    if terms["environment"]!="india_testnet" or any(D(terms["products"][s]["taker_commission_rate"])*D("1.18")!=FEE for s in SYMBOLS):
        raise ValueError("Archived fee or venue mismatch")
    products=terms["products"]
    results={}
    for label,step in [("utc_5m",300),("nonoverlap_utc_10m",600),("overlapping_utc_1s",1)]:
        results[label]=summarize(tape,grid(tape,step*US),products,label=="utc_5m")
    clocks={t for _,t in tape.signals}
    return dict(source="public Delta India testnet displayed L1",symbols=SYMBOLS,contracts=3,
                fee_per_side=str(FEE),capital=str(CASH),margin_share="0.8",leverage=5,
                horizon_seconds=600,maximum_quote_age_seconds=3,receipt_counts=dict(tape.receipts),
                sources=tape.sources,products_sha256=sha256(PRODUCTS.read_bytes()).hexdigest(),results=results,
                named_four_direction_signal_clocks=len(clocks),named_clocks_with_both_endpoints=sum(
                    bool(tape.at(t) and tape.at(t+HOLD)) for t in clocks),
                caveat="Displayed fees-plus-spread endpoint benchmark, zero additional impact or latency; no account executions, stops, queue, funding or repeated-bet inference. One-second neighbors overlap.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--public",type=Path,default=Path("F:/Trade-research-scratch/triad-forward"))
    p.add_argument("--legacy",type=Path,default=PRODUCTS.parent)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    doc=json.dumps(audit(a.public,a.legacy),indent=2,sort_keys=True,allow_nan=False)+"\n"
    if a.out:a.out.write_text(doc,encoding="utf-8")
    else:print(doc,end="")
