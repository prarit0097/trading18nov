from pathlib import Path
from decimal import Decimal as D
import json,re
from hashlib import sha256

ROOT=Path(__file__).resolve().parent
PREV=ROOT.parent.parent/"round70"/"fmex358"
raw=PREV/"cpp-article.html"
mirror=PREV/"cpp-mirror.html"
r=re.compile(r"fmex: tick btcusd_p\s*:\s*(\[[\d.\s,E+\-]+\])")
def rows(p):
 out=[json.loads(x,parse_float=D,parse_int=D) for x in r.findall(p.read_text(encoding="utf8"))]
 assert len(out)>=11 and len(out)%11==0 and all(out[i:i+11]==out[:11] for i in range(11,len(out),11))
 return out[:11]
v=rows(raw)
assert v==rows(mirror)
assert all(len(x)==11 and x[2]<x[4] and x[3]>0 and x[5]>0 for x in v)
specs={10:"abac7a99790b413272b26cfbe0fb3dfcca1eff3aad1b2b906666b66cafd89794",
       11:"7d37eee202cf679f50fd7d01263b494808a01ef53ceeb7e13b23d24aa36ddfc6"}
documents={}
for n,e in specs.items():
 p=ROOT/f"{n}.md"
 body=p.read_bytes()
 assert sha256(body).hexdigest()==e
 text=body.decode("utf8")
 source=text.split(chr(96)*3+" javascript",1)[1].split(chr(96)*3,1)[0].lstrip("\r\n")
 (ROOT/f"{n}-exact.js").write_bytes(source.encode())
 data={k:int(z) if z.isdecimal() else {"true":True,"false":False}.get(z,z)
       for k,z in re.findall(r"^\|([A-Za-z_]+)\|([^|]+)\|[^|]+\|$",text,re.M)}
 assert data["Interval"]==3 and data["minPrice"]==9000 and data["maxPrice"]==30000
 documents[n]={"source_sha256":sha256(source.encode()).hexdigest(),"document_sha256":e,"settings":data}
fixture={"docs":documents,"sessions":[v[:5],v[5:10],v[10:]],
         "article_sha256":sha256(raw.read_bytes()).hexdigest(),"mirror_sha256":sha256(mirror.read_bytes()).hexdigest()}
(ROOT/"fixtures10-11.json").write_text(json.dumps(fixture,indent=2,default=str)+"\n",encoding="utf8",newline="\n")
print({k:v["source_sha256"] for k,v in documents.items()})
