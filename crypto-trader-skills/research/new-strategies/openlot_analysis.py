"""Mark each open lot at the native segment end and reconcile all eligible original metrics."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip,json,math
from pathlib import Path
from openlot_replay import HERE,DEFAULT,SHA,screen
from datetime import datetime,timezone

def usd(x):return D(str(x))
TOLL=D(".001335")
def compute(work=DEFAULT):
    rows={};errors={}
    for fp in work.glob("*-out.jsonl"):
        for line in fp.read_bytes().splitlines():
            v=json.loads(line)
            if not v.get("results"):errors[v["id"]]=v.get("reason");continue
            assert v["id"] not in rows
            rows[v["id"]]=v
    configs=[]
    for paired in screen():
        c=paired["config"];i=c["Catalogue ID"];market=c["Market"];v=rows.get(i)
        arms=[];errors_i=[]
        for n,r in enumerate(paired["windows"]):
            period=("Reference","Later")[n];unclosed=r["Unsettled"]
            stress=usd(r["P&L after all costs (quote)"])-D(".5")*(usd(r["Fees (quote)"])+usd(r["Spread & slippage (quote)"]))
            a=dict(period=period,closes=r["Closed trades / lots"],unsettled=unclosed,realized_stress=str(stress),realized_max_dd=r["After-cost max DD (quote)"]);arms.append(a)
            if not v:
                if not unclosed:a.update(adverse_net=str(stress),marked_net=str(stress))
                else:errors_i.append(errors.get(i,"original_terminal_ledger_unavailable"))
                continue
            source=next(b for b in v["results"] if b["market"]==market and b["period"].split()[-1]==period)
            for col,k in (("Closed trades / lots","trades"),("Unsettled","unsettled"),("Gross P&L (quote)","gross"),
                          ("P&L after all costs (quote)","net"),("Fees (quote)","fees"),("Spread & slippage (quote)","execution"),("After-cost max DD (quote)","net_dd")):
                if not math.isclose(r[col],source[k],rel_tol=1e-9,abs_tol=1e-6):
                    errors_i.append(f"original {period} {k} mismatch");break
            else:
                def belongs(s):return " + " in market or market==s
                groups=[g for g in v["exposures"][next(p for p in v["exposures"] if p.split()[-1]==period)] if belongs(g["market"])]
                assert sum(len(g["lots"]) for g in groups)==unclosed
                pmark=adverse=D(0);details=[]
                for g in groups:
                    bar=g["last"]
                    details.append(dict(market=g["market"],first_open_ms=g["first"],terminal=bar,lots=g["lots"]))
                    if g["lots"] and bar["volume"]<=0:
                        errors_i.append(f"untraded {period} segment endpoint");continue
                    for lot in g["lots"]:
                        sz,entry=map(usd,(lot["size"],lot["p"]))
                        assert g["first"]<=lot["t"]<=bar["openTime"] and sz!=0 and entry>0
                        def exit_at(p):return sz*(p-entry)-TOLL*abs(sz)*(p+entry)
                        pmark+=exit_at(usd(bar["close"]));adverse+=exit_at(usd(bar["low"] if sz>0 else bar["high"]))
                if not errors_i:
                    a.update(marked_net=str(stress+pmark),adverse_net=str(stress+adverse))
                a["segments"]=details
        valid=not errors_i and all("adverse_net" in a for a in arms)
        configs.append(dict(id=i,group=c["Group"],venue=c["venue"],quote="USD" if c["venue"]=="Delta" else "USDT",
                       market=market,minutes=int(c["Replay interval"][:-1]),rule=c["Rule"],windows=arms,errors=errors_i,
                       adverse_both_positive=all(usd(a["adverse_net"])>0 for a in arms) if valid else None))
    return dict(workbook_sha256=SHA,protocol_sha256=sha256((HERE/"openlot_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),configs=configs)

if __name__=="__main__":
    d=compute();fp=HERE/"openlot_results.json.gz"
    fp.write_bytes(gzip.compress(json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    for c in d["configs"]:print(c["id"],c["market"],[round(float(v["adverse_net"]),2) if "adverse_net" in v else None for v in c["windows"]],c["errors"])
