"""Compare prior-date Treasury demand at the next NYSE open across two Delta venues."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,time,timedelta
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path
import sys
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import jump_recovery as market_api
from calendar_impulse import evaluate,tape
from treasury_demand_capture import CACHE,FILE,PROTO,ROOT,digest,freeze,get,read,write

V=("demo","production"); COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
BLOCKS={"july":(date(2026,7,1),date(2026,7,31)),"november":(date(2026,11,1),date(2026,11,30))}
HOLIDAYS={date(2026,m,d) for m,d in ((1,1),(1,19),(2,16),(4,3),(5,25),(6,19),(7,3),(9,7),(11,26),(12,25))}
ETZONE=ZoneInfo("America/New_York")
XML=ROOT/"treasury_demand_xml.json.gz"
MARKET=ROOT/"treasury_demand_delta.json.gz"
OUTPUT=ROOT/"treasury_demand_results.json.gz"


def get_xml(row):
    filename=row["index"]["treasuryAuctionResultsPressReleaseFileName"].replace(".pdf",".xml")
    url="https://www.treasurydirect.gov/xml/"+filename
    raw=get(url,CACHE/filename);root=ET.fromstring(raw)
    fields={element.tag.split("}")[-1]:element.text.strip() for element in root.iter() if element.text and element.text.strip() and len(element)==0}
    s=row["index"];day=s["competitiveAuctionCloseDate"][:10]
    assert fields["CUSIP"]==s["cusip"] and day==fields.get("AuctionDate",fields.get("CompetitiveAuctionCloseDate")) and D(row["bid_cover"])==D(fields["BidToCoverRatio"])
    for i,key,other in (("direct","DirectBidderAccepted","DirectBiddersCompetitiveParAwarded"),("indirect","IndirectBidderAccepted","IndirectBiddersCompetitiveParAwarded"),
                        ("primary","PrimaryDealerAccepted","PrimaryDealersCompetitiveParAwarded")):
        assert row["competitive_accepted"][i]==int(fields.get(key,fields.get(other)))
    return dict(cusip=s["cusip"],day=day,url=url,sha256=digest(raw),source_release_time=fields.get("ReleaseTime"),competitive_close=fields.get("CompetitiveAuctionCloseTime"),
                schema=root.tag,fields={k:v for k,v in fields.items() if k in ("CUSIP","AuctionDate","CompetitiveAuctionCloseDate","CompetitiveAuctionCloseTime","ReleaseTime","BidToCoverRatio",
                "DirectBidderAccepted","IndirectBidderAccepted","PrimaryDealerAccepted","DirectBiddersCompetitiveParAwarded","IndirectBiddersCompetitiveParAwarded","PrimaryDealersCompetitiveParAwarded")})


def active(day):return day.weekday()<5 and day not in HOLIDAYS


def next_session(day):
    candidate=day+timedelta(days=1)
    while not active(candidate):candidate+=timedelta(days=1)
    return candidate


def predictors(notes,xml):
    historic=defaultdict(list);grouped=defaultdict(list)
    for r,x in zip(notes,xml,strict=True):
        s=r["index"];a=date.fromisoformat(s["competitiveAuctionCloseDate"][:10]);tenor=s["originalSecurityTerm"]
        assert x["day"]==a.isoformat() and x["cusip"]==s["cusip"] and r["index_agrees"]
        accepted=r["competitive_accepted"];share=Fraction(accepted["indirect"],sum(accepted.values()));cover=D(r["bid_cover"])
        ref=historic[tenor][-1] if historic[tenor] else None
        side=0
        if ref:
            assert ref[0]<a
            ds=share-ref[1];dc=cover-ref[2]
            if ds*Fraction(dc)>0:side=1 if dc>0 else -1
        record=dict(auction_date=a.isoformat(),cusip=s["cusip"],tenor=tenor,reopening=s["reopening"],bid_cover=str(cover),indirect_share=float(share),
                    previous_cusip=ref[3] if ref else None,previous_date=ref[0].isoformat() if ref else None,previous_bid_cover=str(ref[2]) if ref else None,
                    previous_indirect_share=float(ref[1]) if ref else None,side=side if ref else None,release_time=x["source_release_time"])
        grouped[next_session(a)].append(record)
        historic[tenor].append((a,share,cover,s["cusip"]))
    events={}
    for label,(first,last) in BLOCKS.items():
        clocks=[];k=first
        while k<=last:
            if active(k):
                sources=grouped.get(k,[]);ds={r["side"] for r in sources};side=None
                if not sources:status="no_auction"
                elif None in ds:status="unknown_comparison"
                elif len(ds)==1 and 0 not in ds:status="signal";side=next(iter(ds))
                else:status="mixed_or_tied"
                ts=int(datetime.combine(k,time(9,30),tzinfo=ETZONE).timestamp())
                clocks.append(dict(t=ts,day=k.isoformat(),source=sources,status=status,side=side,early_close=(k==date(2026,11,27))))
            k+=timedelta(days=1)
        events[label]=clocks
    return events


def markets(events):
    original=read(ROOT/"shock_recovery_inputs.json.gz")
    q=dict(protocol=PROTO,products={v:original[v+"_products"] for v in V},blocks={})
    market_api.CACHE=CACHE
    for block,rows in events.items():
        scheduled=[(r["t"],set(range(r["t"]-60,r["t"]+601,60))) for r in rows if r["side"]]
        jobs=[(v,p+s,w) for _,w in scheduled for v in V for s in COINS for p in ("","MARK:")]
        with ThreadPoolExecutor(6) as pool:answers=list(pool.map(market_api.delta,jobs))
        data={v:defaultdict(list) for v in V};refs=[]
        for v,s,series,ref in answers:data[v][s].extend(series);refs.append(ref)
        q["blocks"][block]=dict(market=data,receipts=refs)
    write(MARKET,q)


def main():
    freeze();source=read(FILE);assert source["protocol"]==PROTO
    if "--capture" in sys.argv and not XML.exists():
        with ThreadPoolExecutor(6) as pool:xml=list(pool.map(get_xml,source["notes"]))
        write(XML,dict(protocol=PROTO,rows=xml))
    events=predictors(source["notes"],read(XML)["rows"])
    if "--capture" in sys.argv and not MARKET.exists():markets(events)
    spec=read(MARKET);assert spec["protocol"]==PROTO
    results={}
    for label,rows in events.items():
        selected=[(r["t"],r["side"]) for r in rows if r["side"]]
        rec=dict(rows=rows,counts=Counter(r["status"] for r in rows))
        for v in V:rec[v]=evaluate(selected,tape(spec["blocks"][label]["market"][v]),spec["products"][v])
        results[label]=rec
        print(label,rec["counts"],[(v,rec[v]["standalone"]["candidate"],rec[v]["paired"]) for v in V],flush=True)
    write(OUTPUT,dict(protocol=PROTO,source_sha256=digest(FILE.read_bytes()),xml_sha256=digest(XML.read_bytes()),delta_sha256=digest(MARKET.read_bytes()),blocks=results,orders=0))


if __name__=="__main__":main()
