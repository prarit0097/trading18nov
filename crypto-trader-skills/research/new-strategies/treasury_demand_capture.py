"""Download original Treasury auction releases; verify dated numbers before crypto replay."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/treasury_demand")
PROTO="fbac635db8613caf980933503951ef01a41d379140b95f2d49bdce6c58e0f91c"
FILE=ROOT/"treasury_demand_auctions.json.gz"
INDEX="https://www.treasurydirect.gov/TA_WS/securities/search?"+urlencode(
    dict(startDate="2026-03-01",endDate="2026-12-31",type="Note",format="json"))
PDF="https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/"
FIELDS=("cusip","competitiveAuctionCloseDate","competitiveAuctionCloseTime","originalSecurityTerm","securityTerm",
        "securityType","floatingRate","inflationProtected","reopening","updatedTimestamp",
        "bidToCoverRatio","directBiddersCompetitiveParAwarded","indirectBiddersCompetitiveParAwarded",
        "primaryDealersCompetitiveParAwarded","treasuryAuctionResultsPressReleaseFileName")
TERMS=("2-Year","3-Year","5-Year","7-Year","10-Year")


def digest(b):return sha256(b).hexdigest()


def write(p,x):
    raw=json.dumps(x,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if p.exists():assert gzip.decompress(p.read_bytes())==raw
    else:p.write_bytes(gzip.compress(raw,mtime=0))


def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def freeze():assert digest((ROOT/"treasury_demand_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO


def get(url,p):
    if not p.exists():
        for i in range(4):
            try:
                with urlopen(url,timeout=20) as r:b=r.read()
                p.write_bytes(b);break
            except OSError:
                if i==3:raise
                time.sleep(i+1)
    return p.read_bytes()


def pdf_extract(path):
    # Public PDF extraction is only required to build the archive, not on offline replay.
    code="import json,sys; from pypdf import PdfReader; r=PdfReader(sys.argv[1]); print(json.dumps([r.pages[0].extract_text(extraction_mode='layout'),r.metadata.get('/CreationDate')]))"
    return json.loads(subprocess.check_output(["python","-c",code,str(path)]))


def fetch_note(r):
    name=r["treasuryAuctionResultsPressReleaseFileName"]
    assert re.fullmatch(r"R_2026[0-9]{4}_[0-9]+\.pdf",name)
    day=date.fromisoformat(r["competitiveAuctionCloseDate"][:10])
    assert name.split("_")[1]==day.strftime("%Y%m%d")
    url=PDF+name;path=CACHE/name;raw=get(url,path)
    text,created=pdf_extract(path)
    lines=[" ".join(l.split()) for l in text.splitlines() if l.strip()]
    cover,=[re.search(r"=\s*(\d+\.\d+)",l).group(1) for l in lines if re.search("bid-to-cover ratio",l,re.I)]
    awards={}
    matching={}
    for role,label in (("primary","Primary Dealer"),("direct","Direct Bidder"),("indirect","Indirect Bidder")):
        found,=[l for l in lines if l.startswith(label)]
        numbers=re.findall(r"\d[\d,]*(?=\s|$)",found)
        awards[role]=int(numbers[-1].replace(",",""));matching[role]=found
    dates=(f"{day.month}/{day.day}/{day.year}",day.strftime("%m/%d/%Y"),day.strftime("%B %d, %Y"),f"{day.strftime('%B')} {day.day}, {day.year}")
    assert any(d in " ".join(lines[:10]) for d in dates)
    assert any("CUSIP" in l and r["cusip"] in l for l in lines)
    denom={key: int(r[field]) for key,field in [("primary","primaryDealersCompetitiveParAwarded"),("direct","directBiddersCompetitiveParAwarded"),
                                                ("indirect","indirectBiddersCompetitiveParAwarded")]}
    agree=cover==r["bidToCoverRatio"] and awards==denom
    return dict(index=r,pdf_url=url,pdf_sha256=digest(raw),pdf_file_creation=created,pdf_text=lines,
                competitive_accepted=awards,bid_cover=cover,index_agrees=agree)


def main():
    freeze();CACHE.mkdir(parents=True,exist_ok=True)
    raw=get(INDEX,CACHE/"treasury-index.json");records=json.loads(raw)
    filtered=[{k:r[k] for k in FIELDS} for r in records if "2026-03-01"<=r["competitiveAuctionCloseDate"][:10]<="2026-11-30" and
          r["securityType"]=="Note" and r["inflationProtected"]=="No" and r["floatingRate"]=="No" and r["originalSecurityTerm"] in TERMS]
    filtered.sort(key=lambda r:(r["competitiveAuctionCloseDate"],r["cusip"]))
    assert len(set((r["competitiveAuctionCloseDate"],r["cusip"]) for r in filtered))==len(filtered)
    with ThreadPoolExecutor(5) as pool:notes=list(pool.map(fetch_note,filtered))
    print(len(notes),sum(r["index_agrees"] for r in notes))
    write(FILE,dict(protocol=PROTO,index_url=INDEX,index_sha256=digest(raw),index_entries=len(records),notes=notes))


if __name__=="__main__":main()
