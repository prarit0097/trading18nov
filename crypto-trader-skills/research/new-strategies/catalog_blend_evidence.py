"""Publish the combined bar inputs and native quote eligibility for the frozen clock grid."""
from hashlib import sha256
import gzip
import json
from catalog_blend import BLOCKS,PRODUCTS,ROOT,SYMS,bars30,freeze,merged,propose,states


def make():
    freeze()
    products=json.loads(PRODUCTS.read_bytes())["products"]
    pack=dict(products={s:{k:products[s][k] for k in ("contract_value","tick_size")} for s in SYMS},periods={})
    source=(ROOT/"family_transfer_books.json").read_bytes()
    native={e["t"]:e for e in json.loads(source)["events"] if e["t"]%3600 in (300,2100)}
    result=dict(input_book_sha256=sha256(source).hexdigest(),rows=[])
    for name in ("nov11_20","nov22_dec01","books"):
        tape=merged(name); features={}; votes={}
        for field,prefix in (("trade",""),("mark","MARK:")):
            half=bars30(tape,prefix)
            features[field]={s:[[t,*b] for t,b in sorted(h.items())] for s,h in half.items()}
            votes[field]={s:states(h) for s,h in half.items()}
        if name=="books":
            clocks=sorted(native)
            for t in clocks:
                rec=native[t]
                row=dict(t=t,entry=rec["entry_books"],deadline=rec["deadline_books"])
                for f in ("trade","mark"):
                    status,sides,obs=propose(votes[f],t)
                    row[f]=dict(status=status,sides=sides,source=obs)
                    if sides is not None:raise ValueError("A native signal requires full executable-side replay")
                result["rows"].append(row)
        else:
            a,b=BLOCKS[name];clocks=[t for t in range(a,b-600,300) if t%3600 in (300,2100)]
        needed={u for t in clocks for u in range(t-60,t+601,60)}
        sample={k:[[u,*[stream[u][field] for field in ("open","high","low","close","volume")]] for u in sorted(needed) if u in stream]
                for k,stream in tape.items() if not k.startswith("BIN:")}
        pack["periods"][name]=dict(clocks=clocks,bars30=features,minutes=sample)
    buf=gzip.compress(json.dumps(pack,separators=(",",":"),sort_keys=True,allow_nan=False).encode(),mtime=0)
    (ROOT/"catalog_blend_inputs.json.gz").write_bytes(buf)
    (ROOT/"catalog_blend_books.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(len(buf),sha256(buf).hexdigest(),len(result["rows"]))


if __name__=="__main__":make()
