"""Build causal public-book views and score historical or prospective captures.

A run's private metadata stays local. Reports contain public-input file hashes,
market coverage, strategy decisions and research results only.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from round2 import PAIRS


class BookIndex:
    def __init__(self):
        self.events = {"book": [], "mark": []}
        self.clocks = {}
        self.coverage = Counter()

    def add(self, kind, received, exchange_us, stream, fields):
        self.coverage["input_"+kind] += 1
        if received < exchange_us/1000 - 2000 or received-exchange_us/1000 > 3000:
            self.coverage["stale_on_receipt_"+kind] += 1
            return
        self.events[kind].append((received,exchange_us,stream,fields))

    def ready(self):
        for kind, rows in self.events.items():
            rows.sort(key=lambda r:r[0])
            self.clocks[kind]=[r[0] for r in rows]

    def latest(self, kind, t):
        now=t*1000
        i=bisect_right(self.clocks[kind],now)-1
        if i < 0:
            return None
        received,exchange_us,stream,fields=self.events[kind][i]
        if now-received > 3000 or not 0 <= now-exchange_us/1000 <= 3000:
            return None
        return dict(fields,stream=stream)

    def get_book(self,t):
        return self.latest("book",t)

    def get(self,t):
        book,mark=self.get_book(t),self.latest("mark",t)
        if not book or not mark or book["stream"]!=mark["stream"]:
            return None
        return {**book,**mark}


def clean_book(bid, ask, bid_size, ask_size):
    values=dict(zip(("bid","ask","bid_size","ask_size"),map(float,(bid,ask,bid_size,ask_size))))
    from math import isfinite
    if not all(isfinite(v) and v>0 for v in values.values()) or values["bid"]>values["ask"]:
        return None
    return values


def load_archive(root, source):
    indexes={s:BookIndex() for s in PAIRS}
    hashes={}
    # Prospective evaluation uses immutable finalized chunks. A partially written
    # last chunk cannot change a saved score in place.
    expected = {}
    if source == "prospective":
        status = json.loads((root / "status.json").read_bytes())
        expected = {row["file"]:row["sha256"] for row in status["chunks"]}
        if any(Path(name).name != name for name in expected):
            raise ValueError("Invalid chunk filename")
        files = [root / name for name in sorted(expected)]
    else:
        files = sorted(root.rglob("*.jsonl.gz"))
    for path in files:
        hashes[str(path.relative_to(root))]=hashlib.sha256(path.read_bytes()).hexdigest()
        if expected and hashes[path.name] != expected[path.name]:
            raise ValueError("Finalized chunk digest mismatch")
        with gzip.open(path,"rt",encoding="utf8") as inp:
            if source=="historical":
                header=json.loads(next(inp))
                if header["schema"]!=1:
                    raise ValueError("Unrecognized historical archive")
                for line in inp:
                    row=json.loads(line)
                    kind=row[0]
                    if kind not in ("book","mark"):
                        continue
                    symbol=header["symbols"][row[1]]
                    if symbol not in PAIRS:
                        continue
                    exchange = row[4] if kind=="book" else row[2]
                    if kind=="book":
                        bid,ask=row[5][0],row[6]
                        fields=clean_book(bid[0],ask[0],bid[1],ask[1])
                    else:
                        fields={"mark":float(row[4])}
                    if fields:
                        indexes[symbol].add(kind,row[3],exchange,header["stream_id"],fields)
            else:
                for line in inp:
                    row=json.loads(line)
                    kind,symbol=row["kind"],row.get("symbol")
                    if kind not in ("book","mark") or symbol not in PAIRS:
                        continue
                    fields=(clean_book(row["bid"],row["ask"],row["bid_contracts"],row["ask_contracts"])
                            if kind=="book" else {"mark":float(row["price"])})
                    if fields:
                        stream=f"{path.parent.name}/{row['connection']}"
                        indexes[symbol].add(kind,row["received_ms"],row["exchange_us"],stream,fields)
    for idx in indexes.values():
        idx.ready()
    return indexes,hashes


def evaluate(root,source):
    from book_replay import score
    import executable_book_rules
    index, hashes=load_archive(root,source)
    bounds=[clock for obj in index.values() for clock in obj.clocks["book"]]
    if not bounds:
        raise ValueError("No finalized public book events available")
    start=min(bounds)//1000
    end=max(bounds)//1000
    return dict(source=source,minimum_received_second=start,maximum_received_second=end,
                input_hashes=hashes,rule_sha256=hashlib.sha256(Path(executable_book_rules.__file__).read_bytes()).hexdigest(),
                input_counts={s:dict(i.coverage) for s,i in index.items()},results=score(index,start,end+1))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",choices=("historical","prospective"))
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=evaluate(a.directory,a.source)
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("input files",len(result["input_hashes"]),"range",result["minimum_received_second"],result["maximum_received_second"])
