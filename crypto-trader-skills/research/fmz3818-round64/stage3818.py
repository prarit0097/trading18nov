import argparse, csv, gzip, hashlib, json, struct
from datetime import datetime, timezone
from pathlib import Path
base=Path(__file__).parent
day=int(datetime(2021,8,1,tzinfo=timezone.utc).timestamp()*1e6)
def stage(start, stop):
    out=base/'input3818'; out.mkdir(exist_ok=True)
    counts={}
    for src in sorted(base.glob('*quotes.csv.gz')):
        symbol=src.name.removesuffix('-quotes.csv.gz')
        counts[symbol]=0
        previous=0
        with gzip.open(src,'rt',newline='') as fh, (out/f'{symbol}.bin').open('wb') as dst:
            reader=csv.reader(fh); header=next(reader)
            assert header==['exchange','symbol','timestamp','local_timestamp','ask_amount','ask_price','bid_price','bid_amount']
            for venue,s,ex,loc,ain,ap,bp,bin in reader:
                assert s==symbol and venue==('okex-swap' if s.endswith('-SWAP') else 'okex-futures')
                if not (ain and ap and bp and bin):
                    continue
                ex,loc=int(ex),int(loc); visible=max(ex,loc)
                if not day+(start-60)*1000000<=visible<=day+stop*1000000:
                    continue
                assert visible>=previous, (symbol,visible,previous)
                previous=visible
                dst.write(struct.pack('<6d',float(visible),float(ex),float(ap),float(bp),float(ain),float(bin)))
                counts[symbol]+=1
        assert counts[symbol]>0
        print(symbol, counts[symbol], hashlib.file_digest(src.open('rb'),'sha256').hexdigest(), flush=True)
    print(json.dumps(counts))
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('start',type=int); ap.add_argument('stop',type=int)
    args=ap.parse_args(); stage(args.start,args.stop)
