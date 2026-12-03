"""Reconstruct Treasury signals from FiscalData discovery and dated TreasuryDirect releases."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from btc_print_check_replay import match
from seasonal_room_checks import audit_arm
from r6_session_transport_checks import mark
import gzip
import json
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/treasury-verification")
ISSUER="https://www.treasurydirect.gov/xml/"
INDEX="https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?"
HOLIDAYS={date(2026,7,3),date(2026,11,26)}
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def cached(url):
    CACHE.mkdir(parents=True,exist_ok=True)
    p=CACHE/sha256(url.encode()).hexdigest()
    if not p.exists():
        with urlopen(url,timeout=20) as r:p.write_bytes(r.read())
    return p.read_bytes()


def opens(month):
    d=date(2026,month,1);ans={}
    while d.month==month:
        if d.weekday()<5 and d not in HOLIDAYS:
            # July is EDT and every enrolled November 2026 open is EST.
            ans[d]=int(datetime.combine(d,time(13 if month==7 else 14,30),timezone.utc).timestamp())
        d+=timedelta(days=1)
    return ans


def next_session(d):
    while True:
        d+=timedelta(days=1)
        if d.weekday()<5 and d not in HOLIDAYS:return d


def auction(r):
    raw=cached(ISSUER+r["xml_filenm_comp_results"])
    fields={i.tag.rsplit("}",1)[-1]:i.text for i in ET.fromstring(raw).iter() if i.text and len(i)==0}
    legacy="AuctionDate" in fields
    assert fields["CUSIP"]==r["cusip"] and fields["AuctionDate" if legacy else "CompetitiveAuctionCloseDate"]==r["auction_date"]
    assert fields["SecurityType"].upper()=="NOTE" and fields["FloatingRate"]==fields["InflationIndexSecurity" if legacy else "InflationProtected"]=="N"
    clock=datetime.strptime(r["closing_time_comp"],"%I:%M %p").strftime("%H:%M")
    if legacy:assert fields["CompetitiveClosingTime"]==clock and fields["ReleaseTime"]>=clock
    else:assert datetime.strptime(fields["CompetitiveAuctionCloseTime"].replace(" ET",""),"%I:%M %p").strftime("%H:%M")==clock
    metrics=(["BidToCoverRatio","PrimaryDealerAccepted","DirectBidderAccepted","IndirectBidderAccepted"] if legacy else
             ["BidToCoverRatio","PrimaryDealersCompetitiveParAwarded","DirectBiddersCompetitiveParAwarded","IndirectBiddersCompetitiveParAwarded"])
    diff=[k for k,j in zip(metrics,("bid_to_cover_ratio","primary_dealer_accepted","direct_bidder_accepted","indirect_bidder_accepted"))
          if D(fields[k])!=D(r[j])]
    odds,deal,direct,ind=[Fraction(fields[k]) for k in metrics];assert min(odds,deal,direct,ind)>0
    return (date.fromisoformat(r["auction_date"]),r["cusip"],r["original_security_term"],
            odds,ind/(ind+deal+direct),fields.get("ReleaseTime"),diff)


def primary():
    query=urlencode({"filter":"auction_date:gte:2026-03-01,auction_date:lte:2026-11-30,security_type:eq:Note","page[size]":200})
    index=json.loads(cached(INDEX+query));records=index["data"]
    assert len(records)==index["meta"]["total-count"]
    fiscal=[r for r in records if r["floating_rate"]==r["inflation_index_security"]=="No" and
           r["original_security_term"] in {"2-Year","3-Year","5-Year","7-Year","10-Year"}]
    url="https://www.treasurydirect.gov/TA_WS/securities/search?"+urlencode(dict(startDate="2026-03-01",endDate="2026-12-01",type="Note",format="json"))
    notes=[]
    fields={"auction_date":"competitiveAuctionCloseDate","cusip":"cusip","original_security_term":"originalSecurityTerm",
            "closing_time_comp":"competitiveAuctionCloseTime","xml_filenm_comp_results":"treasuryAuctionResultsXmlFileName",
            "bid_to_cover_ratio":"bidToCoverRatio","primary_dealer_accepted":"primaryDealersCompetitiveParAwarded",
            "direct_bidder_accepted":"directBiddersCompetitiveParAwarded","indirect_bidder_accepted":"indirectBiddersCompetitiveParAwarded"}
    for r in json.loads(cached(url)):
        d=r["competitiveAuctionCloseDate"][:10]
        if not "2026-03-01"<=d<="2026-11-30" or r["originalSecurityTerm"] not in {"2-Year","3-Year","5-Year","7-Year","10-Year"}:continue
        if r["securityType"]!="Note" or r["floatingRate"]!="No" or r["inflationProtected"]!="No":continue
        note={k:r[v] for k,v in fields.items()};note["auction_date"]=d;notes.append(note)
    bykey={(r["auction_date"],r["cusip"]):r for r in notes}
    assert len(bykey)==45 and Counter(r["auction_date"][:7] for r in notes)=={f"2026-{m:02}":5 for m in range(3,12)}
    for prev in fiscal:
        current=bykey[(prev["auction_date"],prev["cusip"])]
        for k in ("bid_to_cover_ratio","primary_dealer_accepted","direct_bidder_accepted","indirect_bidder_accepted"):
            assert D(prev[k])==D(current[k])
    with ThreadPoolExecutor(4) as pool:observed=sorted(pool.map(auction,notes))
    calls=defaultdict(list);prior={};reported=[]
    for d,c,term,cover,share,release,diff in observed:
        if term in prior:
            prev,prev_share=prior[term]
            sign=int(cover>prev and share>prev_share)-int(cover<prev and share<prev_share)
        else:sign=None
        calls[next_session(d)].append((sign,d,c,term));prior[term]=(cover,share)
        reported.append([str(d),term,release,diff])
    expect={}
    for month in (7,11):
        for day,clock in opens(month).items():
            bunch=calls[day];sides=[x[0] for x in bunch]
            side=sides[0] if sides and len(set(sides))==1 and sides[0] in (-1,1) else None
            expect[str(day)]=[clock,side,bunch]
    assert len({(r[0],r[1]) for r in observed})==len(observed) and len(expect)==42
    times=[r[2] for r in reported if r[2]]
    print("Primary sources:",len(fiscal),"conventional FiscalData records and",len(notes),"eligible TreasuryDirect issuances;",
          "release times present",len(times),"range",min(times),max(times),"; index differences",sum(bool(r[3]) for r in reported))
    print("Eligible directions:",{d:r[1] for d,r in expect.items() if r[1]})
    return expect


def saved(name):
    return json.loads(gzip.decompress((ROOT/("treasury_demand_"+name+".json.gz")).read_bytes()))


def verify(originals=False):
    result=saved("results");notes=saved("auctions")["notes"];xml=saved("xml")["rows"];markets=saved("delta")
    for k,n in (("source_sha256","auctions"),("xml_sha256","xml"),("delta_sha256","delta")):
        assert result[k]==sha256((ROOT/("treasury_demand_"+n+".json.gz")).read_bytes()).hexdigest()
    assert sha256((ROOT/"treasury_demand_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==result["protocol"]
    byid={(x["day"],x["cusip"]):x for x in xml}
    assert len(byid)==len(notes)==45
    ordered=defaultdict(list);collected=defaultdict(list)
    for note in notes:
        i=note["index"];d=i["competitiveAuctionCloseDate"][:10];c=i["cusip"];a=byid[d,c];f=a["fields"]
        if originals:assert sha256(cached(a["url"])).hexdigest()==a["sha256"]
        assert note["index_agrees"] and Fraction(note["bid_cover"])==Fraction(f["BidToCoverRatio"])
        amt=note["competitive_accepted"]
        for k,l,n in (("primary","PrimaryDealerAccepted","PrimaryDealersCompetitiveParAwarded"),
                      ("direct","DirectBidderAccepted","DirectBiddersCompetitiveParAwarded"),
                      ("indirect","IndirectBidderAccepted","IndirectBiddersCompetitiveParAwarded")):
            assert amt[k]==int(f[l] if l in f else f[n])
        ordered[i["originalSecurityTerm"]].append((d,c,Fraction(note["bid_cover"]),Fraction(amt["indirect"],sum(amt.values()))))
    for term,seq in ordered.items():
        chronological=sorted(seq);assert len(chronological)==9
        for today,prev in zip(chronological[1:],chronological[:-1]):
            d,c,cover,share=today;before,p,old,oldshare=prev
            ds=int(cover>old and share>oldshare)-int(cover<old and share<oldshare)
            collected[next_session(date.fromisoformat(d))].append((ds,d,c,p,before,share,oldshare))
    raw_signals=primary() if originals else None
    for n,month in (("july",7),("november",11)):
        block=result["blocks"][n];open_grid=opens(month);source=markets["blocks"][n]
        assert len(open_grid)==len(block["rows"])
        for (day,t),saved_row in zip(open_grid.items(),block["rows"],strict=True):
            items=collected[day];signs={q[0] for q in items}
            calls={r["cusip"]:r for r in saved_row["source"]}
            assert calls.keys()=={q[2] for q in items}
            for direction,d,c,p,before,share,oldshare in items:
                s=calls[c];assert (s["side"],s["auction_date"],s["previous_cusip"],s["previous_date"])==(direction,d,p,before)
                match(float(share),s["indirect_share"]);match(float(oldshare),s["previous_indirect_share"])
            side=next(iter(signs)) if len(signs)==1 and 0 not in signs else None
            assert (t,side,str(day))==(saved_row["t"],saved_row["side"],saved_row["day"])
            assert saved_row["status"]==("signal" if side else "mixed_or_tied" if items else "no_auction")
            assert saved_row["early_close"]==(day==date(2026,11,27))
            if originals:assert raw_signals[str(day)][:2]==[t,side]
        for v in ("demo","production"):
            stats=block[v];q=markets["products"][v]
            tape={s:{r[0]:r for r in rows} for s,rows in source["market"][v].items()}
            events=stats["events"];expected=[(r["t"],r["side"]) for r in block["rows"] if r["side"]]
            assert [(r["t"],r["direction"]) for r in events]==expected
            for name in ("candidate","long","reverse","account"):
                cp={};records=[]
                for r in events:
                    t=r["t"];side=(1 if name=="long" else -r["direction"] if name=="reverse" else r["direction"])
                    cp[t]=dict.fromkeys(SYMS,side)
                    if name!="account":match(mark(t,cp[t],tape,q),r["marks"][name])
                    p=r["account"] if name=="account" else r["standalone"][name]
                    val=p.get("model",{}).get("net")
                    records.append([t,p["status"],val,p["status"],val])
                totals=stats["account"] if name=="account" else stats["standalone"][name]
                norm=dict(totals,statuses=totals["counts"],settled=totals["n"],terminal_dd=totals.get("terminal_drawdown"))
                audit_arm(records,cp,tape,q,norm,name=="account")
            for control,summary in stats["paired"].items():
                pairs=[(r["standalone"]["candidate"]["model"]["net"],r["standalone"][control]["model"]["net"])
                       for r in events if r["standalone"]["candidate"]["status"]==r["standalone"][control]["status"]=="settled"]
                assert summary["n"]==len(pairs)
                for j,key in enumerate(("candidate","control")):
                    match(sum(a[j] for a in pairs) if pairs else None,summary[key])
            print(n,v,stats["standalone"]["candidate"]["n"],"settlements",stats["standalone"]["candidate"]["net"],"net; account",stats["account"]["terminal_net"])
    assert result["orders"]==0


if __name__=="__main__":verify("--raw" in sys.argv)
