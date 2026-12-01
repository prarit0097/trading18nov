from pathlib import Path
from hashlib import sha256

root=Path(__file__).resolve().parent
source=(root/"replay.cjs").read_text(encoding="utf8")
r={
    "price*.95,price*1.05":"price*.99,price*1.01",
    "markRange[0]*.95,markRange[1]*1.05":"markRange[0]*.99,markRange[1]*1.01",
    "input4595.json.gz":"input4595-extended.json.gz",
    "const configs=[[100,57_600_000],[50,57_600_000],[200,57_600_000],[100,0]];":"const configs=[[100,57_600_000]];",
    "error4595.txt":"error4595-extended.txt",
    "log.push(['account',at,result]);":"",
    "log.push(['hold',at,p]);":"",
    "log.push(['ticker',at,tick[0],tick[1][0][0],tick[2][0][0]]);":"lastTicker=[at,tick[0],tick[1][0][0],tick[2][0][0]];",
    "let oid=0, cycle=0,":"let lastTicker; let oid=0, cycle=0,",
    "log.push(['order',at,o.id,side,Number(reduce),limit,num,book[0]]);":"log.push(['order',at,o.id,side,Number(reduce),limit,num,book[0],lastTicker]);",
    "if(trace.at(-1)?.[1]!==host.CmiVal)trace.push([at,host.CmiVal,host.LastBarTime]);":
         "if(trace.at(-1)?.[1]!==host.CmiVal||trace.at(-1)?.[3]!==held.size) trace.push([at,host.CmiVal,host.LastBarTime,held.size,host.TrendTreadInfo.AdmissionBasePrice,host.TrendTreadInfo.LadderIndex,Array.isArray(host.Trend_ATR)?host.Trend_ATR.at(-1):null]);",
}
for old,new in r.items():
    assert old in source,old
    source=source.replace(old,new)
(root/"replay_extended.cjs").write_text(source,encoding="utf8")
print(sha256(source.encode()).hexdigest())
