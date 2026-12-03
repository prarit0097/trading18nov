"""Register and bound the scheduled three-minute CRC/L1 observation on public Delta."""
from pathlib import Path
import time
from aligned_pair_capture import probe,stamp,wait_until
from roster_books import read,blob,ROOT,sha
F=Path("F:/Trade-research-scratch/crc-book-dec03")
START=1796319240
END=START+180
if __name__=="__main__":
    assert time.time()<START-20
    F.mkdir(exist_ok=True)
    def put(n,v):
        with (F/n).open("xb") as out:out.write(blob(v))
    put("registered.json",dict(start=START,end_exclusive=END,reference=stamp(),
        spec=sha((ROOT/"crc_book_protocol.md").read_bytes()),capture=sha((ROOT/"crc_book_capture.mjs").read_bytes())))
    wait_until(START-15)
    put("probe.json",probe())
