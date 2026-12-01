"""Extract the fixed D-Man decision window from the verified Round 76 archives."""
import argparse
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path


START = 1769987100
END = START + 45 * 60 + 10
SECOND = 1_000_000
COLUMNS = {
    "quotes": ("bid_price","bid_amount","ask_price","ask_amount"),
    "trades": ("id","price","amount","side"),
    "book_snapshot_5": tuple(f"{s}[{i}].{c}" for s in ("bids","asks") for i in range(5) for c in ("price","amount")),
    "derivative_ticker": ("mark_price","funding_rate","funding_timestamp"),
}
MARK_SHA = "5b692432e974a41a2be9a8cc283c23455d1abc28a6e17a0cd84c70f8125be592"


def main(source, target):
    diagnostic = json.loads((source/"nonpine-round76-hummingbot-dman-maker-5987.json").read_bytes())
    assert len(diagnostic["independent_ladder_candidates"])==3
    signed=diagnostic["historical_input_sha256"]
    manifest={}
    for kind, fields in COLUMNS.items():
        file=source/f"eth-feb-{kind}.csv.gz"
        with file.open("rb") as raw:
            file_hash=sha256()
            while chunk:=raw.read(1<<20):
                file_hash.update(chunk)
        digest=file_hash.hexdigest()
        expected = MARK_SHA if kind == "derivative_ticker" else signed[file.name]
        assert expected == digest, file.name
        count=0
        previous=0
        with gzip.open(file,"rt",newline="") as inp, (target/f"{kind}.csv").open("w",encoding="utf8",newline="") as dest:
            cols=("local_timestamp","timestamp")+fields
            out=csv.writer(dest)
            out.writerow(cols)
            for r in csv.DictReader(inp):
                local=int(r["local_timestamp"])
                assert local>=previous
                previous=local
                if local < (START-5)*SECOND:
                    continue
                if local > (END+2)*SECOND:
                    break
                assert r["symbol"]=="ETHUSDT" and r["exchange"]=="binance-futures"
                assert int(r["timestamp"])<=local
                out.writerow(r[c] for c in cols)
                count+=1
        assert count>100
        manifest[kind]={"original":file.name,"original_sha256":digest,"selected":count,
                        "window_sha256":sha256((target/f"{kind}.csv").read_bytes()).hexdigest()}
        print(kind,count,digest,flush=True)
    (target/"window-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--target",required=True,type=Path)
    args=p.parse_args()
    main(args.source,args.target)
