from datetime import datetime,timezone
from pathlib import Path
import os,subprocess,time
import roster_books_capture as pc
from roster_books import ROOT,read,save,sha
from aligned_pair_capture import stamp
F=Path('F:/Trade-research-scratch/sweep-depletion-dec03')
T=[int(datetime(2026,12,3,19,k,30,tzinfo=timezone.utc).timestamp()) for k in (8,20)]
def launch():
    F.mkdir(parents=True,exist_ok=True);(F/'once.lock').open('x').close();ref=stamp();assert ref[0]/1e9<T[0]-85
    pc.SCRATCH=F;save(F/'products.json',pc.public_catalog())
    script=ROOT/'sweep_depletion_socket.mjs';end=T[-1]+613
    with (F/'socket.log').open('x') as log:
        proc=subprocess.Popen(['node',str(script),str(F)],stdout=log,stderr=subprocess.STDOUT)
        w=dict(reference=ref,pid=os.getpid(),node=proc.pid,end=end,program=sha(script.read_bytes()),protocol=sha((ROOT/'sweep_depletion_protocol.md').read_bytes()))
        save(F/'source.json',w)
        stop=None
        while proc.poll() is None:
            if (F/'STOP').exists() and stop is None:stop=time.monotonic()
            if stop and time.monotonic()-stop>3 or time.time()>end+4:proc.terminate();break
            time.sleep(.2)
        w.update(finish=stamp(),code=proc.wait(timeout=6));save(F/'source.json',w)
if __name__=='__main__':launch()
