from datetime import UTC,datetime
from pathlib import Path
from hashlib import sha256
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile
import csv,io,json,sys

root=Path(sys.argv[1])
quotes=root/"round123-2954-july-native-quote-test.json"
q=json.loads(quotes.read_bytes())
rows=[]
for match in q["native_quotes"]:
    d=match["day"]
    name=f"BTCUSDT-bookDepth-{d}.zip"
    u=f"https://data.binance.vision/data/futures/um/daily/bookDepth/BTCUSDT/{name}"
    target=root/name
    cut=next(r["cutoff_ms"] for r in match["clock_checks"] if r.get("delay_ms")==40)
    try:
        with urlopen(u+".CHECKSUM",timeout=18) as f:
            signed=f.read(512).decode().split()[0]
        if not target.is_file():
            with urlopen(u,timeout=18) as f:
                downloaded=f.read(3_000_001)
            assert len(downloaded)<3_000_001
            target.write_bytes(downloaded)
    except HTTPError as e:
        rows.append({"day":d,"url":u,"unavailable_status":e.code})
        continue
    assert sha256(target.read_bytes()).hexdigest()==signed
    with ZipFile(target) as z,z.open(z.namelist()[0]) as blob:
        reader=csv.DictReader(io.TextIOWrapper(blob,encoding="utf-8"))
        assert reader.fieldnames==["timestamp","percentage","depth","notional"]
        bands={}
        for row in reader:
            instant=datetime.fromisoformat(row["timestamp"]).replace(tzinfo=UTC)
            timestamp=round(instant.timestamp()*1000)
            bands.setdefault(timestamp,[]).append(row["percentage"])
    times=sorted(bands)
    previous=max((p for p in times if p<=cut),default=None)
    future=min((p for p in times if p>cut),default=None)
    rows.append({"day":d,"url":u,"sha256":signed,"snapshots":len(times),"cutoff_ms":cut,
                 "last_snapshot_age_ms":None if previous is None else cut-previous, "future_snapshot_delay_ms":None if future is None else future-cut,
                 "percentage_bands":bands.get(previous, [])})
result={"id":2954,"quote_report_sha256":sha256(quotes.read_bytes()).hexdigest(),"sources":rows,
        "scope":"Issuer aggregate percentage-depth snapshot receipts. These do not expose executable individual levels at the model cutoff. No interpolation."}
(root/"round123-2954-aggregate-depth.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(rows)
