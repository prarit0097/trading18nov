"""Use the exact prospective native volatility feature with historical closed-bar inputs."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from r6_session_transport import model,pairing
from seasonal_room import decode,read,save
from seasonal_room_checks import grid
from shock_recovery import indexed
from vol_forward import NAMES,feature

ROOT=Path(__file__).resolve().parent
SPEC="88ce0cd84831a39b85a03b5b4e36949f5e33b7be6696fbeeddf766afc9ed255f"
SOURCE="76ac3261cd920c35a06d1f8cc91348b279c37543121be51a7f034d77b9a2837e"
PERIODS={"july":("07_","2026-07-11"),"august":("08_","2026-08-11"),"november":("","2026-11-22")}
OUT=ROOT/"vol_native_history_results.json.gz"


def digest(path):return sha256(path.read_bytes()).hexdigest()


def run():
    assert sha256((ROOT/"vol_native_history_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    assert sha256((ROOT/"vol_forward.py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SOURCE
    metadata=ROOT/"shock_recovery_inputs.json.gz";products=read(metadata)
    out=dict(protocol=SPEC,feature_source_sha256=SOURCE,product_archive_sha256=digest(metadata),blocks={},orders=0)
    for label,(prefix,day) in PERIODS.items():
        files={n:ROOT/("seasonal_room_"+prefix+n+".json.gz") for n in ("features","demo","production","results")}
        states=read(files["results"])["states"];native=decode(read(files["features"]));decisions=[]
        selected=[];directional=[];counts=Counter()
        for t in grid(day):
            receipts={s:dict(bars=[native[s][u] for u in range(t-3900,t,300) if u in native[s]]) for s in NAMES}
            # The archived native status only selects the original feature's input validation path.
            f=feature(t,dict(status=states[str(t)]["residual"],receipts=receipts));state=f["state"]
            counts[state]+=1;decisions.append(dict(t=t,feature=f))
            if state=="unknown":counts[f["reason"]]+=1
            if state!="selected":continue
            e=dict(t=t,sides=f["directions"])
            selected.append(e)
            if all(e["sides"].values()):directional.append(e)
            else:counts["selected_flat"]+=1
        counts["directional"]=len(directional)
        block=dict(sources={k:digest(v) for k,v in files.items()},counts=counts,decisions=decisions,venues={})
        out["blocks"][label]=block
        for v in ("demo","production"):
            data=read(files[v]);hist=indexed(data["series"]) if v=="demo" else decode(data)
            models={name:model(directional,hist,products[v+"_products"],name) for name in ("candidate","reverse","long")}
            if len(selected)!=len(directional):models["long_all_selected"]=model(selected,hist,products[v+"_products"],"long")
            matched={q:{name:pairing(models["candidate"][q],models[name][q]) for name in ("reverse","long")}
                     for q in ("standalone","chronological")}
            block["venues"][v]=dict(policies=models,matched=matched)
            print(label,v,counts,models["candidate"]["summary"],matched,flush=True)
    save(OUT,out)


if __name__=="__main__":run()
