"""Finite native recorder and scheduled NTP observer for paired same-packet calibration."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess,os,time
from aligned_pair_capture import stamp,probe
from roster_books import ROOT,read,save,sha
import roster_books_capture as pc
F=Path('F:/Trade-research-scratch/paired-clock-dec03')
def utc(h,m,s=0):return int(datetime(2026,12,3,h,m,s,tzinfo=timezone.utc).timestamp())
BASE=utc(19,33,30);T=[utc(19,37)+21*i for i in range(30)];END=T[-1]+6
def wait(u):
    while time.time()<u:
        if (F/'STOP').exists():return False
        time.sleep(min(.15,max(0,u-time.time())))
    return not (F/'STOP').exists()
def run():
    F.mkdir(parents=True,exist_ok=True);(F/'once.lock').open('x').close();ref=stamp();assert ref[0]/1e9<BASE-4
    pc.SCRATCH=F;save(F/'products.json',pc.public_catalog())
    original=(ROOT/'sweep_depletion_socket.mjs').read_bytes()
    assert sha(original)=='bdee698e3481ec4ee8b6d38c4734bfda43e0fb34897272c3bbd1d244b43f53bf'
    code=original.replace(b'19:30:43Z',b'19:47:15Z').replace(b'19:07:04Z',b'19:33:29Z')
    js=F/'source.mjs';js.write_bytes(code)
    with (F/'source.log').open('x') as log:
        proc=subprocess.Popen(['node',str(js),str(F)],stdout=log,stderr=subprocess.STDOUT)
        state=dict(reference=ref,pid=os.getpid(),node=proc.pid,common=BASE,clocks=T,end=END,registered=stamp(),protocol=sha((ROOT/'paired_clock_protocol.md').read_bytes()),reader=sha(code))
        save(F/'registration.json',state)
        for t in [BASE,*T]:
            due=BASE if t==BASE else t-8
            if not wait(due):break
            if proc.poll() is not None:break
            actual=probe();save(F/f'probe-{t}.json',actual)
        wait(END+2)
        if proc.poll() is None:
            try:proc.wait(timeout=3)
            except subprocess.TimeoutExpired:proc.terminate()
        state.update(returncode=proc.wait(timeout=5),finished=stamp());save(F/'end.json',state)
if __name__=='__main__':run()
