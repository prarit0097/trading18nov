"""One bounded unchanged public recorder bracketed by ordinary NTP probes."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time
from observer_clock import sample

HERE=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/aligned-books")

def probe():
    with ThreadPoolExecutor(2) as pool:return list(pool.map(sample,("time.google.com","time.windows.com")))

def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    record=CACHE/"aligned_books_session.json"
    with (CACHE/"aligned_books_once.lock").open("x") as lock:lock.write(str(time.time()))
    start=time.time();mono=time.monotonic();source=HERE/"passive_microtape.mjs"
    spec=sha256((HERE/"aligned_books_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    before=probe()
    with (CACHE/"stdout-private-location.log").open("x",encoding="utf8") as out:
        done=subprocess.run(["node",str(source),str(CACHE),"80","16"],stdout=out,stderr=subprocess.STDOUT,timeout=110)
    after=probe()
    report=dict(protocol=spec,recorder_sha256=sha256(source.read_bytes()).hexdigest(),before=before,after=after,
                t0=start,t1=time.time(),elapsed=time.monotonic()-mono,returncode=done.returncode)
    record.write_text(json.dumps(report),encoding="utf8");print("one recorder completed",done.returncode)

if __name__=="__main__":main()
