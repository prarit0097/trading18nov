from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
from zipfile import ZipFile
import csv,gzip,io,json,re,sys

root=Path(__file__).resolve().parent
r63=root.parent.parent/"round63"/"eth4910"
fence=chr(96)*3
def md(path):
    return path.read_text(encoding="utf8").split(fence+" javascript\n")[1].split("\n"+fence)[0]
def envelope(html):
    text=html.read_text(encoding="utf8")
    r=re.search(r'(?s)<script[^>]*>\s*window\.__reactRouterContext\.streamController\.enqueue\((".*?")\)\s*;?\s*</script>',text)
    return json.loads(json.loads(r[1]))
def norm(x):
    return "\n".join(line.rstrip() for line in x.splitlines()).strip()
original=md(root/"4595.md")
parts=envelope(root/"publisher.html")
live,=[s for s in parts if isinstance(s,str) and s.startswith("/*backtest") and "Shock_Departure" in s]
assert norm(original)==norm(live)
published,=[json.loads(s) for s in parts if isinstance(s,str) and s.startswith('[["ContractTypeIdx"') and "Shock_Departure" in s]
defaults={row[0]:(0 if isinstance(row[3],str) and row[3].startswith("$$$__list__$$$") else row[3]) for row in published}
overrides=dict(json.loads(re.search(r"(?m)^args: (.*)$",original)[1]))
assert overrides=={"ContractTypeIdx":2,"Shock_Reduce_N":2,"Shock_Departure":2,"Shock_ATR_Cycle":14,"Trend_Reduce_N":2,"Trend_UseLeverval":3}
effective=defaults|overrides
raw=next(s for s in envelope(root.parent/"342"/"fmz-ta-page.html") if isinstance(s,str) and "var Std = {\n    _skip: function" in s)
ta=raw.split(fence+" javascript\n")[1].split("\n"+fence)[0]
prior=r63/"input4910.json.gz"
input=json.loads(gzip.decompress(prior.read_bytes()))
assert input["contract"]=="ETH-USD-260925"
sys.path.insert(0,str(r63))
from scan4910 import rows
minutes=rows()
fetched=[]
with gzip.open(root/"tardis-old-feb-first.gz","rt",newline="") as data:
    for row in csv.DictReader(data):
        assert row["symbol"]=="ETH-USD-210326" and row["exchange"]=="okex-futures"
        fetched.append((int(row["timestamp"]),int(row["local_timestamp"])))
assert len(fetched)>1000
def digest(f):
    return sha256(f.read_bytes()).hexdigest()
sourceproof={"author_url":"https://www.fmz.com/strategy/255502","published_page_sha256":digest(root/"publisher.html"),
             "document_sha256":digest(root/"4595.md"),"body_sha256":sha256(original.encode()).hexdigest(),
             "matches_public_ignoring_trailing_space":True,"primitive_defaults":defaults,"embedded_overrides":overrides}
evidence={"source":sourceproof,"official_ta_sha256":sha256(ta.encode()).hexdigest(),
          "original_range":{"from":"2021-01-01","to_exclusive":"2021-02-13","symbol":"ETH-USD-210326",
                            "february_1_exact_rows":len(fetched),"february_1_trade_timestamps":[min(x[0] for x in fetched),max(x[0] for x in fetched)],
                            "february_1_signed_tape_sha256":digest(root/"tardis-old-feb-first.gz"),
                            "no_key_non_boundary_response":json.loads((root/"tardis-old-end-access.json").read_bytes()),
                            "v5_history_expired_errors":[json.loads((root/f"okx-expired-{i}.json").read_bytes()) for i in range(2)]},
          "same_venue_later_quarter":{"reuse_market_certificate":input["provenance"],"fixture_sha256":digest(prior),
                                    "official_minutes":len(minutes),"first_minute_ms":minutes[0][0],"last_minute_ms":minutes[-1][0]},
          "publisher_image_sha256":digest(root/"author-screen.jpeg")}
data={"source":original,"ta":ta,"arguments":effective,"contract":input["contract"],"begin":input["begin"],"end":input["end"],
      "books":input["books"],"trades":input["trades"],"minutes":minutes,"provenance":evidence}
out=root/"input4595.json.gz"
with gzip.GzipFile(out,"wb",mtime=0) as output:
    output.write(json.dumps(data,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode())
(root/"stage-receipt.json").write_text(json.dumps(evidence,indent=2,ensure_ascii=True)+"\n",encoding="utf8")
print(len(data["books"]),len(data["trades"]),len(minutes),len(fetched))
