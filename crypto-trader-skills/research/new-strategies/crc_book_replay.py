"""Reconstruct checksummed public Delta order books and compare their time-bounded top of book."""
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from decimal import Decimal as D
from fractions import Fraction as Q
from hashlib import sha256
from itertools import product
import argparse,gzip,json,zlib

from aligned_pair_checks import provider_bounds
from crc_book_clock import F,START,END
from lead_roster_socket import F as SHARED
from roster_books import FIVE,ROOT,read
from seasonal_room import save


class Book:
    def __init__(self):
        self.sequence=None
        self.sides=[{},{}]
        self.last_stamp=0

    def update(self,m):
        if m["action"]=="snapshot":
            self.sides=[{},{}];self.last_stamp=0
        elif m["action"]!="update" or self.sequence is None or m["seq"]!=self.sequence+1:
            self.sequence=None
            return "no_contiguous_snapshot",None
        try:
            assert isinstance(m["seq"],int) and 0<m["ts"] and m["ts"]>=self.last_stamp
            levels=[];strings=[];original=m["action"]=="snapshot"
            for side,key in zip(self.sides,("a","b")):
                update=set()
                for raw,qty in m[key]:
                    price,size=D(raw),D(qty)
                    assert price>0 and size>=0 and price not in update
                    update.add(price)
                    if size==0:
                        assert not original
                        side.pop(price,None)
                    else:side[price]=(raw,qty)
                keys=sorted(side,reverse=key=="b")[:10]
                assert keys
                levels.append((keys[0],D(side[keys[0]][1])))
                strings.append(",".join(":".join(side[k]) for k in keys))
            assert levels[1][0]<levels[0][0]
            if zlib.crc32("|".join(strings).encode())!=int(m["cs"])%(1<<32):
                self.sequence=None
                return "checksum_mismatch",None
        except (KeyError,ValueError,ArithmeticError,AssertionError,TypeError):
            self.sequence=None
            return "invalid_book",None
        self.sequence=m["seq"];self.last_stamp=m["ts"]
        return "verified",(levels[1][0],levels[0][0],levels[1][1],levels[0][1])


def history(raw):
    tape={s:{"l1":[],"full":[]} for s in FIVE};states={s:Book() for s in FIVE}
    prev_time=0;ack=None;end=None;counts=Counter()
    for n,line in enumerate(raw.splitlines(),1):
        r=json.loads(line);when=r["received_ms"]
        assert r["n"]==n and when>=prev_time
        prev_time=when
        if r.get("event")=="end":end=when;continue
        m=r.get("message",{});kind=m.get("type")
        if kind=="subscriptions":
            if all(any(c["name"]==ch and set(c["symbols"])==set(FIVE) for c in m["channels"]) for ch in ("ob_l1","ob_updates")):ack=when
            continue
        if kind=="error":end=when;break
        s=m.get("sy")
        if kind not in ("ob_l1","ob_updates") or s not in states:continue
        if kind=="ob_updates":
            state,top=states[s].update(m);counts[s,state]+=1
            stamp=m.get("ts",0)
            tape[s]["full"].append((when,stamp,stamp,top,n))
        else:
            entry=(when,m["ts"],m["lts"],tuple(D(m[k]) for k in ("bp","ap","bs","as")),n)
            if tape[s]["l1"] and any(entry[k]<tape[s]["l1"][-1][k] for k in (1,2)):
                entry=(*entry[:3],None,n)
            tape[s]["l1"].append(entry)
    return tape,ack,end,counts


def possible(rows,times,t,offset):
    # Millisecond receipt clocks were floored. Include the last certainly prior
    # packet and every later packet that could have arrived by the UTC cutoff.
    lo,hi=offset;left=bisect_left(times,1000*t-hi-1)-1
    right=bisect_right(times,1000*t-lo)
    return rows[left:right] if left>=0 else []


def evaluate(raw,meta,ref,timer):
    tape,ack,ended,counts=history(raw)
    at={s:{k:[r[0] for r in rows] for k,rows in by.items()} for s,by in tape.items()}
    events=[];one=Counter();both=Counter()
    for t in range(START,END):
        bounds=provider_bounds(timer,ref,t,True)
        market=ack is not None and ack+1+bounds[1]<1000*t and (not ended or ended+bounds[0]>t*1000)
        row={}
        for s in FIVE:
            q,l2=[possible(tape[s][k],at[s][k],t,bounds) if market else [] for k in ("l1","full")]
            tick=D(meta[s]["tick_size"])
            def good(r):
                arrival,ts,lts,book,_=r
                return bool(book and 0<=t*1_000_000-ts<=3_000_000 and
                    lts<=ts and Q(ts,1000)<=arrival+bounds[0] and
                    0<book[0]<book[1] and book[0]%tick==book[1]%tick==0 and min(book[2:])>=3)
            published=bool(q) and all(good(r) for r in q)
            changed=published and all(0<=t*1_000_000-r[2]<=3_000_000 for r in q)
            depth=bool(l2) and all(good(r) for r in l2)
            corroborated=published and depth and all(a[3]==b[3] for a,b in product(q,l2))
            row[s]=dict(l1=published,change=changed,depth=depth,both=corroborated,
                        fresh_by_publication_only=corroborated and not changed,
                        l1_seq=[a[4] for a in q],full_seq=[b[4] for b in l2])
            for k,v in row[s].items():
                if type(v)==bool and v:one[s,k]+=1
        names=("l1","change","depth","both","fresh_by_publication_only")
        for k in names:
            if sum(r[k] for r in row.values())>=4:both[k]+=1
        if sum(v["both"] for v in row.values())>=4 and sum(v["change"] for v in row.values())<4:
            both["new_four_vs_change_only"]+=1
        events.append(dict(t=t,coins=row,offset_ms=list(map(float,bounds))))
    return dict(clocks=len(events),native_counts={s:{k:counts[s,k] for x,k in counts if x==s} for s in FIVE},
                per_coin={s:{k:one[s,k] for k in names} for s in FIVE},four_or_more=dict(both),events=events,orders=0)


def run():
    terminal=read(F/"terminal.json");reg=read(F/"registered.json");timer=read(F/"probe.json")
    raw=(F/"original.jsonl").read_bytes()
    assert terminal["seq"]==len(raw.splitlines()) and terminal["bytes"]==len(raw)
    assert reg["start"]==START and reg["end_exclusive"]==END and reg["reference"][0]/1e9<START-15
    meta=read(SHARED/"products.json")["products"]
    result=evaluate(raw,meta,reg["reference"],timer)
    result.update(raw_sha256=sha256(raw).hexdigest(),terminal=terminal,registration=reg,clock_probe=timer,
                  tick_sizes={s:v["tick_size"] for s,v in meta.items()})
    save(ROOT/"crc_book_results.json.gz",result)
    gz=gzip.compress(raw,compresslevel=9,mtime=0)
    out=ROOT/"crc_book_original.jsonl.gz"
    if out.exists():assert gzip.decompress(out.read_bytes())==raw
    else:out.write_bytes(gz)
    print(terminal["reason"],result["native_counts"],result["four_or_more"],len(gz))


def verify():
    import hashlib
    result=json.loads(gzip.decompress((ROOT/"crc_book_results.json.gz").read_bytes()))
    raw=gzip.decompress((ROOT/"crc_book_original.jsonl.gz").read_bytes())
    assert hashlib.sha256(raw).hexdigest()==result["raw_sha256"]
    assert result["terminal"]["bytes"]==len(raw) and result["terminal"]["seq"]==len(raw.splitlines())
    assert result["registration"]["spec"]==sha256((ROOT/"crc_book_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    calc=evaluate(raw,{s:dict(tick_size=v) for s,v in result["tick_sizes"].items()},result["registration"]["reference"],result["clock_probe"])
    for k,v in calc.items():assert result[k]==v,k
    print(calc["clocks"],"seconds reproduced from the portable feed")


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--verify",action="store_true")
    if cli.parse_args().verify:verify()
    else:run()
