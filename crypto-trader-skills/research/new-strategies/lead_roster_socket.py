"""Single finite five-symbol shared Delta public market capture. Creates no orders."""
from datetime import datetime,timezone
from math import ceil
import os,subprocess,time
import roster_books_capture as previous
from roster_books import ROOT,sha,save,read
from pathlib import Path
from aligned_pair_capture import stamp
F=Path('F:/Trade-research-scratch/lead-roster-dec03')
T=[int(datetime(2026,12,3,17,m,30,tzinfo=timezone.utc).timestamp()) for m in (20,40)]
END=int(datetime(2026,12,3,17,52,10,tzinfo=timezone.utc).timestamp())
def main():
    F.mkdir(parents=True,exist_ok=True);(F/'once.lock').open('x').close()
    ref=stamp();assert ref[0]/1e9<T[0]-180
    previous.SCRATCH=F
    meta=previous.public_catalog();save(F/'products.json',meta)
    original=(ROOT/'passive_microtape.mjs').read_bytes();target=original.replace(b"'SOLUSD','XRPUSD'];",b"'SOLUSD','XRPUSD','DOGEUSD'];")
    assert sha(original)=='5ba9709713d4c4a05445aa0fa571f52476e0bf88dd99190d9da3e490552e5fe4' and sha(target)=='2fc749793e65962d8df11f9e69febad140be0a5f3fb4e3315a1990e172431a92'
    node=F/'five.mjs';node.write_bytes(target);book=ROOT.parents[1]/'outputs'/'01a1df70-6789-76b0-9431-f0c905a7987a'
    workbook={name:sha((book/name).read_bytes()) for name in ('trade1.xlsx','stratergies.xlsx')}
    with (F/'socket.log').open('x') as log:
        proc=subprocess.Popen(['node',str(node),str(F),str(ceil(END-time.time())),'95'],stdout=log,stderr=subprocess.STDOUT)
        w=dict(reference=ref,pid=os.getpid(),node_pid=proc.pid,end=END,protocol=sha((ROOT/'lead_roster_protocol.md').read_bytes()),recorder=sha(target),workbooks=workbook)
        save(F/'source.json',w)
        try:
            while proc.poll() is None:
                if (F/'STOP').exists() or time.time()>END+5:proc.terminate();break
                time.sleep(.2)
        finally:
            if proc.poll() is None and ((F/'STOP').exists() or time.time()>END+5):proc.terminate()
            result=proc.wait(timeout=5);w.update(finished=stamp(),returncode=result);save(F/'source.json',w)
if __name__=='__main__':main()
