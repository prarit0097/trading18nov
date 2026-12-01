from pathlib import Path
from hashlib import sha256, file_digest
from collections import defaultdict
from datetime import datetime,timezone
import csv,gzip,json,re

root=Path(__file__).resolve().parent
fence=chr(96)*3
utc0=1590969600000000
bar_size=900_000_000
maturities=("this_week","next_week","quarter")
endings=("200605","200612","200626")
assets=("BSV","BTC","ETH")
checkpoints=[utc0+bar_size*i+offset*1_000_000 for i in range(60,96) for offset in (3,30,90)]
archives={}
def transport(file,needle):
    name=root/file
    html=name.read_text(encoding="utf8")
    raw=re.search(r'(?s)<script[^>]*>\s*window\.__reactRouterContext\.streamController\.enqueue\((".*?")\)\s*;?\s*</script>',html)
    found,=[line for line in json.loads(json.loads(raw[1])) if isinstance(line,str) and needle in line]
    return found
def md_code(file):
    txt=(root/file).read_text(encoding="utf8")
    return txt.split(fence+" javascript\n")[1].split("\n"+fence)[0]
def canonical(value):
    return "\n".join(row.rstrip() for row in value.splitlines()).strip()
source=md_code("342.md")
public=transport("publisher.html","var strategy_version=\"1.62.EMA\";")
assert canonical(source)==canonical(public)
ta_source=transport("fmz-ta-page.html","var Std = {\n    _skip: function")
ta=ta_source.split(fence+" javascript\n")[1].split("\n"+fence)[0]
markdown=(root/"clock-sibling.md").read_text(encoding="utf8")
clock=re.search(r"processor\.get_ChinaTimeString\s*=\s*(function\s*\(\)\s*\{[\s\S]*?\n[ \t]*})",markdown)[1]

def checked_rows(filename,kind,symbol):
    file=root/filename
    with file.open("rb") as raw:
        digest=file_digest(raw,"sha256").hexdigest()
    meta={"sha256":digest,"bytes":file.stat().st_size,"rows":0,
          "url":f"https://datasets.tardis.dev/v1/okex-futures/{kind}/2020/06/01/{symbol}.csv.gz"}
    archives[filename]=meta
    with gzip.open(file,"rt",newline="") as raw:
        for row in csv.DictReader(raw):
            assert row["exchange"]=="okex-futures" and row["symbol"]==symbol
            venue,arrival=int(row["timestamp"]),int(row["local_timestamp"])
            assert meta.get("last_received",0)<=arrival
            meta["rows"]+=1
            meta.setdefault("first_received",arrival)
            meta["last_received"]=arrival
            yield (venue,arrival,row)
def bybar(symbol):
    bars={}
    rows=iter(checked_rows(f"{symbol}.csv.gz","trades",symbol))
    next_trade=next(rows,None)
    startup_late_discard=0
    result=[]
    for checkpoint in checkpoints:
        while next_trade is not None and next_trade[1]<=checkpoint:
            stamp,arrival,raw=next_trade
            price=float(raw["price"])
            qty=float(raw["amount"])
            bucket=(stamp//bar_size)*bar_size
            if not utc0<=bucket<=checkpoint:
                startup_late_discard+=1
            elif price<=0 or qty<=0:
                raise AssertionError((symbol,raw))
            elif bucket not in bars:
                bars[bucket]=[stamp,stamp,price,price,price,price,qty]
            else:
                entry=bars[bucket]
                if stamp < entry[0]:
                    entry[0],entry[2]=stamp,price
                if stamp>=entry[1]:
                    entry[1],entry[5]=stamp,price
                entry[3]=max(price,entry[3])
                entry[4]=min(price,entry[4])
                entry[6]+=qty
            next_trade=next(rows,None)
        if next_trade is None:
            break
        result.append([{"Time":stamp//1000,"Open":b[2],"High":b[3],"Low":b[4],"Close":b[5],"Volume":b[6]}
                       for stamp,b in sorted(bars.items())])
    for _ in rows:
        pass
    archives[f"{symbol}.csv.gz"]["non_window_prints_discarded"]=startup_late_discard
    return result
def asofquotes(symbol):
    rows=iter(checked_rows(f"{symbol}-quotes.csv.gz","quotes",symbol))
    q=None
    nxt=next(rows,None)
    results=[]
    for t in checkpoints:
        while nxt is not None and nxt[1]<=t:
            venue,received,row=nxt
            nxt=next(rows,None)
            if venue>t:
                continue
            bid,ask,bidqty,askqty=map(float,(row["bid_price"],row["ask_price"],row["bid_amount"],row["ask_amount"]))
            if 0<bid<ask and bidqty>0 and askqty>0:
                q={"exchange_us":venue,"receive_us":received,"Bids":[{"Price":bid,"Amount":bidqty}],"Asks":[{"Price":ask,"Amount":askqty}]}
        results.append(q if q and 0<=t-q["receive_us"]<=3_000_000 else None)
    for _ in rows:
        pass
    return results

cases=[]
skips={}
for asset in assets:
    per_leg={}
    for label,end in zip(maturities,endings):
        inst=f"{asset}-USD-{end}"
        per_leg[label]=(inst,bybar(inst),asofquotes(inst))
    skipped=0
    for i,t in enumerate(checkpoints):
        contracts={}
        for label,(sym,series,depths) in per_leg.items():
            if i>=len(series) or depths[i] is None:
                break
            dataset=series[i]
            if len(dataset)<61 or dataset[-1]["Time"]!=(t//bar_size)*bar_size//1000:
                break
            contracts[label]={"symbol":sym,"bars":dataset,"depth":depths[i]}
        if len(contracts)!=3:
            skipped+=1
            continue
        cases.append({"asset":asset,"asof_us":t,"asof_ms":t//1000,
                      "asof":datetime.fromtimestamp(t/1e6,timezone.utc).isoformat(),"contracts":contracts})
    skips[asset]=skipped
out={"author_matches_pin":True,"pin_sha256":sha256((root/"342.md").read_bytes()).hexdigest(),
     "canonical_source_sha256":sha256(canonical(source).encode()).hexdigest(),
     "official_ta_sha256":sha256(ta.encode()).hexdigest(),
     "source_clock_sha256":sha256(clock.encode()).hexdigest(),
     "archives":archives,"candidates_per_asset":len(checkpoints),"skips":skips}
(root/"stage-receipt.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
(root/"market-job.json").write_text(json.dumps(dict(source=source,ta=ta,clock=clock,cases=cases),ensure_ascii=True,allow_nan=False),encoding="utf8")
print(len(cases),skips)
