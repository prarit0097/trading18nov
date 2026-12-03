"""Rebuild two preselected August pullback baskets from the original archived market minutes."""
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs,urlparse
import argparse
import gzip
import json

from openlot_802_future_checks import leg

ROOT=Path(__file__).resolve().parent
EVIDENCE=ROOT/"pullback_minute_evidence.json.gz"
RESULT=ROOT/"pullback_minute_results.json.gz"
CACHE=Path("F:/Trade-research-scratch/seasonal-room/production")
FEE,DRAG=D(".00059"),D(".00030")


def sha(b):
    return sha256(b).hexdigest()


def read(p):
    return json.loads(gzip.decompress((ROOT/p).read_bytes()),parse_float=D)


def projection(rows,slots):
    fields=("time","open","high","low","close","volume")
    out=[]
    for row in rows:
        vals=[row[k] for k in fields] if isinstance(row,dict) else row
        if any(t<=vals[0]<=t+600 for t in slots):
            assert vals[0]%60==0 and len(vals)==6
            out.append([vals[0],*[None if v is None else str(v) for v in vals[1:]]])
    return sorted(out)


def checked():
    result=read(RESULT)
    pins=result["meta"]
    for key,name in (("registration","pullback_minute_protocol.md"),("result","position_pullback_results.json.gz"),
                     ("products","openlot_802_market.json.gz")):
        body=(ROOT/name).read_bytes()
        if key=="registration":
            body=body.replace(b"\r\n",b"\n")
        assert sha(body)==pins[key]
    old=read("position_pullback_results.json.gz")["blocks"]["august"]
    terms=read("openlot_802_market.json.gz")["products"]
    cuts={}
    for venue,b in old["venues"].items():
        cuts[venue]={}
        for i,event in enumerate(old["rows"]):
            if event["state"]=="selected" and b["observations"]["candidate"][i]["status"]=="settled":
                assert all(b["observations"][arm][i]["status"]=="settled" for arm in ("long","reverse"))
                cuts[venue][event["t"]]=event["sides"]
    assert cuts["demo"]==cuts["production"] and list(cuts["demo"])==[1787064300,1787153100]
    return result,terms,cuts["demo"]


def input_data(result,slots,raw):
    portable={} if not EVIDENCE.exists() else read(EVIDENCE)
    fresh={}
    for venue,files in (("production",["seasonal_room_08_production.json.gz"]),
                        ("demo",["native_reactivation_august_demo_1.json.gz","native_reactivation_august_demo_2.json.gz"])):
        items=[]
        for name in files:
            assert sha((ROOT/name).read_bytes())==result["meta"][name]
            for page in read(name):
                url=page["url"];qs=parse_qs(urlparse(url).query)
                start,end=int(qs["start"][0]),int(qs["end"][0])
                if not any(start<=t+600 and end>=t for t in slots):
                    continue
                compact=projection(page["rows"],slots)
                if venue=="demo":
                    rows=compact
                elif raw:
                    original=gzip.decompress((CACHE/(sha(url.encode())+".gz")).read_bytes())
                    assert sha(original)==page["response_sha256"]
                    body=json.loads(original,parse_float=D)
                    assert body["success"] is True and len(body["result"])==page["source_rows"]
                    rows=projection(body["result"],slots)
                else:
                    rows=portable[venue][len(items)]["rows"]
                batch=dict(url=url,source_sha256=page["response_sha256"],symbol=page["symbol"],rows=rows)
                if venue=="production":
                    # The clipped mark projection encodes absent volume as zero. Match all traded values exactly.
                    by={row[0]:row for row in rows}
                    for at,*vals in compact:
                        assert at in by
                        for i,(x,y) in enumerate(zip(vals,by[at][1:],strict=True)):
                            if i==4 and page["symbol"].startswith("MARK:") and y is None:
                                assert D(x)==0
                            else:
                                assert x==y or x is not None and y is not None and D(x)==D(y)
                items.append(batch)
        assert [[x["url"],x["source_sha256"]] for x in items]==result["original_urls"][venue]
        fresh[venue]=items
    return fresh


def verify(raw=False,build=False):
    result,terms,cuts=checked()
    source=input_data(result,cuts,raw or build)
    data=json.dumps(source,sort_keys=True,separators=(",",":")).encode()
    if build and not EVIDENCE.exists():
        with EVIDENCE.open("xb") as f:f.write(gzip.compress(data,mtime=0))
    assert json.loads(gzip.decompress(EVIDENCE.read_bytes()))==source
    for venue,pages in source.items():
        tape={}
        for page in pages:
            book=tape.setdefault(page["symbol"],{})
            for at,*values in page["rows"]:
                vals=tuple(None if z is None else D(z) for z in values)
                assert book.setdefault(at,vals)==vals
        out=[]
        for t,sides in cuts.items():
            for arm in ("candidate","long","reverse"):
                legs={};deadlines=[]
                for s,registered in sides.items():
                    trade=tape[s];marks=tape["MARK:"+s]
                    if t not in trade or trade[t][4]<3:
                        legs[s]=dict(status="missing_entry",reported_volume=trade[t][4] if t in trade else None)
                        continue
                    side=registered if arm=="candidate" else 1 if arm=="long" else -registered
                    legs[s]=leg(t,trade,marks,terms[venue][s],side)
                    if t+600 in trade and trade[t+600][4]>=3:
                        a,b=trade[t][0],trade[t+600][0];qty=3*D(str(terms[venue][s]["contract_value"]))
                        deadlines.append(qty*(side*(b-a)-D("1.5")*(FEE+DRAG)*(a+b)))
                row=dict(t=t,arm=arm,legs=legs,deadline_only_stress=sum(deadlines) if len(deadlines)==4 else None)
                if all(x["status"]=="modeled" for x in legs.values()):
                    row.update({key:sum(x[key] for x in legs.values()) for key in ("gross","fee","drag","net")})
                    row["stress"]=row["gross"]-D("1.5")*(row["fee"]+row["drag"])
                out.append(row)
        def compare(a,b):
            if isinstance(a,dict):
                assert set(a)==set(b)
                for k,v in a.items():compare(v,b[k])
            elif isinstance(a,list):
                assert len(a)==len(b)
                for l,r in zip(a,b,strict=True):compare(l,r)
            elif isinstance(a,D):assert a==D(str(b))
            else:assert a==b
        compare(out,result["records"][venue])
    print("Verified 2 registered observations, 2 venues, 3 matched orientations and protective/fee paths.")


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--raw",action="store_true");cli.add_argument("--build",action="store_true")
    args=cli.parse_args();verify(args.raw,args.build)
