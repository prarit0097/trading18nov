"""Verify cached monthly market archives and the two retained public funding API receipts."""
import argparse
import csv
from datetime import datetime, timedelta, UTC
from decimal import Decimal as D
from hashlib import file_digest
import io
import json
from pathlib import Path
from zipfile import ZipFile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--archive-dir",type=Path,required=True)
parser.add_argument("--out",type=Path,default=Path(__file__).with_name("round125-2954-funding-inputs.json"))
args=parser.parse_args()
base=Path(__file__).parent

def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def archive_data(path):
    expected=path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    assert sha(path)==expected
    with ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        yield from csv.DictReader(io.TextIOWrapper(f,encoding="utf-8"))

def clock(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=UTC).timestamp())*1000

def iso(ms):
    return (datetime(1970,1,1,tzinfo=UTC)+timedelta(milliseconds=ms)).isoformat()

urls={
    "funding":"https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/",
    "mark":"https://data.binance.vision/data/futures/um/monthly/markPriceKlines/BTCUSDT/1m/"
}
rates={}
months={}
for month in ("2023-06","2023-07","2023-10","2023-11"):
    start=datetime.fromisoformat(month+"-01T00:00:00+00:00")
    finish=(start+timedelta(days=32)).replace(day=1)
    startms,finishms=clock(start.isoformat()),clock(finish.isoformat())
    expected_count=(finishms-startms)//60000
    mark_path=args.archive_dir/f"mark-BTCUSDT-1m-{month}.zip"
    rate_path=args.archive_dir/f"BTCUSDT-fundingRate-{month}.zip"
    mark_rows=0
    for i,row in enumerate(archive_data(mark_path)):
        ms=startms+i*60_000
        assert int(row["open_time"])==ms and int(row["close_time"])==ms+59_999
        o,h,l,c=map(D,(row["open"],row["high"],row["low"],row["close"]))
        assert 0<l<=min(o,c)<=max(o,c)<=h
        mark_rows += 1
    assert mark_rows==expected_count
    rate_count=0
    for row in archive_data(rate_path):
        t=int(row["calc_time"])
        assert startms<=t<finishms and t not in rates and int(row["funding_interval_hours"])==8
        rates[t]=D(row["last_funding_rate"])
        rate_count+=1
    months[month]={"complete_mark_rows":mark_rows,"funding_rows":rate_count,
                   "mark":{"filename":mark_path.name,"sha256":sha(mark_path),
                           "url":urls["mark"]+mark_path.name.removeprefix("mark-")},
                   "funding":{"filename":rate_path.name,"sha256":sha(rate_path),"url":urls["funding"]+rate_path.name}}
api_checks=[]
for tag,start,end,expected_size,expected_marks in (
    ("june21-july01","2023-06-21","2023-07-02",33,0),
    ("oct01-nov01","2023-10-01","2023-11-02",96,5),
):
    path=base/f"binance-funding-{tag}-2023.json"
    startms,endms=clock(start),clock(end)-1
    actual=json.loads(path.read_bytes())
    expected={t:rate for t,rate in rates.items() if startms<=t<=endms}
    got={r["fundingTime"]:D(r["fundingRate"]) for r in actual}
    assert got==expected and len(actual)==len(got)==expected_size
    exact=[{"utc":iso(r["fundingTime"]),"mark":r["markPrice"]} for r in actual if r["markPrice"]]
    assert len(exact)==expected_marks and all(D(e["mark"])>0 for e in exact)
    api_checks.append({"filename":path.name,"sha256":sha(path),
        "url":f"https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime={startms}&endTime={endms}&limit=250",
        "exact_rate_and_timestamp_matches":len(actual),"settlement_marks_returned":exact,
        "missing_settlement_marks":len(actual)-len(exact)})
out={
    "schema_version":1,"round":125,"strategy_id":2954,"results":[],
    "scope":"Funding and mark inputs for two historical replay windows. No fill or balance is implied.",
    "verified_monthly_archives":months,"public_funding_api":api_checks,
    "method":"All eight official SHA-256 sidecars, complete contiguous minute open and close times, positive bounded OHLC, every exact funding time and signed rate reconciled to the public REST receipt. Blank charge marks can be modeled using the corresponding minute open with low/high sensitivity.",
    "ledger_tool":{"filename":"ledger2954.py","sha256":sha(base/"ledger2954.py")},
    "verifier":{"filename":Path(__file__).name,"sha256":sha(Path(__file__))}
}
args.out.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8",newline="\n")
print(args.out,sha(args.out))
print([(row["exact_rate_and_timestamp_matches"],row["missing_settlement_marks"],row["settlement_marks_returned"]) for row in api_checks])

