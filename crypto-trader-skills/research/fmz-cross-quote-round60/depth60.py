"""Download the exact three venue books for the June alternate route."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
from screen60 import TAPES,fetch

ROOT=Path(__file__).parent
DAY="2021-06-01"

def main():
    with ThreadPoolExecutor(5) as pool:
        jobs=[(DAY,*pair,kind) for pair in TAPES for kind in ("book_snapshot_5","trades")]
        gathered=list(pool.map(fetch,jobs))
    assert all(f is not None for _,f,_ in gathered)
    (ROOT/"depth-manifest60.json").write_text(json.dumps({"/".join(spec):m for spec,_,m in gathered},indent=2)+"\n",encoding="utf8",newline="\n")
    print([(m["file"],m["bytes"]) for _,_,m in gathered],flush=True)
if __name__=="__main__":
    main()
