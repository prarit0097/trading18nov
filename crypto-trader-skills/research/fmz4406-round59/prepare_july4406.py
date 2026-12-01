"""Build the bounded publication-year July entry diagnostic for both contracts."""
from datetime import UTC, datetime
import gzip
import json
import prepare4406 as corpus
from stage4406 import MARKETS, ROOT, STEP, digest, source

DAY = "2024-07-01"

def main():
    author, provenance = source()
    receipt = json.loads((ROOT / "depth-july4406.json").read_bytes())
    screen = json.loads((ROOT / "screen4406.json").read_bytes())
    corpus.DAY = DAY
    day_start = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())*1000000
    begin, end = [x*1000000 for x in receipt["window_from_to_seconds"]]
    first = ((begin+STEP-1)//STEP)*STEP
    corpus.START, corpus.STOP = day_start, end
    clock = range(day_start+first,day_start+end,STEP)
    for coin, pair in MARKETS.items():
        corpus.SYMBOLS=pair
        quotes, books, marks = ([corpus.raw(i, kind) for i in pair]
                                for kind in ("quotes","book_snapshot_5","derivative_ticker"))
        bands=list(corpus.band_rows())
        polls = [[t,*rest] for t,*rest in zip(clock,*(corpus.picks(series,clock)
                 for series in (*quotes,*books,*marks,bands)),strict=True) if all(rest)]
        assert 850 <= len(polls) <= 858 and all(b[0]-a[0]==STEP for a,b in zip(polls,polls[1:]))
        quote_hashes = [screen["captured_quotes"]["/".join((DAY,*m,"quotes"))] for m in pair]
        for v in (*receipt["files"].values(),*receipt["native_price_limits"],*quote_hashes):
            assert digest(ROOT / (v.get("filename") or v["file"])) == v["sha256"]
        outcome={"source":author,"provenance":provenance,"coin":coin,"pairs":pair,"raw_market_inputs":receipt,
                 "raw_quote_inputs":quote_hashes,"polls":polls}
        out=ROOT/f"intent-job-july-{coin}4406.json.gz"
        out.write_bytes(gzip.compress(json.dumps(outcome,ensure_ascii=True,separators=(",",":")).encode(),mtime=0))
        print(coin,len(polls),digest(out),flush=True)

if __name__ == "__main__":
    main()
