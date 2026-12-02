from argparse import ArgumentParser
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import json
import sys

def main():
    parser=ArgumentParser()
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--research-root",type=Path,required=True)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(args.repo/"research/round75-ghost4547"))
    import verify_ghost4547 as exact
    base=args.research_root/"round75/ghost4547/reproducibility"
    raw=(base/"binance-archive-manifest.json").read_bytes()
    assert sha256(raw).hexdigest()==exact.ARCHIVE_SHA
    manifest=json.loads(raw)
    codes,defaults=exact.validate_source(base)
    modules,_,state,_=exact.runtime(codes,defaults)
    symbols=modules[4547]["SYMBOLS"]
    state.update(symbols=symbols,bfCount=defaults["bfCount"])
    step=900_000
    data,timeline=exact.market_set(base,manifest,"15m",("2022-05","2022-06"),symbols,step)
    since=exact.ms("2022-06-01")
    records=[]
    for i, timestamp in enumerate(timeline):
        if not since-step <= timestamp < since+95*step: continue
        window={s:data[s][i-168:i+1] for s in symbols}
        assert all(len(v)==169 and v[0]["Trades"]>0 and v[-1]["Trades"]>0 for v in window.values())
        modules[4548]["RECORDS"]=window
        modules[4548]["GetMaxSymbolService"]()
        chosen=state["symbolRecord"].copy()
        ratio=lambda s:abs(data[s][i]["Open"]-data[s][i-168]["Open"])/data[s][i-168]["Open"]
        assert chosen["symbol"]==max(symbols,key=ratio)
        chosen["decision_utc"]=datetime.fromtimestamp((timestamp+step+500)/1000,timezone.utc).isoformat()
        chosen["decision_ms"]=timestamp+step+500
        chosen["bar_open_ms"]=timestamp
        records.append(chosen)
    audit=json.loads((args.repo/"research/round102-4547/first-day-audit.json").read_bytes())
    assert Counter(row["symbol"] for row in records)==audit["june_1_utc_completed_bar_decision_clocks"]["winner_counts"]
    output=Path(__file__).with_name("june1-exact-selector.json")
    output.write_text(json.dumps(records,indent=2)+"\n",encoding="utf8")
    print("source-verified ranks",len(records))
    for i,r in enumerate(records):
        if i<10 or r["symbol"]!=records[i-1]["symbol"] or r["side"]!=records[i-1]["side"]:print(i,r)

if __name__=="__main__":
    main()
